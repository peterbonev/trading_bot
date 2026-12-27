"""Download 1-minute candles from Twelve Data into per-year .csv.gz files.

The API key is read from TWELVE_DATA_API_KEY and is never printed. Timestamps
are kept in Australia/Sydney, matching the files already committed. Re-running
skips windows that are already stored.
"""
import argparse
import datetime as dt
import gzip
import json
import os
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

URL = "https://api.twelvedata.com/time_series"
TIMEZONE = "Australia/Sydney"
PAUSE_SECONDS = 8.0  # free plan: 8 requests per minute
WINDOW_DAYS = 3      # at most 4320 candles, below the 5000 per request limit
FULL_DAY = 600


class DailyLimit(Exception):
    pass


def windows(start, end):
    """Monday-Thursday and Thursday-Sunday windows covering [start, end]."""
    day = start - dt.timedelta(start.weekday())
    while day <= end:
        for offset in (0, WINDOW_DAYS):
            a = day + dt.timedelta(offset)
            if a <= end:
                yield a, a + dt.timedelta(WINDOW_DAYS)
        day += dt.timedelta(7)


def covered(rows, a, b):
    counts = {}
    for stamp in rows:
        counts[stamp[:10]] = counts.get(stamp[:10], 0) + 1
    days = (a + dt.timedelta(i) for i in range((b - a).days))
    return all(counts.get(d.isoformat(), 0) >= FULL_DAY for d in days if d.weekday() != 6)


def load(path):
    if not path.exists():
        return {}
    with gzip.open(path, "rt") as handle:
        return {line.split(",", 1)[0]: line.rstrip("\n") for line in handle if line.strip()}


def save(path, rows):
    path.parent.mkdir(parents=True, exist_ok=True)
    text = "".join(rows[key] + "\n" for key in sorted(rows))
    with open(path, "wb") as raw, gzip.GzipFile(filename="", mode="wb", fileobj=raw, mtime=0) as handle:
        handle.write(text.encode())


def parse(payload):
    """API JSON -> {timestamp: csv line}. Raises on limits and errors."""
    if payload.get("status") != "ok":
        code, message = payload.get("code"), str(payload.get("message", ""))
        if code == 429:
            raise DailyLimit(message)
        if "no data is available" in message.lower():
            return {}
        raise RuntimeError(f"Twelve Data error {code}: {message}")
    return {v["datetime"]: ",".join([v["datetime"]] + [repr(float(v[k])) for k in ("open", "high", "low", "close")])
            for v in payload["values"]}


def request(symbol, a, b, key):
    query = urllib.parse.urlencode({"symbol": symbol, "interval": "1min", "start_date": a.isoformat(),
                                    "end_date": b.isoformat(), "outputsize": 5000, "timezone": TIMEZONE,
                                    "apikey": key})
    try:
        with urllib.request.urlopen(f"{URL}?{query}", timeout=60) as response:
            return json.load(response)
    except urllib.error.HTTPError as error:
        try:
            return json.load(error)
        except ValueError:
            raise RuntimeError(f"HTTP {error.code}") from None
    except urllib.error.URLError as error:
        raise RuntimeError(f"network error: {error.reason}") from None


def fetch(symbol, start, end, out, get, max_requests, pause=PAUSE_SECONDS):
    """Fill out/SYMBOL_YEAR.csv.gz. Returns (requests used, finished)."""
    name = symbol.replace("/", "")
    files, used, limited = {}, 0, 0
    for a, b in windows(start, end):
        path = out / f"{name}_{a.year}.csv.gz"
        rows = files.setdefault(path, load(path))
        if covered(rows, a, b):
            continue
        while True:
            if used >= max_requests:
                return used, False
            used += 1
            try:
                rows.update(parse(get(symbol, a, b)))
                limited = 0
                break
            except DailyLimit:
                limited += 1
                if limited >= 3:  # a minute limit clears after one wait; the daily one does not
                    return used, False
                time.sleep(65 if pause else 0)
        if rows:
            save(path, rows)
        time.sleep(pause)
    return used, True


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--request", required=True, help="JSON with symbols, start, end")
    parser.add_argument("--out", required=True)
    parser.add_argument("--max-requests", type=int, default=750)
    args = parser.parse_args()
    key = os.environ.get("TWELVE_DATA_API_KEY")
    if not key:
        sys.exit("TWELVE_DATA_API_KEY is not set (add it as a repository secret)")
    want = json.loads(Path(args.request).read_text())
    start, end = (dt.date.fromisoformat(want[k]) for k in ("start", "end"))
    left = args.max_requests
    for symbol in want["symbols"]:
        used, done = fetch(symbol, start, end, Path(args.out),
                           lambda s, a, b: request(s, a, b, key), left)
        left -= used
        print(f"{symbol}: {used} requests, {'complete' if done else 'stopped at limit; run again later'}")
        if not done:
            break


if __name__ == "__main__":
    main()
