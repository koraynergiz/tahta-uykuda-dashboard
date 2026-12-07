"""Command line: ``tahta-uykuda <command>``.

  server        start the management server + web dashboard
  demo          start the server in demonstration mode (safe on any computer)
  agent         start the board agent (systemd runs this on the smartboard)
  panel         start the teacher panel + session helper (PyQt5)
  helper        start only the session helper (no window)
  detect        print what this computer supports (hardware test, step 1)
  hwtest        real suspend + RTC wake test (only with --yes)
  train         train the model on the local database
  import-schedule  import a timetable CSV into the agent's local database
  purge         delete raw data older than the retention period
"""
from __future__ import annotations

import argparse
import json
import logging
import logging.handlers
import os
import sys
import time
from pathlib import Path

from . import __version__
from .config import data_dir, load_config


def setup_logging(cfg: dict, name: str, verbose: bool = False) -> None:
    level = logging.DEBUG if verbose else logging.INFO
    handlers: list[logging.Handler] = [logging.StreamHandler(sys.stdout)]   # -> journald under systemd
    try:
        log_dir = data_dir(cfg) / "logs"
        log_dir.mkdir(exist_ok=True)
        handlers.append(logging.handlers.RotatingFileHandler(log_dir / f"{name}.log", maxBytes=2_000_000,
                                                             backupCount=3))
    except OSError:
        pass
    logging.basicConfig(level=level, handlers=handlers,
                        format="%(asctime)s %(levelname)s %(name)s: %(message)s")


def cmd_server(args, cfg) -> int:
    import uvicorn
    from .server.app import create_app
    if args.demo:
        cfg["server"]["demo"] = True
    if args.no_demo:
        cfg["server"]["demo"] = False
    app = create_app(cfg, demo_password=args.demo_password)
    if args.demo:
        sim = app.state.ctx.sim
        if not sim.attach_existing():
            print("Building the virtual school (≈15 s)…")
            sim.reset()
        sim.start()
    host, port = args.host or cfg["server"]["host"], args.port or cfg["server"]["port"]
    print(f"Tahta Uykuda {__version__} → http://{host}:{port}")
    uvicorn.run(app, host=host, port=port, log_level="info")
    return 0


def cmd_agent(args, cfg) -> int:
    from .agent.service import run_agent
    run_agent(cfg)
    return 0


def _socket(cfg) -> str:
    from .agent.ipc import resolve_socket_path
    return resolve_socket_path(cfg)


def cmd_panel(args, cfg) -> int:
    try:
        from .session.panel_qt import run_panel
    except ImportError:
        print("PyQt5 is not installed (sudo apt install python3-pyqt5). Starting the helper without a window.")
        return cmd_helper(args, cfg)
    return run_panel(_socket(cfg), cfg["protected_apps"]["patterns"], cfg["general"]["language"])


def cmd_helper(args, cfg) -> int:
    from .session.helper import SessionHelper
    helper = SessionHelper(_socket(cfg), cfg["protected_apps"]["patterns"])
    try:
        helper.run_forever()
    except KeyboardInterrupt:
        pass
    return 0


def cmd_detect(args, cfg) -> int:
    from .platform.capabilities import detect, rtc_selftest
    from .platform.sensors import idle_seconds, media_playing
    report = detect()
    idle, method = idle_seconds()
    report["sensors"] = {"idle_s": idle, "idle_method": method, "media_playing": media_playing()}
    if args.rtc_test:
        report["rtc_selftest"] = rtc_selftest()
    print(json.dumps(report, indent=2, ensure_ascii=False))
    return 0


def cmd_hwtest(args, cfg) -> int:
    """Real suspend test: set RTC alarm N seconds ahead, suspend, report whether the alarm woke the machine."""
    from .platform.power import LinuxPower
    if not args.yes:
        print("This will REALLY suspend this computer for about", args.seconds, "seconds.\n"
              "Save your work, then run again with --yes.")
        return 1
    power = LinuxPower()
    target = time.time() + args.seconds
    if not power.set_wake_alarm(target):
        print(json.dumps({"ok": False, "step": "set_wake_alarm"}))
        return 2
    t0, m0 = time.time(), time.monotonic()
    if not power.suspend():
        print(json.dumps({"ok": False, "step": "suspend"}))
        return 3
    time.sleep(5)
    while time.time() < target + 5 and time.monotonic() - m0 < args.seconds + 60:
        time.sleep(1)
    slept = (time.time() - t0) - (time.monotonic() - m0)
    result = {"ok": slept > args.seconds * 0.5, "requested_s": args.seconds, "wall_elapsed_s": round(time.time() - t0),
              "estimated_suspended_s": round(slept), "woke_near_alarm": abs(time.time() - target) < 60}
    print(json.dumps(result, indent=2))
    return 0 if result["ok"] else 4


def cmd_train(args, cfg) -> int:
    from .db import Database
    from .ml.train import train_model
    from .store import frame, samples_frame, save_model_run
    db = Database(args.db or data_dir(cfg) / "agent.db")
    report = train_model(samples_frame(db, args.source), cfg["policy"], cfg["ml"],
                         frame(db, "SELECT board_id, ts FROM feedback WHERE source=?", (args.source,)),
                         frame(db, "SELECT board_id, ts, kind, until_ts FROM overrides WHERE source=?", (args.source,)),
                         cfg["general"]["timezone"], args.source)
    save_model_run(db, report)
    print(json.dumps({k: report.get(k) for k in ("status", "message", "n_samples", "n_days", "metrics")}, indent=2))
    return 0


def cmd_import_schedule(args, cfg) -> int:
    from .db import Database
    from .schedule import parse_schedule_csv
    db = Database(args.db or data_dir(cfg) / "agent.db")
    rows = parse_schedule_csv(Path(args.csv).read_text(encoding="utf-8"))
    if args.classroom:
        rows = [r for r in rows if r["classroom"] == args.classroom]
    db.execute("DELETE FROM periods WHERE classroom_id IS NULL")
    db.executemany('INSERT INTO periods (classroom_id, weekday, start, "end", kind, subject) VALUES (NULL,?,?,?,?,?)',
                   [(r["weekday"], r["start"], r["end"], r["kind"], r["subject"]) for r in rows])
    print(f"Imported {len(rows)} periods. Restart the agent to load them.")
    return 0


def cmd_purge(args, cfg) -> int:
    from .db import Database
    for name in ("agent.db", "server.db"):
        path = data_dir(cfg) / name
        if path.exists():
            print(name, Database(path).purge_older_than(int(cfg["privacy"]["retention_days"])))
    return 0


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(prog="tahta-uykuda", description="Tahta Uykuda – Tahta uyusun, gelecek uyansın.")
    parser.add_argument("--config", help="path to config.toml")
    parser.add_argument("-v", "--verbose", action="store_true")
    parser.add_argument("--version", action="version", version=__version__)
    sub = parser.add_subparsers(dest="command", required=True)

    for name in ("server", "demo"):
        p = sub.add_parser(name)
        p.add_argument("--host")
        p.add_argument("--port", type=int)
        p.add_argument("--demo-password", help="password for the first 'admin' user (demo only)")
        p.add_argument("--no-demo", action="store_true")
        p.set_defaults(demo=name == "demo")
    sub.add_parser("agent")
    sub.add_parser("panel")
    sub.add_parser("helper")
    p = sub.add_parser("detect")
    p.add_argument("--rtc-test", action="store_true", help="write+read+clear an RTC alarm (needs permission)")
    p = sub.add_parser("hwtest")
    p.add_argument("--seconds", type=int, default=120)
    p.add_argument("--yes", action="store_true")
    p = sub.add_parser("train")
    p.add_argument("--db")
    p.add_argument("--source", default="real", choices=["real", "demo"])
    p = sub.add_parser("import-schedule")
    p.add_argument("csv")
    p.add_argument("--classroom", help="only rows for this classroom")
    p.add_argument("--db")
    sub.add_parser("purge")

    args = parser.parse_args(argv)
    cfg = load_config(args.config)
    setup_logging(cfg, args.command, args.verbose)
    handlers = {"server": cmd_server, "demo": cmd_server, "agent": cmd_agent, "panel": cmd_panel,
                "helper": cmd_helper, "detect": cmd_detect, "hwtest": cmd_hwtest, "train": cmd_train,
                "import-schedule": cmd_import_schedule, "purge": cmd_purge}
    return handlers[args.command](args, cfg)


if __name__ == "__main__":
    sys.exit(main())
