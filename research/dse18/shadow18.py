"""Shadow log of next-hour volatility forecasts, and comparison with what the
system already measures. Research only: reads candles, writes a log, decides
nothing and has no order authority.

  log     fit the tighter method (tight18) on the 2025 corpus and append one hash-chained
          record per origin of another corpus. A record holds only what was
          known at its origin.
  compare check the chain, then score the logged values against what happened.

Usage:
  python shadow18.py log --ratios-bin B --vol-bin B --train <npz> --corpus <npz> \\
      --instrument EURUSDT --out log.jsonl [--from 2026-01-01] [--skip-month 2]
  python shadow18.py compare --train <npz> --corpus <npz> --log log.jsonl \\
      --ratios-bin B --vol-bin B
"""
import argparse
import datetime as dt
import hashlib
import json
import subprocess
from pathlib import Path

import numpy as np

import risk18 as r
import risk18_walk as w
import tight18
from build_corpus18r import FUT, INSTRUMENTS, STRIDE, sessions

VOL_RECORD = np.dtype([("origin", "<u8"), ("atr_relative", "<f8"), ("ewma", "<f8")])
STATES = ("UNKNOWN", "CLEAR", "TRANSIENT", "PERSISTENT", "RECOVERING")
EXISTING = ("atr_m1_bps", "ewma_m1_bps", "atr_h1_bps")


def native_volatility(binary, z, name):
    spec, t = INSTRUMENTS[name], z["bar_t"]
    opens = sessions(spec["kind"], int(t[0]) - 1, int(t[-1]))
    text = [f"{spec['calendar_id']} {STRIDE} {len(opens)}"] + [f"{a} {b}" for a, b in opens]
    text += [f"{m} " + " ".join(repr(float(x)) for x in bar) for m, bar in zip(t.tolist(), z["bar_ohlc"])]
    done = subprocess.run([str(binary)], input="\n".join(text).encode(), capture_output=True)
    if done.returncode:
        raise RuntimeError(f"extractor failed {done.returncode}: {done.stderr.decode()}")
    out = np.frombuffer(done.stdout, dtype=VOL_RECORD)
    return {int(o): (1e4 * a, 1e4 * e) for o, a, e in out.tolist()}


def table(args, path, name):
    """Rows with the forecast inputs plus the existing measures at each origin."""
    data, z = r.load(args.ratios_bin, path, name), np.load(path)
    vol = native_volatility(args.vol_bin, z, name)
    atr_h1 = 1e4 * data["ratios"][:, 4 * 55 + 2].astype(np.float64)
    keep = np.array([int(o) in vol for o in data["origin"]]) & np.isfinite(atr_h1) & (atr_h1 > 0)
    data = {k: ({t: a[keep] for t, a in v.items()} if k == "y" else v[keep]) for k, v in data.items()}
    data["atr_m1_bps"], data["ewma_m1_bps"] = np.array([vol[int(o)] for o in data["origin"]]).T
    data["atr_h1_bps"] = atr_h1[keep]
    at = np.searchsorted(z["origin"], data["origin"])
    data["state"], data["ready"] = z["state"][at], z["evidence_ready"][at]
    return data


def chain(previous, record):
    body = json.dumps(record, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256((previous + body).encode()).hexdigest()


def write_log(path, records):
    previous = "0" * 64
    with open(path, "x") as out:  # never overwrite an existing log
        for sequence, record in enumerate(records, 1):
            record = dict(record, sequence=sequence, shadow_only=True, previous=previous)
            previous = chain(previous, record)
            out.write(json.dumps(dict(record, hash=previous), sort_keys=True, separators=(",", ":")) + "\n")


def read_log(path):
    previous, out = "0" * 64, []
    for number, line in enumerate(Path(path).read_text().splitlines(), 1):
        record = json.loads(line)
        claimed = record.pop("hash")
        if record["sequence"] != number or record["previous"] != previous or chain(previous, record) != claimed:
            raise ValueError(f"log chain broken at record {number}")
        previous = claimed
        out.append(record)
    return out


def make_log(args):
    train, data = table(args, args.train, "EURUSDT"), table(args, args.corpus, args.instrument)
    keep = np.ones(len(data["day"]), bool)
    if args.start:
        keep &= data["day"] >= (dt.date.fromisoformat(args.start) - dt.date(1970, 1, 1)).days
    if args.skip_month:
        keep &= w.month_of(data["day"]) != args.skip_month
    both = {k: ({t: np.r_[a, data[k][t][keep]] for t, a in v.items()} if k == "y"
                else np.concatenate([v, data[k][keep]])) for k, v in train.items()}
    fit = np.arange(len(both["day"])) < len(train["day"])
    forecast = w.forecasts(both, "volatility", fit, ~fit)
    test = {k: ({t: a[keep] for t, a in v.items()} if k == "y" else v[keep]) for k, v in data.items()}
    bps = {"forecast_bps": tight18.forecast(train, test), "previous_bps": forecast[w.CHOSEN],
           "simple_bps": forecast[w.BENCHMARK["volatility"]]}
    bps = {k: np.exp(v) - r.FLOOR_BPS for k, v in bps.items()}
    rows = np.flatnonzero(keep)
    write_log(args.out, ({"instrument": args.instrument, "origin_minute": int(data["origin"][i]),
                          "origin_utc": dt.datetime.fromtimestamp(int(data["origin"][i]) * 60, dt.timezone.utc)
                          .strftime("%Y-%m-%dT%H:%MZ"),
                          "model": tight18.NAME,
                          **{k: round(float(v[n]), 4) for k, v in bps.items()},
                          **{k: round(float(data[k][i]), 5) for k in EXISTING},
                          "dse18_state": STATES[int(data["state"][i])], "dse18_ready": int(data["ready"][i])}
                         for n, i in enumerate(rows)))
    print("logged", len(rows), "records to", args.out)


def ranks(x):
    out = np.empty(len(x))
    out[np.argsort(x, kind="stable")] = np.arange(len(x))
    return out


def metrics(prediction, truth):
    busiest = truth >= np.quantile(truth, .9)
    flagged = np.argsort(prediction, kind="stable")[-int(busiest.sum()):]
    return {"r2": round(float(1 - np.mean((prediction - truth) ** 2) / truth.var()), 4),
            "rank_corr": round(float(np.corrcoef(ranks(prediction), ranks(truth))[0, 1]), 4),
            "busiest_tenth_caught": round(float(busiest[flagged].mean()), 4)}


def compare(train, data, records):
    """Score the log. Existing measures are put on the target's scale by a
    linear fit on the training year, so they are not penalised for units."""
    where = {int(o): i for i, o in enumerate(data["origin"])}
    at = np.array([where[rec["origin_minute"]] for rec in records])
    truth = data["y"]["volatility"][at]
    column = lambda k: np.array([rec[k] for rec in records], float)

    def calibrated(names):
        design = lambda get: np.column_stack([np.log(get(k) + 1e-9) for k in names] + [np.ones(len(get(names[0])))])
        coefficient = np.linalg.lstsq(design(lambda k: train[k]), train["y"]["volatility"], rcond=None)[0]
        return design(column) @ coefficient

    predictions = {k: calibrated([k]) for k in EXISTING}
    predictions["existing_combined"] = calibrated(list(EXISTING))
    for name, key in (("simple", "simple_bps"), ("previous", "previous_bps"), ("tighter", "forecast_bps")):
        predictions[name] = np.log(column(key) + r.FLOOR_BPS)
    out = {"records": len(records), "days": int(len(np.unique(data["day"][at]))),
           "measures": {k: metrics(p, truth) for k, p in predictions.items()}}
    errors = {k: (p - truth) ** 2 for k, p in predictions.items()}
    for other in ("existing_combined", "previous"):
        gain, base = errors[other] - errors["tighter"], errors[other].mean()
        low, high = r.day_bootstrap(gain, data["day"][at])
        out["tighter_error_cut_pct_vs_" + other] = [round(float(100 * v / base), 2)
                                                    for v in (gain.mean(), low, high)]

    ready = np.array([rec["dse18_ready"] == 1 for rec in records])
    persistent = np.array([rec["dse18_state"] == "PERSISTENT" for rec in records]) & ready
    busiest = truth >= np.quantile(truth, .9)
    out["dse18_collapse_signal"] = {
        "flagged_share_of_ready": round(float(persistent[ready].mean()), 4),
        "flagged_that_were_busiest": round(float(busiest[persistent].mean()), 4) if persistent.any() else None,
        "busiest_that_were_flagged": round(float(persistent[busiest & ready].mean()), 4)}
    return out


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("command", choices=("log", "compare"))
    for flag in ("--ratios-bin", "--vol-bin", "--train", "--corpus"):
        parser.add_argument(flag, required=True)
    parser.add_argument("--instrument", default="EURUSDT")
    parser.add_argument("--out")
    parser.add_argument("--log")
    parser.add_argument("--from", dest="start")
    parser.add_argument("--skip-month", type=int)
    args = parser.parse_args()
    if args.command == "log":
        if not args.out:
            parser.error("log needs --out")
        return make_log(args)
    if not args.log:
        parser.error("compare needs --log")
    records = read_log(args.log)
    name = records[0]["instrument"]
    print(json.dumps(compare(table(args, args.train, "EURUSDT"), table(args, args.corpus, name), records), indent=1))


if __name__ == "__main__":
    main()
