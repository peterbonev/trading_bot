"""Owner-approved (2026-12-28) research copy of candle files with short gaps filled.

A run of at most MAX_GAP missing in-session minutes gets flat candles at the
previous close, each marked filled=1. Longer gaps stay. Sources are not changed.
Native evidence rules are not changed. Do not use this data as recorded prices.

Usage: python fill18.py <in.csv.gz> <out.csv.gz>
"""
import csv
import datetime as dt
import gzip
import sys

from build_corpus18r import read_bars, sessions

MAX_GAP = 10


def fill(bars, opens, limit=MAX_GAP):
    """{minute: ohlc} -> (filled copy, set of added minutes)."""
    first, last = min(bars), max(bars)
    out, added, run, previous = dict(bars), set(), [], None
    for a, b in opens:
        for m in range(max(a + 1, first), min(b, last) + 1):
            if m not in bars:
                run.append(m)
                continue
            if previous is not None and 0 < len(run) <= limit:
                for gap in run:
                    out[gap] = (previous,) * 4
                added.update(run)
            run, previous = [], bars[m][3]
    return out, added


def main():
    source, target = sys.argv[1:3]
    bars = read_bars(source, "UTC")
    out, added = fill(bars, sessions("fx", min(bars) - 1, max(bars)))
    with open(target, "xb") as raw, gzip.GzipFile(filename="", mode="wb", fileobj=raw, mtime=0) as packed:
        for t in sorted(out):  # t is the completed minute; files store the open time
            stamp = dt.datetime.fromtimestamp((t - 1) * 60, dt.timezone.utc).strftime("%Y-%m-%d %H:%M:%S")
            packed.write((",".join([stamp, *map(repr, out[t]), str(int(t in added))]) + "\n").encode())
    print(f"{target}: {len(bars)} source candles, {len(added)} filled")


if __name__ == "__main__":
    main()
