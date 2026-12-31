"""Download Dukascopy bid/ask ticks around the scheduled releases.

Standard library only, so it runs on any computer or phone with Python 3
(Termux, Pydroid). No account or key. Only the minutes around each release are
kept (11 minutes before to 61 after), one .csv.gz per half year, so the files
stay small enough to attach. Downloaded hours are cached and a rerun continues
where it stopped. Times are UTC. Research data only, no order authority.

    python fetch_ticks.py                         # EUR/USD, 2022-2025
    python fetch_ticks.py --years 2023 --out ticks

The news file is looked for next to the script unless --news is given.
"""
import argparse
import calendar
import csv
import datetime as dt
import gzip
import lzma
import os
import re
import struct
import sys
import time
import urllib.error
import urllib.request

FEED = "https://datafeed.dukascopy.com/datafeed"
NEWS = "high_impact_eur_usd_2020_2026.csv"
BEFORE, AFTER = 660, 3660
RECORD = struct.Struct(">IIIff")  # ms since the hour, ask, bid, ask volume, bid volume
SCALE = {"EURUSD": 1e5, "GBPUSD": 1e5, "USDCHF": 1e5, "USDJPY": 1e3}


def url(instrument, hour, base=FEED):
    """The feed numbers months from zero."""
    d = dt.datetime.fromtimestamp(hour, dt.timezone.utc)
    return f"{base}/{instrument}/{d.year}/{d.month - 1:02d}/{d.day:02d}/{d.hour:02d}h_ticks.bi5"


def decode(raw, hour, scale):
    """[(epoch ms, bid, ask, volume)] of one hourly file; empty bytes mean no ticks."""
    if not raw:
        return []
    data = lzma.decompress(raw)
    if len(data) % RECORD.size:
        raise ValueError("truncated tick file")
    return [(hour * 1000 + ms, bid / scale, ask / scale, av + bv)
            for ms, ask, bid, av, bv in RECORD.iter_unpack(data)]


def releases(path, years, currencies=("EUR", "USD")):
    """Sorted epoch seconds of releases that carry a forecast."""
    out = set()
    with open(path, newline="", encoding="utf-8") as source:
        for row in csv.DictReader(source):
            if row["Currency"] not in currencies or not re.search(r"\d", row["Forecast"]):
                continue
            when = time.strptime(row["utc"], "%Y-%m-%d %H:%M:%S")
            if when.tm_year in years:
                out.add(calendar.timegm(when))
    return sorted(out)


def windows(times):
    """Overlapping [time - BEFORE, time + AFTER) windows merged."""
    out = []
    for t in times:
        if out and t - BEFORE <= out[-1][1]:
            out[-1][1] = t + AFTER
        else:
            out.append([t - BEFORE, t + AFTER])
    return out


def hours(window):
    return range(window[0] // 3600 * 3600, window[1], 3600)


def download(address, cache, tries=5, pause=0.2):
    path = os.path.join(cache, re.sub(r"\W+", "_", address.split("://")[-1]))
    if os.path.exists(path):
        with open(path, "rb") as f:
            return f.read()
    for attempt in range(tries):
        try:
            request = urllib.request.Request(address, headers={"User-Agent": "Mozilla/5.0"})
            with urllib.request.urlopen(request, timeout=30) as response:
                raw = response.read()
            break
        except urllib.error.HTTPError as error:
            if error.code == 404:  # no ticks that hour
                raw = b""
                break
            failure = error
        except OSError as error:
            failure = error
        time.sleep(2 ** attempt)
    else:
        raise OSError(f"{address}: {failure}")
    with open(path + ".part", "wb") as f:
        f.write(raw)
    os.replace(path + ".part", path)
    time.sleep(pause)
    return raw


def stamp(ms):
    d = dt.datetime.fromtimestamp(ms // 1000, dt.timezone.utc)
    return f"{d:%Y%m%d %H:%M:%S}.{ms % 1000:03d}"


def write(path, ticks):
    with gzip.open(path + ".part", "wt", newline="") as out:
        out.write("DateTime,Bid,Ask,Volume\n")
        for ms, bid, ask, volume in ticks:
            out.write(f"{stamp(ms)},{bid:.5f},{ask:.5f},{volume:.2f}\n")
    os.replace(path + ".part", path)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--instrument", default="EURUSD", choices=sorted(SCALE))
    parser.add_argument("--years", type=int, nargs="+", default=[2022, 2023, 2024, 2025])
    parser.add_argument("--news", default=os.path.join(os.path.dirname(os.path.abspath(__file__)), NEWS))
    if not os.path.exists(parser.get_default("news")):
        parser.set_defaults(news=os.path.join(os.path.dirname(os.path.abspath(__file__)), "data", "news", NEWS))
    parser.add_argument("--out", default="ticks")
    parser.add_argument("--base-url", default=FEED)
    a = parser.parse_args(argv)
    cache = os.path.join(a.out, "cache")
    os.makedirs(cache, exist_ok=True)
    halves = {}
    for window in windows(releases(a.news, set(a.years))):
        d = dt.datetime.fromtimestamp(window[0], dt.timezone.utc)
        halves.setdefault((d.year, 1 + (d.month > 6)), []).append(window)
    failed = []
    for (year, half), group in sorted(halves.items()):
        ticks, complete = [], True
        for window in group:
            for hour in hours(window):
                address = url(a.instrument, hour, a.base_url)
                try:
                    found = decode(download(address, cache), hour, SCALE[a.instrument])
                except (OSError, ValueError, lzma.LZMAError) as error:
                    failed.append(f"{address}: {error}")
                    complete = False
                    if len(failed) >= 3 and not ticks:
                        sys.exit("Feed not reachable:\n" + failed[0])
                    continue
                ticks += [x for x in found if window[0] * 1000 <= x[0] < window[1] * 1000]
        name = f"{a.instrument}_ticks_{year}_H{half}{'' if complete else '_incomplete'}.csv.gz"
        write(os.path.join(a.out, name), ticks)
        size = os.path.getsize(os.path.join(a.out, name)) / 1e6
        print(f"{name}: {len(group)} windows, {len(ticks)} ticks, {size:.1f} MB", flush=True)
    if failed:
        sys.exit(f"{len(failed)} hours failed; run again to retry. First: {failed[0]}")


if __name__ == "__main__":
    main()
