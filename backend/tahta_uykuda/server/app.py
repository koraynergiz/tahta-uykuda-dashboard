"""FastAPI application factory.

Run it with ``tahta-uykuda server`` (see cli.py) or
``uvicorn tahta_uykuda.server.app:create_app --factory``.
"""
from __future__ import annotations

import logging
import threading
import time
from pathlib import Path
from typing import Optional

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse

from .. import __version__
from ..auth import ensure_initial_admin, load_or_create_secret
from ..config import data_dir, load_config
from ..db import Database
from ..simulation import SchoolSimulator
from .context import ServerContext
from .routes_core import router as core_router
from .routes_data import router as data_router

log = logging.getLogger("tahta_uykuda.server")


def _find_frontend(cfg: dict) -> Optional[Path]:
    candidates = [cfg["server"].get("frontend_dist"), "/usr/share/tahta-uykuda/web",
                  str(Path(__file__).resolve().parents[3] / "frontend" / "dist")]
    for c in candidates:
        if c and (Path(c) / "index.html").is_file():
            return Path(c)
    return None


def create_app(cfg: Optional[dict] = None, db_path: Optional[str] = None,
               demo_password: Optional[str] = None) -> FastAPI:
    cfg = cfg or load_config()
    ddir = data_dir(cfg)
    db = Database(db_path or ddir / "server.db")
    secret = load_or_create_secret(ddir, cfg["server"].get("secret_key", ""))
    ctx = ServerContext(db=db, base_cfg=cfg, data_dir=ddir, secret=secret)
    ctx.reload_cfg()
    if ctx.cfg["server"].get("demo", True):
        ctx.sim = SchoolSimulator(db, ctx.cfg)
    password = ensure_initial_admin(db, ddir, demo_password)
    if password:
        log.warning("Created first admin user 'admin' – password: %s (also saved in %s)", password,
                    ddir / "initial-admin-password.txt")

    app = FastAPI(title="Tahta Uykuda API", version=__version__,
                  description="AI-powered smartboard energy management – Tahta uyusun, gelecek uyansın.")
    app.state.ctx = ctx
    app.add_middleware(CORSMiddleware, allow_origins=cfg["server"].get("cors_origins", []), allow_credentials=False,
                       allow_methods=["*"], allow_headers=["*"])
    app.include_router(core_router)
    app.include_router(data_router)

    @app.exception_handler(Exception)
    async def unhandled(request, exc):  # never leak stack traces to the browser
        log.exception("Unhandled error on %s", request.url.path)
        return JSONResponse({"detail": "Internal error – see the server log"}, status_code=500)

    def retention_job() -> None:  # once a day: delete raw data older than the retention period
        while True:
            try:
                db.purge_older_than(int(ctx.cfg["privacy"]["retention_days"]))
            except Exception:  # pragma: no cover
                log.exception("retention job failed")
            time.sleep(24 * 3600)

    threading.Thread(target=retention_job, name="retention", daemon=True).start()

    dist = _find_frontend(cfg)
    if dist:
        @app.get("/{path:path}", include_in_schema=False)
        def spa(path: str):
            target = (dist / path).resolve()
            if path and target.is_file() and dist.resolve() in target.parents:
                return FileResponse(target)
            return FileResponse(dist / "index.html")
    else:
        @app.get("/", include_in_schema=False)
        def root():
            return {"app": "Tahta Uykuda", "version": __version__,
                    "hint": "Build the dashboard with 'npm run build' in frontend/ or use the dev server on :5173"}
    return app
