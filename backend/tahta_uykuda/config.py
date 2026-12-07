"""Configuration loading.

Beginner note
-------------
All settings have a safe default in ``DEFAULTS`` below. A TOML file
(``/etc/tahta-uykuda/config.toml`` on a smartboard, ``config/config.toml``
while developing) can override any of them. You only need to write the
values you want to change.

The order of priority is:  defaults  <  config file  <  environment variables
(``TAHTA_CONFIG`` chooses the file, ``TAHTA_DATA_DIR`` the data folder).
"""
from __future__ import annotations

import copy
import os
from pathlib import Path
from typing import Any

try:  # Python 3.11+ (Pardus ETAP 23 / Debian 12 ships Python 3.11)
    import tomllib
except ModuleNotFoundError:  # pragma: no cover - very old Python
    tomllib = None  # type: ignore

DEFAULTS: dict[str, Any] = {
    "general": {
        "language": "tr",              # tr | en
        "timezone": "Europe/Istanbul",
        "data_dir": "",                # empty -> automatic (see data_dir())
        "school_open": "07:30",
        "school_close": "17:30",
    },
    "agent": {
        # observe      : only collect data and log what it WOULD do (pilot week 1)
        # display_only : may turn the display off, never suspends the computer
        # full         : may also suspend (only if hardware tests passed)
        "mode": "observe",
        "board_id": "",
        "classroom": "",
        "server_url": "",              # e.g. http://okul-sunucu:8080 (empty = standalone)
        "token": "",
        "loop_interval_s": 5,
        "sample_interval_s": 60,
        "socket_path": "/run/tahta-uykuda/agent.sock",
        "require_session_helper_for_countdown": True,
        "require_rtc_for_suspend": True,
    },
    "policy": {
        "wake_lead_min": 2,            # wake this many minutes before a lesson
        "min_idle_break_min": 4,       # idle needed during a break before sleeping
        "min_idle_lesson_min": 20,     # idle needed during lesson time (very careful)
        "min_idle_outside_min": 10,    # idle needed before/after school
        "min_sleep_window_min": 8,     # do not sleep if the next lesson is closer than this
        "suspend_min_gap_min": 45,     # use full suspend only for long gaps
        "countdown_s": 30,             # visible countdown before an uncertain sleep
        "p_sleep_threshold": 0.15,     # ML: below this usage probability sleep is allowed
        "p_uncertain_threshold": 0.35, # ML: between thresholds -> countdown first
        "prediction_horizon_min": 10,
        "interrupted_sleep_min": 3,    # woken by a person within N min = probably wrong decision
    },
    "ml": {
        "min_samples": 1500,
        "min_days": 5,
        "min_safe_recall": 0.95,       # share of real usage minutes the model must NOT sleep through
        "n_estimators": 60,
        "max_depth": 8,
        "min_samples_leaf": 5,
    },
    "energy": {
        # These are ASSUMPTIONS until you measure your own board with a wattmeter.
        "active_w": 200.0,
        "display_off_w": 35.0,
        "suspend_w": 5.0,
        "price_per_kwh": 4.5,          # TL / kWh – check your school's current tariff
        "currency": "TL",
        "co2_kg_per_kwh": 0.442,       # Turkey grid emission factor – verify the latest official value
        "household_kwh_per_year": 2500.0,
        "tree_kg_co2_per_year": 21.0,
        "car_kg_co2_per_km": 0.12,
        "school_days_per_year": 180,
        "months_per_school_year": 9,
        "national_board_count": 620000,
        "annual_goal_kwh": 5000.0,
    },
    "privacy": {
        "retention_days": 180,
    },
    "protected_apps": {
        # Process command-line fragments that mean "someone is presenting".
        # Only process NAMES are checked – never window content.
        "patterns": [
            "soffice.bin --show", "--impress --show", "evince --presentation",
            "okular --presentation", "pympress", "vlc", "mpv", "totem", "celluloid",
            "obs", "zoom", "teams", "eba", "pardus-pen", "eta-pen",
        ],
    },
    "server": {
        "host": "127.0.0.1",
        "port": 8080,
        "secret_key": "",              # empty -> generated once and stored in data dir
        "demo": True,                  # enable the simulation endpoints
        "frontend_dist": "",
        "cors_origins": ["http://localhost:5173"],
    },
}


def _deep_merge(base: dict, extra: dict) -> dict:
    out = copy.deepcopy(base)
    for key, value in (extra or {}).items():
        if isinstance(value, dict) and isinstance(out.get(key), dict):
            out[key] = _deep_merge(out[key], value)
        else:
            out[key] = value
    return out


def default_config_paths() -> list[Path]:
    here = Path(__file__).resolve().parents[2]
    return [
        Path(os.environ["TAHTA_CONFIG"]) if os.environ.get("TAHTA_CONFIG") else None,
        Path("/etc/tahta-uykuda/config.toml"),
        here / "config" / "config.toml",
    ]  # type: ignore[list-item]


def load_config(path: str | os.PathLike | None = None) -> dict[str, Any]:
    """Return the merged configuration dictionary."""
    cfg = copy.deepcopy(DEFAULTS)
    candidates = [Path(path)] if path else [p for p in default_config_paths() if p]
    for candidate in candidates:
        if candidate and candidate.is_file() and tomllib is not None:
            with open(candidate, "rb") as fh:
                cfg = _deep_merge(cfg, tomllib.load(fh))
            cfg["_source"] = str(candidate)
            break
    if os.environ.get("TAHTA_DATA_DIR"):
        cfg["general"]["data_dir"] = os.environ["TAHTA_DATA_DIR"]
    return cfg


def data_dir(cfg: dict[str, Any]) -> Path:
    """Folder for the SQLite database, models and logs."""
    configured = cfg["general"].get("data_dir")
    if configured:
        path = Path(configured)
    elif Path("/var/lib/tahta-uykuda").is_dir() and os.access("/var/lib/tahta-uykuda", os.W_OK):
        path = Path("/var/lib/tahta-uykuda")
    else:
        path = Path.home() / ".local" / "share" / "tahta-uykuda"
    path.mkdir(parents=True, exist_ok=True)
    return path
