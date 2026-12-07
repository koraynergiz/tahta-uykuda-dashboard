"""Shared server state and FastAPI dependencies (login + roles + data source)."""
from __future__ import annotations

import copy
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any, Callable, Optional

from fastapi import Depends, Header, HTTPException, Query, Request

from ..auth import LoginLimiter, has_role, read_token
from ..config import _deep_merge
from ..db import Database
from ..timeutil import get_tz


@dataclass
class ServerContext:
    db: Database
    base_cfg: dict
    data_dir: Path
    secret: bytes
    sim: Any = None
    limiter: LoginLimiter = field(default_factory=LoginLimiter)
    cfg: dict = field(default_factory=dict)

    def reload_cfg(self) -> None:
        """Effective config = config file + changes saved from the Settings page."""
        self.cfg = _deep_merge(copy.deepcopy(self.base_cfg), self.db.get_setting("config_overrides", {}) or {})
        if self.sim is not None:
            self.sim.cfg = self.cfg

    @property
    def tz(self):
        return get_tz(self.cfg["general"]["timezone"])

    def has_real_boards(self) -> bool:
        return bool(self.db.scalar("SELECT COUNT(*) FROM boards WHERE is_demo=0", default=0))

    def default_source(self) -> str:
        if self.has_real_boards() or not self.cfg["server"].get("demo", True):
            return "real"
        return "demo"

    def now_for(self, source: str) -> datetime:
        if source == "demo" and self.sim is not None and self.sim.now is not None:
            return self.sim.now
        return datetime.now(self.tz)


def get_ctx(request: Request) -> ServerContext:
    return request.app.state.ctx


def current_user(authorization: Optional[str] = Header(None), ctx: ServerContext = Depends(get_ctx)) -> dict:
    if not authorization or not authorization.lower().startswith("bearer "):
        raise HTTPException(401, "Login required")
    data = read_token(ctx.secret, authorization.split(" ", 1)[1])
    if not data:
        raise HTTPException(401, "Session expired – please log in again")
    return {"username": data["u"], "role": data["r"]}


def require(role: str) -> Callable:
    def dep(user: dict = Depends(current_user)) -> dict:
        if not has_role(user["role"], role):
            raise HTTPException(403, f"This action needs the '{role}' role")
        return user
    return dep


def source_param(source: Optional[str] = Query(None), ctx: ServerContext = Depends(get_ctx)) -> str:
    if source not in (None, "", "real", "demo"):
        raise HTTPException(400, "source must be 'real' or 'demo'")
    if source == "demo" and not ctx.cfg["server"].get("demo", True):
        raise HTTPException(400, "Demo mode is disabled on this server")
    return source or ctx.default_source()


def dump(model) -> dict:
    """Pydantic v1 and v2 compatible ``.dict()`` (Pardus ships v1, pip installs v2)."""
    return model.model_dump() if hasattr(model, "model_dump") else model.dict()
