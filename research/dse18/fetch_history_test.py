"""Offline checks for the history downloader (no network)."""
import datetime as dt
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import fetch_history as f


def fake(symbol, a, b):
    values, t = [], dt.datetime.combine(a, dt.time())
    while t.date() < b:
        values.append({"datetime": str(t), "open": "1", "high": "1.1", "low": "0.9", "close": "1"})
        t += dt.timedelta(minutes=1)
    return {"status": "ok", "values": values}


def main():
    start, end = dt.date(2021, 3, 1), dt.date(2021, 3, 14)
    with tempfile.TemporaryDirectory() as tmp:
        out = Path(tmp)
        used, done = f.fetch("EUR/USD", start, end, out, fake, 3, pause=0)
        assert (used, done) == (3, False)
        used, done = f.fetch("EUR/USD", start, end, out, fake, 10, pause=0)
        assert (used, done) == (1, True)  # stored windows are not requested again
        rows = f.load(out / "EURUSD_2021.csv.gz")
        assert len(rows) == 12 * 1440 and rows["2021-03-01 00:00:00"] == "2021-03-01 00:00:00,1.0,1.1,0.9,1.0"
        limit = lambda *_: {"status": "error", "code": 429, "message": "out of API credits"}
        assert f.fetch("XAU/USD", start, end, out, limit, 10, pause=0) == (3, False)
    try:
        f.parse({"status": "error", "code": 401, "message": "bad key"})
    except RuntimeError:
        pass
    else:
        raise AssertionError("auth error must fail")
    print("PASS fetch_history")


if __name__ == "__main__":
    main()
