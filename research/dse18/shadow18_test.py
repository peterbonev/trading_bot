"""Contracts for shadow18: tamper-evident log, no overwrite, causal inputs.

Usage: python shadow18_test.py <vol18_extract>
"""
import json
import sys
import tempfile
from pathlib import Path

import numpy as np

import shadow18 as s
import tight18
from build_corpus18r import sessions


def rejects(error, action):
    try:
        action()
    except error:
        return True
    return False


def main():
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "log.jsonl"
        s.write_log(path, [{"origin_minute": m, "forecast_bps": 1.0} for m in (5, 10, 15)])
        assert [x["sequence"] for x in s.read_log(path)] == [1, 2, 3]
        assert all(x["shadow_only"] for x in s.read_log(path))
        assert rejects(FileExistsError, lambda: s.write_log(path, []))
        lines = path.read_text().splitlines()
        changed = json.loads(lines[1])
        changed["forecast_bps"] = 2.0
        for broken in ([lines[0], json.dumps(changed), lines[2]], [lines[0], lines[2]], lines[1:]):
            path.write_text("\n".join(broken) + "\n")
            assert rejects(ValueError, lambda: s.read_log(path))

    rng = np.random.default_rng(18)
    opens = sessions("fx", 29_000_000, 29_000_000 + 10 * 1440)
    t = np.concatenate([np.arange(a + 1, b + 1) for a, b in opens])
    close = np.exp(np.cumsum(rng.normal(0, 1e-4, len(t))))
    open_ = np.r_[close[0], close[:-1]]
    bars = np.column_stack([open_, np.maximum(open_, close) * 1.00005, np.minimum(open_, close) * .99995, close])
    full = s.native_volatility(sys.argv[1], {"bar_t": t, "bar_ohlc": bars}, "EURUSD")
    cut = len(t) // 2
    early = s.native_volatility(sys.argv[1], {"bar_t": t[:cut], "bar_ohlc": bars[:cut]}, "EURUSD")
    assert len(early) > 100 and all(full[k] == v for k, v in early.items())

    truth = rng.normal(size=1000)
    perfect = s.metrics(truth, truth)
    assert perfect == {"r2": 1.0, "rank_corr": 1.0, "busiest_tenth_caught": 1.0}
    def rows(n):
        return {"simple": rng.normal(size=(n, 10)), "ratios": np.abs(rng.normal(size=(n, 330))),
                "y": {"volatility": rng.normal(size=n)}}
    train, test = rows(3000), rows(50)
    first = tight18.forecast(train, test)
    test["y"]["volatility"] += 100
    assert first.shape == (50,) and np.array_equal(first, tight18.forecast(train, test))
    print("PASS shadow18")


if __name__ == "__main__":
    main()
