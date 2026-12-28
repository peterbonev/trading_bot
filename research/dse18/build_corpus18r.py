"""Build the DSE.18-R1 research corpus from real completed M1 candles.

Research data only. It has no bid/ask, volume, predictor or reliability inputs,
no 11-family class labels, and uses an assumed round-trip cost. It is not a
recovered predecessor corpus and is not broker-qualification evidence.
"""
import argparse
import csv
import datetime as dt
import gzip
import hashlib
import itertools
import json
import subprocess
import zipfile
from pathlib import Path
from zoneinfo import ZoneInfo

import numpy as np

VERSION = "DSE18-R1"
HIST, FUT, STRIDE = 960, 60, 5
ASSUMED_COST_BPS = 4.0  # DSE.17 formula 2.5 + 1.5 * spread, with spread fixed at 1
ACTIONS = np.array(list(itertools.product([1, -1], [5, 15, 30, 60], [.25, .5, .75, 1.], [.5, 1., 1.5, 2.])))
INSTRUMENTS = {"EURUSD": {"calendar_id": 1801, "kind": "fx"}, "XAUUSD": {"calendar_id": 1802, "kind": "gold"},
               # Binance spot, a stand-in for EUR/USD: separate corpus, FX hours for comparability.
               "EURUSDT": {"calendar_id": 1803, "kind": "fx"}}
NEW_YORK = ZoneInfo("America/New_York")
SPLIT_DAYS = {"validation": 14, "test": 14}
RECORD = np.dtype([("origin", "<u8"), ("feature_mask", "<u8"), ("state", "<u4"), ("ready", "<u4"),
                   ("unknown_reason", "<u4"), ("pad", "<u4"), ("v", "<f8", 48)])


def minute(moment):
    return int(moment.timestamp()) // 60


def sessions(kind, first, last):
    """Declared open intervals [start,end) in UTC minutes. Holidays are not modelled."""
    out = []
    day = dt.datetime.fromtimestamp(first * 60, NEW_YORK).date() - dt.timedelta(8)
    end = dt.datetime.fromtimestamp(last * 60, NEW_YORK).date() + dt.timedelta(8)

    def at(date, hour):
        return minute(dt.datetime(date.year, date.month, date.day, hour, tzinfo=NEW_YORK))

    while day <= end:
        if kind == "fx" and day.weekday() == 6:  # Sunday 17:00 to Friday 17:00
            out.append((at(day, 17), at(day + dt.timedelta(5), 17)))
        if kind == "gold" and day.weekday() in (6, 0, 1, 2, 3):  # 18:00 to next 17:00
            out.append((at(day, 18), at(day + dt.timedelta(1), 17)))
        day += dt.timedelta(1)
    return [(a, b) for a, b in out if b > first and a < last]


def read_text(path):
    opener = gzip.open if str(path).endswith(".gz") else open
    with opener(path, "rt", newline="") as handle:
        return handle.read()


def binance_rows(path):
    """Binance kline zip -> (candle open time UTC, o, h, l, c). Times are ms before 2025, us after."""
    with zipfile.ZipFile(path) as archive:
        name, = [n for n in archive.namelist() if n.endswith(".csv")]
        for row in csv.reader(archive.read(name).decode().splitlines()):
            if not row[0].isdigit():
                continue
            seconds = int(row[0]) // (1_000_000 if len(row[0]) >= 16 else 1000)
            yield [dt.datetime.fromtimestamp(seconds, dt.timezone.utc).isoformat()] + row[1:5]


def read_bars(paths, timezone):
    """Candle files -> {completed UTC minute: ohlc}.

    CSV rows 'candle open time,o,h,l,c' (plain or .gz) in `timezone`, or Binance
    kline .zip files, whose epoch times are already UTC.
    """
    zone, bars = ZoneInfo(timezone), {}
    for path in [paths] if isinstance(paths, (str, Path)) else paths:
        rows = binance_rows(path) if str(path).endswith(".zip") else csv.reader(read_text(path).splitlines())
        for row in rows:
            stamp = dt.datetime.fromisoformat(row[0])
            t = minute(stamp if stamp.tzinfo else stamp.replace(tzinfo=zone)) + 1
            values = tuple(float(x) for x in row[1:5])
            o, h, l, c = values
            if not (0 < l <= min(o, c) and h >= max(o, c)) or not np.isfinite(values).all():
                raise ValueError(f"invalid candle {row}")
            if bars.setdefault(t, values) != values:
                raise ValueError(f"conflicting candle {row}")
    return bars


def in_session(bars, opens):
    """Return sorted (t, ohlc, session index) for candles inside declared sessions."""
    starts = np.array([a for a, _ in opens])
    out = []
    for t in sorted(bars):
        i = int(np.searchsorted(starts, t, side="left")) - 1
        if i >= 0 and t <= opens[i][1]:
            out.append((t, bars[t], i))
    return out


def extract(binary, calendar_id, opens, rows):
    text = [f"{calendar_id} {STRIDE} {len(opens)}"]
    text += [f"{a} {b}" for a, b in opens]
    text += [f"{t} " + " ".join(repr(x) for x in ohlc) for t, ohlc, _ in rows]
    done = subprocess.run([str(binary)], input="\n".join(text).encode(), capture_output=True)
    if done.returncode:
        raise RuntimeError(f"extractor failed {done.returncode}: {done.stderr.decode()}")
    return np.frombuffer(done.stdout, dtype=RECORD)


def continuity(rows, opens):
    """For each bar: bars since the last missing open minute, and since the last closure."""
    history = np.zeros(len(rows), np.int64)
    run = np.zeros(len(rows), np.int64)
    for i in range(1, len(rows)):
        (pt, _, ps), (t, _, s) = rows[i - 1], rows[i]
        contiguous = s == ps and t == pt + 1
        reopening = s == ps + 1 and pt == opens[ps][1] and t == opens[s][0] + 1
        history[i] = history[i - 1] + 1 if contiguous or reopening else 0
        run[i] = run[i - 1] + 1 if contiguous else 0
    return history, run


def utilities(past, future):
    """128 action utilities in ATR units, same rule as DSE.17 make()."""
    n = len(past)
    blocks = np.cumsum(past, 1)[:, -840:].reshape(n, 14, 60)
    atr = np.maximum(3, (blocks.max(2) - blocks.min(2)).mean(1))
    path = np.cumsum(future, 1)
    y = np.empty((n, len(ACTIONS)), np.float32)
    for j, (direction, horizon, stop, target) in enumerate(ACTIONS):
        p = path[:, :int(horizon)] * direction
        hit = (p <= -stop * atr[:, None]) | (p >= target * atr[:, None])
        index = np.where(hit.any(1), hit.argmax(1), int(horizon) - 1)
        y[:, j] = (np.minimum(p[np.arange(n), index], target * atr) - ASSUMED_COST_BPS) / atr
    return y, atr.astype(np.float32)


def build_instrument(binary, name, bars):
    spec = INSTRUMENTS[name]
    opens = sessions(spec["kind"], min(bars) - 1, max(bars))
    rows = in_session(bars, opens)
    if not rows:
        raise ValueError(f"{name}: no candles inside sessions")
    records = extract(binary, spec["calendar_id"], opens, rows)
    t = np.array([r[0] for r in rows], np.int64)
    close = np.array([r[1][3] for r in rows])
    returns = np.zeros(len(rows))
    returns[1:] = 1e4 * np.diff(np.log(close))
    history, run = continuity(rows, opens)
    index = np.searchsorted(t, records["origin"].astype(np.int64))
    # Labels need FUT contiguous later minutes; features need HIST earlier market minutes.
    keep = (history[index] >= HIST) & (index + FUT < len(rows))
    keep[keep] = run[index[keep] + FUT] >= run[index[keep]] + FUT
    records, index = records[keep], index[keep]
    past = returns[index[:, None] + np.arange(1 - HIST, 1)].astype(np.float32)
    future = returns[index[:, None] + np.arange(1, FUT + 1)].astype(np.float32)
    y, atr = utilities(past, future)
    out = {
        "origin": records["origin"].astype(np.int64), "bar_index": index.astype(np.int64),
        "evidence": records["v"].astype(np.float32), "feature_mask": records["feature_mask"].copy(),
        "state": records["state"].astype(np.int8), "evidence_ready": records["ready"].astype(np.uint8),
        "unknown_reason": records["unknown_reason"].astype(np.uint16), "y": y, "atr": atr,
        "bar_t": t, "bar_ohlc": np.array([r[1] for r in rows]), "bar_return_bps": returns.astype(np.float32),
    }
    counts = {"bars_in_session": len(rows), "bars_dropped_closed_market": len(bars) - len(rows),
              "bars_missing_in_open_sessions": int(sum(min(b, max(bars)) - max(a, min(bars) - 1)
                                                       for a, b in opens) - len(rows))}
    return out, counts


def split_labels(origin, end, starts=None):
    """0 train, 1 validation, 2 test, -1 embargo (label window crosses a boundary)."""
    if starts:
        validation, test = starts
        if not validation < test <= end:
            raise ValueError("need validation start < test start <= last candle")
    else:
        test = end - SPLIT_DAYS["test"] * 1440
        validation = test - SPLIT_DAYS["validation"] * 1440
    split = np.where(origin >= test, 2, np.where(origin >= validation, 1, 0)).astype(np.int8)
    for edge in (validation, test):
        split[(origin < edge) & (origin + FUT >= edge)] = -1
    return split


def build(binary, inputs, timezone, out_dir, version=VERSION, split_dates=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    data = {name: read_bars(path, timezone) for name, path in inputs.items()}
    end = max(max(bars) for bars in data.values())
    starts = None
    if split_dates:
        starts = [int(dt.datetime.strptime(day, "%Y-%m-%d").replace(tzinfo=dt.timezone.utc).timestamp()) // 60
                  for day in split_dates]
    manifest = {"version": version, "research_only": True, "history_minutes": HIST, "future_minutes": FUT,
                "origin_stride_minutes": STRIDE, "assumed_cost_bps": ASSUMED_COST_BPS,
                "source_timezone": timezone, "splits": {"0": "train", "1": "validation", "2": "test", "-1": "embargo"},
                "absent": ["bid/ask spread", "volume", "predictor", "reliability", "11-family class labels",
                           "holiday calendar"],
                "instruments": {}}
    for name, bars in data.items():
        arrays, counts = build_instrument(binary, name, bars)
        arrays["split"] = split_labels(arrays["origin"], end, starts)
        path = out_dir / f"{version}_{name}.npz"
        np.savez_compressed(path, **arrays)
        counts["samples"] = len(arrays["origin"])
        counts["samples_by_split"] = {str(k): int((arrays["split"] == k).sum()) for k in (0, 1, 2, -1)}
        counts["samples_by_state"] = {str(k): int((arrays["state"] == k).sum()) for k in range(5)}
        counts["samples_evidence_ready"] = int(arrays["evidence_ready"].sum())
        files = [inputs[name]] if isinstance(inputs[name], (str, Path)) else inputs[name]
        counts["input_sha256"] = {Path(f).name: hashlib.sha256(Path(f).read_bytes()).hexdigest() for f in files}
        counts["file_sha256"] = hashlib.sha256(path.read_bytes()).hexdigest()
        manifest["instruments"][name] = counts
    if split_dates:
        manifest["split_start_utc"] = {"validation": split_dates[0], "test": split_dates[1]}
    (out_dir / "manifest.json").write_text(json.dumps(manifest, indent=1) + "\n")
    return manifest


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--eurusdt", nargs="+", help="Binance EURUSDT kline zips")
    parser.add_argument("--extractor", required=True, help="path to the corpus18_extract binary")
    parser.add_argument("--eurusd", nargs="+")
    parser.add_argument("--xauusd", nargs="+")
    parser.add_argument("--timezone", required=True, help="IANA zone of the CSV timestamps")
    parser.add_argument("--out", required=True)
    parser.add_argument("--version", default=VERSION, help="corpus version label")
    parser.add_argument("--split-starts", nargs=2, metavar=("VALIDATION", "TEST"),
                        help="UTC dates (YYYY-MM-DD) where validation and test begin")
    args = parser.parse_args()
    inputs = {"EURUSD": args.eurusd, "XAUUSD": args.xauusd, "EURUSDT": args.eurusdt}
    inputs = {name: files for name, files in inputs.items() if files}
    if not inputs:
        parser.error("give at least one instrument input")
    print(json.dumps(build(args.extractor, inputs, args.timezone, args.out, args.version, args.split_starts), indent=1))


if __name__ == "__main__":
    main()
