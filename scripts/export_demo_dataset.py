"""Generate the simulated demo dataset (data/sample/demo_samples.csv).

    backend/.venv/bin/python scripts/export_demo_dataset.py [weeks]

Every row is ONE simulated minute of ONE simulated board. Columns are the
same anonymous values a real board records (no personal data exists).
"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

from tahta_uykuda.config import load_config  # noqa: E402
from tahta_uykuda.db import Database  # noqa: E402
from tahta_uykuda.simulation import SchoolSimulator  # noqa: E402
from tahta_uykuda.store import samples_frame  # noqa: E402

weeks = int(sys.argv[1]) if len(sys.argv) > 1 else 1
cfg = load_config("/nonexistent")
db = Database(":memory:")
SchoolSimulator(db, cfg).reset(history_weeks=weeks, train=False)
df = samples_frame(db, "demo")
df.insert(0, "source", "demo")
out = ROOT / "data" / "sample" / "demo_samples.csv"
df.to_csv(out, index=False, float_format="%.2f")
print(f"{len(df)} simulated rows -> {out}")
