"""Session helper: the agent's eyes and hands inside the desktop session.

It runs as the logged-in user (started by XDG autostart), because only
the user's session can see input idle time, media players and the display.

Every 2 seconds it:
1. measures idle time and turns *resets* of the idle timer into an
   interaction COUNT (we count "someone touched the board", never what they did);
2. checks for playing media / presentations (less often, they are slower);
3. sends the report to the agent and receives the current state;
4. switches the display off/on when the agent says so.
"""
from __future__ import annotations

import logging
import threading
import time
from typing import Callable, Optional

from ..agent.ipc import request
from ..platform import sensors

log = logging.getLogger("tahta_uykuda.helper")


class SessionHelper:
    def __init__(self, socket_path: str, protected_patterns: list[str], interval: float = 2.0):
        self.socket_path = socket_path
        self.patterns = protected_patterns
        self.interval = interval
        self.state: dict = {}
        self.connected = False
        self._prev_idle: Optional[float] = None
        self._events = 0
        self._media = False
        self._presentation: Optional[str] = None
        self._inhibited = False
        self._last_slow = 0.0
        self._display_off = False
        self._cancel = False
        self._stop = threading.Event()
        self.listeners: list[Callable[[dict], None]] = []

    # ---------------------------------------------------------------- loop
    def sense(self) -> dict:
        idle, method = sensors.idle_seconds()
        if idle is not None and self._prev_idle is not None and idle + 0.5 < self._prev_idle:
            self._events += 1          # idle timer was reset -> someone interacted
        self._prev_idle = idle
        now = time.time()
        if now - self._last_slow > 6:
            self._last_slow = now
            self._media = sensors.media_playing()
            self._inhibited = sensors.session_idle_inhibited()
            app = sensors.protected_app_running(self.patterns)
            self._presentation = app or ("fullscreen" if sensors.fullscreen_window() else None)
        return {"type": "report", "idle_s": idle, "idle_method": method, "events": self._events,
                "media": self._media, "presentation": self._presentation, "inhibited": self._inhibited}

    def step(self) -> dict:
        report = self.sense()
        if self._cancel:
            report["cancel_countdown"] = True
        reply = request(self.socket_path, report)
        self.connected = reply is not None and "error" not in reply
        if self.connected:
            self._events = 0
            self._cancel = False
            self.state = reply
            want_off = reply.get("display") == "off"
            if want_off and not self._display_off:
                self._display_off = sensors.display_off()
            elif not want_off and self._display_off:
                sensors.display_on()
                self._display_off = False
        for fn in self.listeners:
            try:
                fn(self.state if self.connected else {})
            except Exception:
                log.exception("listener failed")
        return self.state

    def run_forever(self) -> None:
        while not self._stop.is_set():
            try:
                self.step()
            except Exception:
                log.exception("helper step failed")
            self._stop.wait(self.interval)

    def start_thread(self) -> threading.Thread:
        t = threading.Thread(target=self.run_forever, name="session-helper", daemon=True)
        t.start()
        return t

    def stop(self) -> None:
        self._stop.set()

    # ------------------------------------------------------- teacher input
    def cancel_countdown(self) -> None:
        self._cancel = True
        self._events += 1

    def command(self, kind: str, minutes: Optional[int] = None, note: str = "") -> Optional[dict]:
        reply = request(self.socket_path, {"type": "command", "kind": kind, "minutes": minutes, "note": note})
        if reply:
            self.state = reply
        return reply
