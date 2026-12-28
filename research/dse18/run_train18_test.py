"""Contract tests for the DSE.18 training driver (no recovered artifacts needed)."""
import subprocess
import sys
import tempfile
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from corpus18 import DSE17_INPUT, DSE18_INPUT, STATE_VALUES
from evidence18 import FEATURE_COUNT, UNKNOWN
from run_train18 import unavailable_evidence


def main():
    base = np.random.default_rng(1).normal(size=(3, DSE17_INPUT)).astype(np.float32)
    rows = unavailable_evidence(base)
    assert rows.shape == (3, DSE18_INPUT) and np.array_equal(rows[:, :DSE17_INPUT], base)
    expected = np.zeros(DSE18_INPUT - DSE17_INPUT, np.float32)
    expected[FEATURE_COUNT + STATE_VALUES.index(UNKNOWN)] = 1
    assert np.array_equal(rows[:, DSE17_INPUT:], np.tile(expected, (3, 1)))
    with tempfile.TemporaryDirectory() as td:
        command = [sys.executable, "-B", str(HERE / "run_train18.py"), "--dse17-dir", td, "--dse7-dir", td, "--out", td]
        blocked = subprocess.run(command, capture_output=True, text=True)
        assert blocked.returncode == 2 and "BLOCKED" in blocked.stderr
        missing = subprocess.run(command + ["--allow-missing-evidence"], capture_output=True, text=True)
        assert missing.returncode != 0 and not (Path(td) / "results.json").exists()
    print("DSE18 driver contracts PASS: unavailable evidence is UNKNOWN, missing inputs fail closed")


if __name__ == "__main__":
    main()
