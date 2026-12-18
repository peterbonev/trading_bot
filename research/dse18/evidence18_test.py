"""Native/Python parity and determinism for DSE.18 causal evidence."""
import math
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from evidence18 import EvidenceTracker, panel_evaluate


def run(dump):
    result = subprocess.run([dump], check=True, capture_output=True, text=True, timeout=30)
    assert result.stderr == ""
    return result.stdout


def parse_packet(lines, at):
    p = lines[at].split()
    assert p[0] == "P" and len(p) == 10
    packet = {
        "origin": int(p[1]),
        "calendar_id": int(p[3]),
        "dependency_start": int(p[4]),
        "run_minutes": int(p[5]),
        "closures": int(p[6]),
        "resets": int(p[7]),
        "reopened": int(p[8]),
        "closed_minutes": int(p[9]),
        "frames": [],
    }
    for f in range(6):
        row = lines[at + 1 + f].split()
        assert row[0] == "F" and int(row[1]) == f and len(row) == 14
        values = [0.0] * 55
        values[0], values[2], values[7], values[8], values[9], values[10] = map(float, row[3:9])
        values[11], values[12], values[52], values[53], values[54] = map(float, row[9:14])
        packet["frames"].append({"mask": int(row[2]), "v": values})
    return packet, int(p[2]), lines[at + 7]


def verify_output(expected, row):
    toks = row.split()
    assert toks[0] == "O" and len(toks) == 1 + 15 + 48
    ints = list(map(int, toks[1:16]))
    actual_v = list(map(float, toks[16:]))
    keys = ("state", "evidence_ready", "essential_missing", "stale", "transient", "persistent", "recovery_confirmed", "closure_break", "missing_open_reset", "unknown_reason", "risk_streak", "calm_streak", "frame_valid_mask", "frame_missing_mask", "feature_mask")
    for key, got in zip(keys, ints):
        assert expected[key] == got, (key, expected[key], got)
    for i, (want, got) in enumerate(zip(expected["v"], actual_v)):
        assert math.isfinite(got)
        assert abs(want - got) <= 1e-12 * max(1.0, abs(want)), (i, want, got)


def main():
    dump = sys.argv[1]
    native = run(dump)
    assert native == run(dump), "native evidence replay is nondeterministic"
    lines = native.splitlines()
    tracker = EvidenceTracker()
    at = records = 0
    while at < len(lines) and lines[at].startswith("P "):
        packet, asof, output_line = parse_packet(lines, at)
        expected = tracker.update(packet, asof)
        assert expected is not None
        verify_output(expected, output_line)
        at += 8
        records += 1
    assert records == 23 and at < len(lines)
    panel = lines[at].split()
    assert panel[0] == "Q" and len(panel) == 9
    got = panel_evaluate([.95, .90, .05, .10], [1, 1, 1, 0])
    assert got is not None
    values = list(map(float, panel[3:]))
    assert got["available"] == int(panel[1]) and got["n"] == int(panel[2])
    for key, value in zip(("mean", "maximum", "dispersion", "corroboration", "contradiction", "uncertainty"), values):
        assert abs(got[key] - value) <= 1e-12 * max(1.0, abs(got[key])), (key, got[key], value)
    print(f"DSE.18 Python/C parity PASS: {records} causal records, {records * 48} feature values, panel disagreement")


if __name__ == "__main__":
    main()
