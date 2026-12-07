"""Optional synchronisation with the school server (stdlib HTTP only).

If ``agent.server_url`` is empty the board works completely standalone.
If the network is down, data simply waits in the local database and is
sent later – the board never depends on the server to make decisions.
"""
from __future__ import annotations

import json
import logging
import time
import urllib.error
import urllib.request
from typing import Optional

from .. import __version__
from ..db import Database

log = logging.getLogger(__name__)
SAMPLE_COLS = "ts, weekday, minute, phase, min_to_next, min_into, min_left, idle_s, events, media, presentation, state"


class ServerSync:
    def __init__(self, db: Database, url: str, board_id: str, token: str):
        self.db, self.url, self.board_id, self.token = db, url.rstrip("/"), board_id, token
        self.model_version: Optional[str] = None
        self.schedule_version: Optional[float] = None
        self.last_ok: Optional[float] = None

    def _call(self, method: str, path: str, body: Optional[dict] = None, timeout: float = 10) -> dict:
        data = json.dumps(body).encode() if body is not None else None
        req = urllib.request.Request(self.url + path, data=data, method=method, headers={
            "Content-Type": "application/json", "X-Board-Id": self.board_id,
            "Authorization": f"Bearer {self.token}", "User-Agent": f"tahta-uykuda-agent/{__version__}"})
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return json.loads(resp.read().decode())

    def _mark(self, key: str) -> float:
        return float(self.db.scalar("SELECT value FROM sync_state WHERE key=?", (key,), 0))

    def _set(self, key: str, value: float) -> None:
        self.db.execute("INSERT INTO sync_state(key, value) VALUES(?, ?) ON CONFLICT(key) DO UPDATE SET "
                        "value=excluded.value", (key, value))

    def heartbeat(self, status: dict, capabilities: dict) -> dict:
        """Send status + unsent data. Returns server reply (commands, versions) or {} on failure."""
        s_id = self._mark("samples")
        samples = self.db.query(f"SELECT id, {SAMPLE_COLS} FROM samples WHERE id>? ORDER BY id LIMIT 2000", (s_id,))
        d_id = self._mark("decisions")
        decisions = self.db.query("SELECT * FROM decisions WHERE id>? ORDER BY id LIMIT 300", (d_id,))
        p_ts = self._mark("power_events")
        events = self.db.query("SELECT * FROM power_events WHERE start_ts>? OR end_ts>? OR end_ts IS NULL "
                               "ORDER BY start_ts LIMIT 300", (p_ts, p_ts))
        o_id, f_id = self._mark("overrides"), self._mark("feedback")
        overrides = self.db.query("SELECT * FROM overrides WHERE id>? ORDER BY id LIMIT 100", (o_id,))
        feedback = self.db.query("SELECT * FROM feedback WHERE id>? ORDER BY id LIMIT 100", (f_id,))
        body = {
            "version": __version__, "status": status, "capabilities": capabilities,
            "samples": [[r[c.strip()] for c in SAMPLE_COLS.split(",")] for r in samples],
            "decisions": [{"ts": d["ts"], "action": d["action"], "mode": d["mode"], "confidence": d["confidence"],
                           "probability": d["probability"], "reasons": json.loads(d["reasons_json"] or "[]"),
                           "explanation": json.loads(d["explanation_json"] or "[]"), "source": d["decided_by"],
                           "executed": d["executed"], "model_version": d["model_version"]} for d in decisions],
            "power_events": [{"start_ts": e["start_ts"], "end_ts": e["end_ts"], "mode": e["mode"],
                              "woke_by": e["woke_by"]} for e in events],
            "overrides": [{"ts": o["ts"], "kind": o["kind"], "until_ts": o["until_ts"]} for o in overrides],
            "feedback": [{"ts": f["ts"], "kind": f["kind"], "note": f["note"]} for f in feedback],
            "model_version": self.model_version,
        }
        try:
            reply = self._call("POST", "/api/agent/heartbeat", body)
        except (urllib.error.URLError, OSError, ValueError) as exc:
            log.debug("heartbeat failed: %s", exc)
            return {}
        now = time.time()
        if samples:
            self._set("samples", samples[-1]["id"])
        if decisions:
            self._set("decisions", decisions[-1]["id"])
        if overrides:
            self._set("overrides", overrides[-1]["id"])
        if feedback:
            self._set("feedback", feedback[-1]["id"])
        self._set("power_events", now - 1)
        self.last_ok = now
        return reply

    def fetch_model(self) -> Optional[dict]:
        try:
            return self._call("GET", "/api/agent/model", timeout=30)
        except (urllib.error.URLError, OSError, ValueError):
            return None

    def fetch_schedule(self) -> Optional[dict]:
        try:
            return self._call("GET", "/api/agent/schedule")
        except (urllib.error.URLError, OSError, ValueError):
            return None
