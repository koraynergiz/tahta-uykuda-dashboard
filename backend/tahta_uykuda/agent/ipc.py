"""Tiny local IPC between the system agent and the session helper / teacher panel.

Protocol: one JSON object per line over a Unix socket. Requests:

* ``{"type": "report", ...sensor values...}`` -> current state (+ display instruction)
* ``{"type": "command", "kind": "pause_30"}``  -> Teacher Mode command
* ``{"type": "state"}``                        -> current state

Only local processes can reach a Unix socket – nothing is exposed to the network.
"""
from __future__ import annotations

import json
import logging
import os
import socket
import socketserver
import threading
from pathlib import Path
from typing import Callable, Optional

log = logging.getLogger(__name__)


def resolve_socket_path(cfg: dict) -> str:
    """Configured path (/run/tahta-uykuda/agent.sock under systemd); otherwise a path in the data dir,
    or a short temp path when that would exceed the Unix socket length limit (~104 bytes on macOS)."""
    import tempfile
    from ..config import data_dir
    configured = cfg["agent"]["socket_path"]
    if Path(configured).parent.is_dir():
        return configured
    candidate = str(data_dir(cfg) / "agent.sock")
    if len(candidate.encode()) < 100:
        return candidate
    uid = os.getuid() if hasattr(os, "getuid") else 0
    return os.path.join(tempfile.gettempdir(), f"tahta-uykuda-{uid}.sock")


class _Handler(socketserver.StreamRequestHandler):
    def handle(self) -> None:
        for raw in self.rfile:
            try:
                request = json.loads(raw.decode("utf-8"))
                response = self.server.dispatch(request)  # type: ignore[attr-defined]
            except Exception as exc:  # malformed input must not kill the agent
                response = {"error": str(exc)[:200]}
            self.wfile.write((json.dumps(response, default=str) + "\n").encode())


class _Server(socketserver.ThreadingMixIn, socketserver.UnixStreamServer):
    daemon_threads = True
    allow_reuse_address = True


class IPCServer:
    def __init__(self, path: str, dispatch: Callable[[dict], dict]):
        self.path = path
        self.dispatch = dispatch
        self._server: Optional[_Server] = None

    def start(self) -> None:
        p = Path(self.path)
        p.parent.mkdir(parents=True, exist_ok=True)
        if p.exists():
            p.unlink()
        self._server = _Server(self.path, _Handler)
        self._server.dispatch = self.dispatch  # type: ignore[attr-defined]
        # Any local user's session helper may connect (teacher commands only; no admin functions here).
        os.chmod(self.path, 0o666)
        threading.Thread(target=self._server.serve_forever, name="ipc", daemon=True).start()
        log.info("IPC listening on %s", self.path)

    def stop(self) -> None:
        if self._server:
            self._server.shutdown()
            self._server.server_close()


def request(path: str, message: dict, timeout: float = 3.0) -> Optional[dict]:
    """Client side: send one message and return the reply (None if the agent is not running)."""
    try:
        with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as s:
            s.settimeout(timeout)
            s.connect(path)
            s.sendall((json.dumps(message) + "\n").encode())
            buf = b""
            while not buf.endswith(b"\n"):
                chunk = s.recv(65536)
                if not chunk:
                    break
                buf += chunk
        return json.loads(buf.decode()) if buf else None
    except (OSError, ValueError):
        return None
