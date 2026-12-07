"""System power control (agent side): suspend via logind and RTC wake alarms.

⚠️  REQUIRES REAL HARDWARE TESTING. This code follows the documented Linux
interfaces, but it has NOT been validated on Pardus ETAP smartboards yet.
Use ``mode = "observe"`` first, then run docs/HARDWARE_TEST.md before
enabling ``mode = "full"``.

Permissions (minimum necessary):
* Suspend: the agent's system user is allowed to call logind ``Suspend``
  by the polkit rule in packaging/polkit.
* RTC alarm: the udev rule in packaging/udev gives the ``tahta-uykuda``
  group write access to ``/sys/class/rtc/rtc0/wakealarm`` only.
* The agent never runs as root and never shuts the computer down, so open
  applications and unsaved work stay in RAM.
"""
from __future__ import annotations

import logging
import platform
import time
from pathlib import Path
from typing import Optional

from . import run

log = logging.getLogger(__name__)
WAKEALARM = Path("/sys/class/rtc/rtc0/wakealarm")


class PowerBackend:
    """Interface. ``dry_run`` backends only log what they would do."""
    dry_run = True

    def set_wake_alarm(self, epoch: float) -> bool:
        raise NotImplementedError

    def clear_wake_alarm(self) -> None:
        raise NotImplementedError

    def suspend(self) -> bool:
        raise NotImplementedError

    def sleep_inhibitors(self) -> list[str]:
        return []


class DryRunPower(PowerBackend):
    """Used on non-Linux computers, in observe mode and in tests. Never touches the system."""

    def __init__(self):
        self.calls: list[tuple] = []

    def set_wake_alarm(self, epoch: float) -> bool:
        self.calls.append(("wake_alarm", epoch))
        log.info("[dry-run] would set RTC wake alarm for %s", time.ctime(epoch))
        return True

    def clear_wake_alarm(self) -> None:
        self.calls.append(("clear_alarm",))

    def suspend(self) -> bool:
        self.calls.append(("suspend",))
        log.info("[dry-run] would suspend now")
        return True


class LinuxPower(PowerBackend):
    dry_run = False

    def set_wake_alarm(self, epoch: float) -> bool:
        """Program the RTC and READ IT BACK. Suspend is only allowed if this returns True."""
        try:
            WAKEALARM.write_text("0")              # the kernel requires clearing first
            WAKEALARM.write_text(str(int(epoch)))
            ok = abs(int(WAKEALARM.read_text().strip() or 0) - int(epoch)) <= 2
        except (OSError, ValueError) as exc:
            log.warning("Cannot set RTC wake alarm: %s", exc)
            return False
        if not ok:
            log.warning("RTC wake alarm read-back mismatch")
        return ok

    def clear_wake_alarm(self) -> None:
        try:
            WAKEALARM.write_text("0")
        except OSError:
            pass

    def suspend(self) -> bool:
        code, _ = run(["busctl", "call", "org.freedesktop.login1", "/org/freedesktop/login1",
                       "org.freedesktop.login1.Manager", "Suspend", "b", "false"], timeout=10)
        if code != 0:
            log.warning("logind Suspend failed (exit %s)", code)
        return code == 0

    def sleep_inhibitors(self) -> list[str]:
        """Applications that asked the system not to sleep/idle (video players, browsers in fullscreen ...)."""
        code, out = run(["systemd-inhibit", "--list", "--no-pager", "--no-legend"])
        if code != 0:
            return []
        who = []
        for line in out.splitlines():
            parts = line.split()
            if len(parts) >= 6 and ("idle" in line or "sleep" in line) and "block" in line:
                name = parts[0]
                if name not in ("NetworkManager", "ModemManager", "UPower", "Unattended", "gdm", "tahta-uykuda"):
                    who.append(name)
        return sorted(set(who))


def make_backend(mode: str) -> PowerBackend:
    if mode == "full" and platform.system() == "Linux":
        return LinuxPower()
    return DryRunPower()
