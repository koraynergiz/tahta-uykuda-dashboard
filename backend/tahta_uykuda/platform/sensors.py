"""Session-side sensors and display control (runs inside the teacher's desktop session).

PRIVACY: these functions read only *how long ago* the last input happened,
whether a media player reports "Playing", and process NAMES. They never
read keystrokes, touch positions, window contents, screenshots, camera or
microphone.

⚠️  The D-Bus calls follow GNOME / freedesktop specifications. Which ones
work depends on the Pardus ETAP version – ``tahta-uykuda detect`` and
docs/HARDWARE_TEST.md tell you which path is used on your board.
"""
from __future__ import annotations

import ctypes
import ctypes.util
import os
import re
from pathlib import Path
from typing import Optional

from . import run


# ------------------------------------------------------------------ idle time
def _idle_gnome_mutter() -> Optional[float]:
    code, out = run(["gdbus", "call", "--session", "--dest", "org.gnome.Mutter.IdleMonitor",
                     "--object-path", "/org/gnome/Mutter/IdleMonitor/Core",
                     "--method", "org.gnome.Mutter.IdleMonitor.GetIdletime"], timeout=2)
    m = re.search(r"(\d+)", out) if code == 0 else None
    return int(m.group(1)) / 1000.0 if m else None


def _idle_xprintidle() -> Optional[float]:
    code, out = run(["xprintidle"], timeout=2)
    return int(out) / 1000.0 if code == 0 and out.isdigit() else None


class _XScreenSaverInfo(ctypes.Structure):
    _fields_ = [("window", ctypes.c_ulong), ("state", ctypes.c_int), ("kind", ctypes.c_int),
                ("til_or_since", ctypes.c_ulong), ("idle", ctypes.c_ulong), ("eventMask", ctypes.c_ulong)]


_X = {"tried": False, "xlib": None, "xss": None, "dpy": None}


def _idle_xss() -> Optional[float]:
    """Direct X11 call (no extra package needed if libXss is installed)."""
    if not _X["tried"]:
        _X["tried"] = True
        try:
            xlib = ctypes.cdll.LoadLibrary(ctypes.util.find_library("X11") or "libX11.so.6")
            xss = ctypes.cdll.LoadLibrary(ctypes.util.find_library("Xss") or "libXss.so.1")
            xlib.XOpenDisplay.restype = ctypes.c_void_p
            xlib.XDefaultRootWindow.restype = ctypes.c_ulong
            xlib.XDefaultRootWindow.argtypes = [ctypes.c_void_p]
            xss.XScreenSaverAllocInfo.restype = ctypes.POINTER(_XScreenSaverInfo)
            xss.XScreenSaverQueryInfo.argtypes = [ctypes.c_void_p, ctypes.c_ulong, ctypes.POINTER(_XScreenSaverInfo)]
            dpy = xlib.XOpenDisplay(None)
            if dpy:
                _X.update(xlib=xlib, xss=xss, dpy=dpy)
        except OSError:
            pass
    if not _X["dpy"]:
        return None
    info = _X["xss"].XScreenSaverAllocInfo()
    if not _X["xss"].XScreenSaverQueryInfo(_X["dpy"], _X["xlib"].XDefaultRootWindow(_X["dpy"]), info):
        return None
    return info.contents.idle / 1000.0


def idle_seconds() -> tuple[Optional[float], str]:
    """Seconds since the last touch / mouse / keyboard input, and which method was used."""
    for name, fn in (("mutter", _idle_gnome_mutter), ("xss", _idle_xss), ("xprintidle", _idle_xprintidle)):
        try:
            value = fn()
        except Exception:  # sensor failures must never crash the helper
            value = None
        if value is not None:
            return value, name
    return None, "none"


# ------------------------------------------------------------------- media
def media_playing() -> bool:
    """True if any MPRIS media player (VLC, browsers, Totem, ...) reports 'Playing'."""
    code, out = run(["gdbus", "call", "--session", "--dest", "org.freedesktop.DBus", "--object-path",
                     "/org/freedesktop/DBus", "--method", "org.freedesktop.DBus.ListNames"], timeout=2)
    if code != 0:
        return False
    for name in re.findall(r"'(org\.mpris\.MediaPlayer2\.[^']+)'", out):
        c, status = run(["gdbus", "call", "--session", "--dest", name, "--object-path", "/org/mpris/MediaPlayer2",
                         "--method", "org.freedesktop.DBus.Properties.Get", "org.mpris.MediaPlayer2.Player",
                         "PlaybackStatus"], timeout=2)
        if c == 0 and "Playing" in status:
            return True
    return False


def session_idle_inhibited() -> bool:
    """GNOME: an application asked the session not to go idle (flag 8 = idle)."""
    code, out = run(["gdbus", "call", "--session", "--dest", "org.gnome.SessionManager", "--object-path",
                     "/org/gnome/SessionManager", "--method", "org.gnome.SessionManager.IsInhibited", "8"], timeout=2)
    return code == 0 and "true" in out


# ------------------------------------------------------------- presentations
def protected_app_running(patterns: list[str]) -> Optional[str]:
    """Return the first configured pattern found in a running process command line (names only)."""
    uid = os.getuid() if hasattr(os, "getuid") else None
    proc = Path("/proc")
    if not proc.is_dir():
        return None
    lowered = [p.lower() for p in patterns]
    for pid_dir in proc.iterdir():
        if not pid_dir.name.isdigit():
            continue
        try:
            if uid is not None and pid_dir.stat().st_uid != uid:
                continue
            cmd = (pid_dir / "cmdline").read_bytes().replace(b"\0", b" ").decode(errors="ignore").lower()
        except OSError:
            continue
        exe = cmd.split(" ", 1)[0].rsplit("/", 1)[-1]
        for pat in lowered:
            if (" " in pat and pat in cmd) or (" " not in pat and exe == pat):
                return pat
    return None


def fullscreen_window() -> bool:
    """X11 only: is the active window fullscreen (slideshow, video)?"""
    code, out = run(["xprop", "-root", "_NET_ACTIVE_WINDOW"], timeout=2)
    m = re.search(r"(0x[0-9a-f]+)", out) if code == 0 else None
    if not m or m.group(1) == "0x0":
        return False
    code, out = run(["xprop", "-id", m.group(1), "_NET_WM_STATE"], timeout=2)
    return code == 0 and "_NET_WM_STATE_FULLSCREEN" in out


# ---------------------------------------------------------------- display
def display_off() -> bool:
    session = os.environ.get("XDG_SESSION_TYPE", "")
    if session == "wayland" or not os.environ.get("DISPLAY"):
        code, _ = run(["gdbus", "call", "--session", "--dest", "org.gnome.Mutter.DisplayConfig", "--object-path",
                       "/org/gnome/Mutter/DisplayConfig", "--method", "org.freedesktop.DBus.Properties.Set",
                       "org.gnome.Mutter.DisplayConfig", "PowerSaveMode", "<int32 3>"])
        if code == 0:
            return True
    code, _ = run(["xset", "dpms", "force", "off"])
    return code == 0


def display_on() -> bool:
    code, _ = run(["gdbus", "call", "--session", "--dest", "org.gnome.Mutter.DisplayConfig", "--object-path",
                   "/org/gnome/Mutter/DisplayConfig", "--method", "org.freedesktop.DBus.Properties.Set",
                   "org.gnome.Mutter.DisplayConfig", "PowerSaveMode", "<int32 0>"])
    if code == 0:
        return True
    code, _ = run(["xset", "dpms", "force", "on"])
    return code == 0
