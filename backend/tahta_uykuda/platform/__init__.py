"""Everything that touches the real operating system lives in this package.

Rule of thumb: nothing in here is used by the simulation, and every
function first *detects* whether a feature exists before using it.
"""
import shutil
import subprocess
from typing import Optional


def run(cmd: list[str], timeout: float = 3.0, env: Optional[dict] = None) -> tuple[int, str]:
    """Run a command safely (no shell, short timeout). Returns (exit code, stdout)."""
    if not shutil.which(cmd[0]):
        return 127, ""
    try:
        res = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout, env=env)
        return res.returncode, res.stdout.strip()
    except (subprocess.TimeoutExpired, OSError):
        return 124, ""
