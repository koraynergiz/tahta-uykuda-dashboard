"""Detect what this computer can do BEFORE we try to do it.

Run ``tahta-uykuda detect`` on a smartboard and keep the JSON output – it
is the first step of the hardware compatibility test (docs/HARDWARE_TEST.md).

Nothing here changes the system. The optional RTC test (``rtc_selftest``)
only writes a wake alarm one hour in the future and clears it again, and
only when explicitly asked.
"""
from __future__ import annotations

import os
import platform
import shutil
import time
from pathlib import Path

from . import run

RTC = Path("/sys/class/rtc/rtc0")


def os_release() -> dict:
    info: dict = {"system": platform.system(), "kernel": platform.release(), "machine": platform.machine()}
    path = Path("/etc/os-release")
    if path.is_file():
        for line in path.read_text(errors="ignore").splitlines():
            if "=" in line:
                k, v = line.split("=", 1)
                info[k.lower()] = v.strip().strip('"')
    text = " ".join(str(v) for v in info.values()).lower()
    info["is_pardus"] = "pardus" in text
    info["is_etap"] = "etap" in text or Path("/usr/share/pardus/etap").exists()
    return info


def session_info() -> dict:
    return {
        "session_type": os.environ.get("XDG_SESSION_TYPE", ""),     # x11 | wayland | tty
        "desktop": os.environ.get("XDG_CURRENT_DESKTOP", ""),        # GNOME, XFCE ...
        "display": os.environ.get("DISPLAY", ""),
        "wayland_display": os.environ.get("WAYLAND_DISPLAY", ""),
    }


def logind() -> dict:
    out = {"available": False}
    if platform.system() != "Linux":
        return out
    for method in ("CanSuspend", "CanHibernate"):
        code, text = run(["busctl", "call", "org.freedesktop.login1", "/org/freedesktop/login1",
                          "org.freedesktop.login1.Manager", method])
        if code == 0:
            out["available"] = True
            out[method] = text.split()[-1].strip('"') if text else "unknown"   # yes | challenge | no | na
    return out


def rtc() -> dict:
    out = {"present": RTC.exists(), "wakealarm": (RTC / "wakealarm").exists()}
    if out["wakealarm"]:
        out["writable"] = os.access(RTC / "wakealarm", os.W_OK)
        try:
            out["since_epoch"] = int((RTC / "since_epoch").read_text().strip())
            out["clock_offset_s"] = out["since_epoch"] - int(time.time())
        except (OSError, ValueError):
            pass
    out["rtcwake_tool"] = bool(shutil.which("rtcwake"))
    state = Path("/sys/power/state")
    out["sleep_states"] = state.read_text().split() if state.is_file() else []
    mem_sleep = Path("/sys/power/mem_sleep")
    out["mem_sleep"] = mem_sleep.read_text().strip() if mem_sleep.is_file() else ""   # e.g. "s2idle [deep]"
    return out


def display_tools() -> dict:
    return {
        "xset": bool(shutil.which("xset")), "xprintidle": bool(shutil.which("xprintidle")),
        "xprop": bool(shutil.which("xprop")), "gdbus": bool(shutil.which("gdbus")),
        "busctl": bool(shutil.which("busctl")), "systemd_inhibit": bool(shutil.which("systemd-inhibit")),
        "notify_send": bool(shutil.which("notify-send")),
    }


def rtc_selftest() -> dict:
    """Write an alarm 1 hour ahead, read it back, then clear it. Needs write permission (udev rule)."""
    path = RTC / "wakealarm"
    if not path.exists():
        return {"ok": False, "error": "no wakealarm file"}
    target = int(time.time()) + 3600
    try:
        path.write_text("0")
        path.write_text(str(target))
        read_back = int(path.read_text().strip() or 0)
        path.write_text("0")
        return {"ok": abs(read_back - target) <= 2, "written": target, "read_back": read_back}
    except (OSError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}


def detect() -> dict:
    """Summary used by the agent to decide which energy-saving modes are allowed."""
    osr, sess, ld, rt, tools = os_release(), session_info(), logind(), rtc(), display_tools()
    linux = osr["system"] == "Linux"
    states = rt.get("sleep_states", [])
    # "challenge" means logind would ask for a password; the polkit rule from packaging/ turns it into "yes".
    can_suspend = linux and ld.get("CanSuspend") == "yes" and ("mem" in states or "freeze" in states)
    return {
        "os": osr, "session": sess, "logind": ld, "rtc": rt, "tools": tools,
        "summary": {
            "linux": linux,
            "display_off": linux and (tools["xset"] or tools["gdbus"]),
            "suspend": bool(can_suspend),
            "rtc_wake": bool(linux and rt.get("wakealarm") and rt.get("writable")),
            "notes": _notes(linux, osr, ld, rt, tools),
        },
    }


def _notes(linux: bool, osr: dict, ld: dict, rt: dict, tools: dict) -> list[str]:
    notes = []
    if not linux:
        notes.append("Not Linux: only simulation / dry-run mode is possible on this computer.")
        return notes
    if not osr.get("is_pardus"):
        notes.append("This is not Pardus – results may differ from real ETAP smartboards.")
    if not ld.get("available"):
        notes.append("logind is not reachable over D-Bus: suspend is disabled.")
    if rt.get("wakealarm") and not rt.get("writable"):
        notes.append("RTC wake alarm exists but is not writable: install the udev rule from packaging/udev.")
    if not rt.get("wakealarm"):
        notes.append("No RTC wake alarm: the board cannot wake itself; only display-off mode is safe.")
    if "deep" not in rt.get("mem_sleep", "") and rt.get("mem_sleep"):
        notes.append("Only s2idle sleep is available: savings during suspend may be smaller – measure it.")
    if not tools["xset"] and not tools["gdbus"]:
        notes.append("No tool to switch the display off (install x11-xserver-utils).")
    return notes
