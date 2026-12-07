import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from tahta_uykuda.config import load_config  # noqa: E402


@pytest.fixture
def cfg(tmp_path):
    c = load_config("/nonexistent/config.toml")
    c["general"]["data_dir"] = str(tmp_path)
    return c
