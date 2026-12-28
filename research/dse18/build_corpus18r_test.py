"""Checks the real-data corpus builder on a generated (not market) fixture."""
import datetime as dt
import sys
import tempfile
import zipfile
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import build_corpus18r as b


def fixture(kind, days=28):
    start = b.minute(dt.datetime(2026, 10, 4, tzinfo=dt.timezone.utc))
    rng = np.random.default_rng(5)
    price, bars = 100.0, {}
    for a, z in b.sessions(kind, start, start + days * 1440):
        for t in range(a + 1, z + 1):
            close = price * float(np.exp(rng.normal(0, 2e-4)))
            bars[t] = (price, max(price, close) * 1.00005, min(price, close) * .99995, close)
            price = close
    return bars


def main():
    binary = sys.argv[1]
    full = fixture("gold")
    out, counts = b.build_instrument(binary, "XAUUSD", full)
    assert counts["bars_missing_in_open_sessions"] == 0 and counts["bars_dropped_closed_market"] == 0
    assert len(out["origin"]) > 500 and out["y"].shape == (len(out["origin"]), 128)
    assert np.isfinite(out["evidence"]).all() and np.isfinite(out["y"]).all()
    assert (out["origin"] % b.STRIDE == 0).all()

    # Causality: removing the later bars leaves every earlier feature and label identical.
    cut = sorted(full)[len(full) * 3 // 4]
    part, _ = b.build_instrument(binary, "XAUUSD", {t: v for t, v in full.items() if t <= cut})
    n = len(part["origin"])
    assert n > 100
    for key in ("origin", "evidence", "feature_mask", "state", "y", "atr"):
        assert np.array_equal(part[key], out[key][:n]), key

    # A missing open minute must remove samples until the history is rebuilt.
    gap = out["origin"][len(out["origin"]) // 2]
    holed, counts = b.build_instrument(binary, "XAUUSD", {t: v for t, v in full.items() if t != gap})
    assert counts["bars_missing_in_open_sessions"] == 1
    assert not ((holed["origin"] >= gap - b.FUT) & (holed["origin"] < gap + b.HIST)).any()

    # Splits never let a label window cross a boundary.
    end = int(out["origin"][-1])
    split = b.split_labels(out["origin"], end)
    for earlier, later in ((0, 1), (1, 2)):
        if (split == earlier).any() and (split == later).any():
            assert out["origin"][split == earlier].max() + b.FUT < out["origin"][split == later].min()

    # Explicit split start times: same order and embargo rule.
    low, high = int(out["origin"][len(out["origin"]) // 3]), int(out["origin"][2 * len(out["origin"]) // 3])
    split = b.split_labels(out["origin"], end, (low, high))
    assert set(split.tolist()) == {-1, 0, 1, 2}
    for label, first, limit in ((0, 0, low), (1, low, high), (2, high, end + 1)):
        kept = out["origin"][split == label]
        assert kept.min() >= first and kept.max() + (b.FUT if label < 2 else 0) < limit
    try:
        b.split_labels(out["origin"], end, (high, low))
    except ValueError:
        pass
    else:
        raise AssertionError("reversed split starts accepted")

    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "bars.csv"
        path.write_text("2026-10-05 09:00:00,1,2,0.5,1.5\n")
        stamp = b.minute(dt.datetime(2026, 10, 4, 22, tzinfo=dt.timezone.utc))
        assert list(b.read_bars(path, "Australia/Sydney")) == [stamp + 1]
        # Binance zips: millisecond and microsecond epochs, always UTC.
        for scale in (1000, 1_000_000):
            zipped = Path(tmp) / f"k{scale}.zip"
            with zipfile.ZipFile(zipped, "w") as archive:
                archive.writestr("k.csv", f"{stamp * 60 * scale},1,2,0.5,1.5,9,0,0,1,0,0,0\n")
            assert b.read_bars(zipped, "Australia/Sydney") == {stamp + 1: (1.0, 2.0, 0.5, 1.5)}
    print("PASS build_corpus18r")


if __name__ == "__main__":
    main()
