import subprocess
import sys
from pathlib import Path


def test_simulation_never_loads_power_control():
    """Demo mode must not even import the module that can suspend the computer."""
    code = ("import sys; import tahta_uykuda.simulation, tahta_uykuda.server.app; "
            "print('tahta_uykuda.platform.power' in sys.modules)")
    out = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True,
                         cwd=Path(__file__).resolve().parents[1])
    assert out.stdout.strip() == "False", out.stderr


def test_no_shutdown_commands_anywhere():
    root = Path(__file__).resolve().parents[1] / "tahta_uykuda"
    text = "\n".join(p.read_text() for p in root.rglob("*.py"))
    for forbidden in ('"poweroff"', '"shutdown"', "PowerOff", '"reboot"'):
        assert forbidden not in text
