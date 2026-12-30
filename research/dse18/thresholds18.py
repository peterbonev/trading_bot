"""Thresholding rules on the native technical ratios (shadow only).

A rule is one ratio beyond a threshold, or two such conditions together,
optionally only in the middle and fourth volatility fifths, held 60 or 240
bars, long or short. All 330 ratios are scale free or in ATR units, so a
threshold means the same in different years.

Declared before the first run:
  discover (real 2022 and 2023): at least 200 origins on 40 days in each year,
    over 1 bps gross in the same direction in both, |t| over 3 across days;
    keep the 20 strongest that share less than half their origins;
  confirm (real 2024): one position at a time, over 1 bps gross and t over 2;
  final (EUR/USDT 2026): scored only for confirmed rules.
The same search on time-shifted returns shows what chance alone produces.

Usage: python thresholds18.py <screen18.py data flags>
"""
import argparse
import itertools
import json

import numpy as np

import horizons18 as h
import risk18_walk as w
import screen18 as c
import shadow18 as s
import tight18 as t

HOLDS = (60, 240)
FRAMES = ("M1", "M5", "M15", "M30", "H1", "H4")
NAMES = (["age", "current", "atr", "bb_width", "bb_z", "bb_low", "bb_high", "macd", "rsi", "roc", "adx", "regime",
          "di", "momentum1", "momentum2", "momentum3"] + [f"pivot{i}" for i in range(7)]
         + [f"ma{i}" for i in range(4)] + [f"ma_pair{i}" for i in range(6)] + [f"cross{i}" for i in range(6)]
         + [f"pattern{i}" for i in range(9)] + ["body", "upper", "lower", "range", "velocity", "accel", "vol_change"])
SHIFTS = (11, 23, 37, 53, 71)  # placebo: days the outcomes are moved by


def conditions(x, cuts):
    """[N, K] rows meeting each condition; `cuts` is [(column, op, threshold, label)]."""
    out = np.zeros((len(x), len(cuts)), bool)
    for k, (j, op, value, _) in enumerate(cuts):
        out[:, k] = x[:, j] <= value if op == "<=" else x[:, j] >= value
    return out


def thresholds(x):
    cuts = []
    for j in range(x.shape[1]):
        name = f"{FRAMES[j // 55]}.{NAMES[j % 55]}"
        v = x[:, j][np.isfinite(x[:, j])]
        if len(v) < 1000:
            continue
        if len(np.unique(v)) <= 3:  # flags and signs
            cuts += [(j, op, val, f"{name} {op} {val:+g}") for op, val in ((">=", 0.5), ("<=", -0.5))]
            continue
        for q, op in ((.1, "<="), (.2, "<="), (.8, ">="), (.9, ">=")):
            value = float(np.quantile(v, q))
            cuts.append((j, op, value, f"{name} {op} {value:.4g}"))
    return cuts


def day_stats(mask, outcome, day):
    """Per condition: origins, days, mean outcome and a day-clustered t."""
    days, inverse = np.unique(day, return_inverse=True)
    onehot = np.zeros((len(day), len(days)), np.float32)
    onehot[np.arange(len(day)), inverse] = 1
    m = mask.astype(np.float32)
    count = onehot.T @ m
    total = onehot.T @ (m * outcome[:, None].astype(np.float32))
    n = count.sum(0)
    mean = total.sum(0) / np.maximum(n, 1)
    spread = np.sqrt(((total - count * mean) ** 2).sum(0)) / np.maximum(n, 1)
    return n, (count > 0).sum(0), mean, np.where(spread > 0, mean / np.maximum(spread, 1e-12), 0)


def discover(masks, years, hold, gate, shift=0):
    """Indices and signs of the conditions that pass the discovery rule."""
    per = []
    for key, mask in zip(("r22", "r23"), masks):
        rows = years[key]
        ok = rows["ok"][hold] & rows["gate"][gate]
        outcome = rows["ret"][hold]
        if shift:
            _, start = np.unique(rows["day"], return_index=True)
            outcome = np.roll(outcome, int(start[shift]))
        per.append(day_stats(mask[ok], outcome[ok], rows["day"][ok]))
    (n1, d1, m1, t1), (n2, d2, m2, t2) = per
    pooled = (t1 + t2) / np.sqrt(2)
    keep = ((n1 >= 200) & (n2 >= 200) & (d1 >= 40) & (d2 >= 40) & (np.sign(m1) == np.sign(m2))
            & (np.minimum(np.abs(m1), np.abs(m2)) > 1) & (np.abs(pooled) > 3))
    return [(int(k), float(np.sign(m1[k])), float(abs(pooled[k]))) for k in np.flatnonzero(keep)]


def trades(rows, mask, way, hold, gate):
    q = c.run(rows["close"], rows["at"], np.full(len(rows["at"]), int(way)),
              mask & rows["gate"][gate] & rows["ok"][hold], rows["day"], hold)
    return {"trades": len(q), "gross_bps": round(float(q[:, 0].mean()), 2) if len(q) else 0.0,
            "t": round(c.day_t(q), 1)}


def search(years, cuts, singles, shift=0):
    """Discovery over singles and pairs, then the 2024 confirmation."""
    def found_in(masks, labels):
        out = []
        for hold, gate in itertools.product(HOLDS, c.GATES):
            out += [{"rule": labels[k], "way": way, "score": score, "hold": hold, "gate": gate}
                    for k, way, score in discover(masks, years, hold, gate, shift)]
        return out

    labels = [(k,) for k in range(len(cuts))]
    found = found_in([singles["r22"], singles["r23"]], labels)
    # Pairs are built from the conditions that score best on the discovery years alone.
    ranking = np.zeros(len(cuts))
    for hold in HOLDS:
        total = 0
        for key in ("r22", "r23"):
            rows = years[key]
            outcome = rows["ret"][hold]
            if shift:
                _, start = np.unique(rows["day"], return_index=True)
                outcome = np.roll(outcome, int(start[shift]))
            total = total + day_stats(singles[key][rows["ok"][hold]], outcome[rows["ok"][hold]],
                                      rows["day"][rows["ok"][hold]])[3]
        ranking = np.maximum(ranking, np.abs(total) / np.sqrt(2))
    best = np.argsort(-ranking)[:60]
    pairs = [(a, b) for a, b in itertools.combinations(best.tolist(), 2) if cuts[a][0] != cuts[b][0]]
    joined = [np.stack([singles[key][:, a] & singles[key][:, b] for a, b in pairs], 1) for key in ("r22", "r23")]
    found += found_in(joined, pairs)

    def mask(key, rule):
        return singles[key][:, list(rule)].all(1)

    chosen = []
    for item in sorted(found, key=lambda q: -q["score"]):
        here = mask("r23", item["rule"])
        if all((here & mask("r23", o["rule"])).sum() < 0.5 * (here | mask("r23", o["rule"])).sum() for o in chosen):
            chosen.append(item)
        if len(chosen) == 20:
            break
    for item in chosen:
        item["years"] = {key: trades(years[key], mask(key, item["rule"]), item["way"], item["hold"], item["gate"])
                         for key in ("r22", "r23", "r24")}
        check = item["years"]["r24"]
        item["confirmed"] = bool(check["gross_bps"] > 1 and check["t"] > 2)
        if item["confirmed"] and not shift:
            item["years"]["b26"] = trades(years["b26"], mask("b26", item["rule"]), item["way"],
                                          item["hold"], item["gate"])
    return len(found), chosen


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    for flag in ("ratios-bin", "vol-bin", "b2025", "b2026", "y2022", "y2023", "y2024",
                 "filled2022", "filled2023", "filled2024"):
        parser.add_argument("--" + flag, required=True)
    a = parser.parse_args()
    none = np.array([], np.int64)
    raw = {}
    for key, path, name, filled in (("b25", a.b2025, "EURUSDT", none), ("b26", a.b2026, "EURUSDT", none),
                                    ("r22", a.y2022, "EURUSD", h.filled_minutes(a.filled2022)),
                                    ("r23", a.y2023, "EURUSD", h.filled_minutes(a.filled2023)),
                                    ("r24", a.y2024, "EURUSD", h.filled_minutes(a.filled2024))):
        z = np.load(path)
        data = s.table(a, path, name)
        if key == "b26":
            keep = w.month_of(data["day"]) != 2
            data = {k: ({n: q[keep] for n, q in x.items()} if k == "y" else x[keep]) for k, x in data.items()}
        raw[key] = data, {k: z[k] for k in ("bar_t", "bar_return_bps", "bar_ohlc")}, filled
    fit = h.at_horizon(raw["b25"], 60)
    edges = {venue: np.quantile(t.forecast(fit, h.at_horizon(raw[source], 60)), [.2, .4, .6, .8])
             for venue, source in (("real", "r23"), ("binance", "b25"))}
    years = {}
    for key in ("r22", "r23", "r24", "b26"):
        data, bars, filled = raw[key]
        at = np.searchsorted(bars["bar_t"], data["origin"])
        close = bars["bar_ohlc"][:, 3]
        fifth = np.searchsorted(edges["binance" if key == "b26" else "real"], t.forecast(fit, data))
        rows = {"at": at, "close": close, "day": data["day"], "x": data["ratios"].astype(np.float64),
                "gate": {g: np.isin(fifth, f) for g, f in c.GATES.items()}, "ok": {}, "ret": {}}
        for hold in HOLDS:
            ok = h.labels(bars["bar_t"], bars["bar_return_bps"], data["origin"], hold, filled)[1]
            end = np.minimum(at + hold, len(close) - 1)
            rows["ok"][hold] = ok
            rows["ret"][hold] = 1e4 * (close[end] / close[at] - 1)
        years[key] = rows
    cuts = thresholds(np.concatenate([years["r22"]["x"], years["r23"]["x"]]))
    singles = {key: conditions(years[key]["x"], cuts) for key in years}
    passed, chosen = search(years, cuts, singles)
    for item in chosen:
        item["rule"] = " and ".join(cuts[k][3] for k in item["rule"])
        item["direction"] = "long" if item.pop("way") > 0 else "short"
    report = {"conditions": len(cuts), "passed_discovery": passed, "kept": len(chosen),
              "confirmed_2024": sum(x["confirmed"] for x in chosen), "rules": chosen, "placebo": []}
    for shift in SHIFTS:
        passed, fake = search(years, cuts, singles, shift)
        report["placebo"].append({"shift_days": shift, "passed_discovery": passed, "kept": len(fake),
                                  "confirmed_2024": sum(x["confirmed"] for x in fake)})
    print(json.dumps(report))


if __name__ == "__main__":
    main()
