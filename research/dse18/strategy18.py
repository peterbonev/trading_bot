"""Direction from everything available, walk-forward (shadow only, no order authority).

Protocol, fixed and committed before the first run:
- Inputs: the 330 native ratios, the simple volatility features, the next-hour
  volatility forecast, returns and range position, hour and weekday, the release
  schedule and the latest surprise with the price's first reaction to it, and on
  Binance the volume, trade count and taker-buy share.
- Target: the return over 15, 60 or 240 minutes divided by the forecast
  volatility. Models: ridge and small boosted trees.
- Trade when |prediction| is in the top 10, 3 or 1 percent of the training
  predictions; all hours, or only forecast-high or release hours. Enter at the
  close one minute after the decision, exit after the horizon, one position at a
  time. 36 variants per track.
- Track real (EUR/USD): fit 2022, test 2023; fit 2022-2023, test 2024.
- Track binance (EUR/USDT): fit Jan-Aug 2025, test Sep-Dec 2025; fit 2025, test
  2026.
- A variant passes only if it earns more than 1 bps per trade after 1 bps cost
  in BOTH test periods with at least 50 trades in each, and the pooled day-t of
  net results is above 2.
- Luck check: the whole run again with the training targets shifted by 20 days;
  its number of passes is what chance alone gives.
- Real EUR/USD 2025 is not read. Only a passing variant would be tried on it.

Usage: python strategy18.py <highvol18.py style flags> --y2022 NPZ --filled2022 F
       --news CSV --binance-zips DIR [DIR ...]
"""
import argparse
import glob
import io
import itertools
import json
import zipfile

import numpy as np
import pandas as pd
from sklearn.ensemble import HistGradientBoostingRegressor
from sklearn.linear_model import Ridge

import horizons18 as h
import news18
import newsvol18 as nv
import risk18 as r
import shadow18 as s
import tight18 as t
from screen18 import day_t

HORIZONS, TOPS, GATES, MODELS = (15, 60, 240), (.10, .03, .01), ("any", "high_or_news"), ("ridge", "trees")
COST = 1.0


def flow(folders):
    """{close minute: (volume, trades, taker buy volume)} from Binance kline zips."""
    frames = []
    for path in sorted(p for folder in folders for p in glob.glob(folder + "/*.zip")):
        with zipfile.ZipFile(path) as z:
            f = pd.read_csv(io.BytesIO(z.read(z.namelist()[0])), header=None, usecols=[0, 5, 8, 9])
        unit = 60_000_000 if f[0].iloc[0] > 10 ** 14 else 60_000
        f[0] = f[0] // unit + 1
        frames.append(f)
    f = pd.concat(frames).drop_duplicates(0).set_index(0).sort_index()
    return f.index.to_numpy(np.int64), f.to_numpy(float)


def price_inputs(bar_t, close, at):
    logc = np.log(close)
    out = [1e4 * (logc[at] - logc[np.maximum(at - w, 0)]) for w in (1, 5, 15, 60, 240, 1440)]
    series = pd.Series(close)
    for w in (60, 1440):
        low, high = series.rolling(w, 1).min().to_numpy()[at], series.rolling(w, 1).max().to_numpy()[at]
        out.append((close[at] - low) / (high - low + 1e-12) - .5)
    day = 2 * np.pi * (bar_t[at] % 1440) / 1440
    out += [np.sin(day), np.cos(day), (bar_t[at] // 1440 + 3) % 7]
    return np.column_stack(out)


def surprise_inputs(votes, bar_t, close, origin):
    """Latest release with a forecast: its vote, first-minute move, age and move since."""
    when = np.array(sorted(votes), "datetime64[s]").astype(np.int64) // 60
    vote = np.array([votes[k] for k in sorted(votes)], float)
    out = np.zeros((len(origin), 4))
    last = np.searchsorted(when, origin - 2, "right") - 1  # its first minute is complete
    for i, k in enumerate(last):
        if k < 0 or origin[i] - when[k] > 240:
            continue
        a = np.searchsorted(bar_t, when[k], "right")  # bar closing at release + 1
        b = np.searchsorted(bar_t, origin[i])
        if a == 0 or a >= len(bar_t) or bar_t[a] != when[k] + 1:
            continue
        out[i] = (np.sign(vote[k]), 1e4 * np.log(close[a] / close[a - 1]), np.log1p(origin[i] - when[k]),
                  1e4 * np.log(close[b] / close[a]))
    return out


def flow_inputs(flows, bar_t, origin):
    minute, v = flows
    total = np.vstack([np.zeros(3), np.cumsum(v, 0)])
    end = np.searchsorted(minute, origin, "right")
    window = lambda w: total[end] - total[np.maximum(end - w, 0)]
    usual = window(28800) / 28800
    out = []
    for w in (1, 5, 15, 60, 240):
        x = window(w)
        out += [x[:, 2] / (x[:, 0] + 1e-9) - .5, np.log((x[:, 0] / w + 1) / (usual[:, 0] + 1)),
                np.log((x[:, 1] / w + 1) / (usual[:, 1] + 1))]
    return np.column_stack(out)


def prepare(data, z, filled, schedule, votes, flows):
    bar_t, ohlc = z["bar_t"], z["bar_ohlc"]
    close, origin = ohlc[:, 3], data["origin"]
    at = np.searchsorted(bar_t, origin)
    news = nv.inputs(schedule, origin)
    parts = [data["ratios"], data["simple"], price_inputs(bar_t, close, at), news,
             surprise_inputs(votes, bar_t, close, origin)]
    if flows is not None:
        parts.append(flow_inputs(flows, bar_t, origin))
    future, good = {}, {}
    real = ~np.isin(bar_t, filled)
    for horizon in HORIZONS:
        a = np.minimum(at + 1, len(bar_t) - 1)
        b = np.minimum(a + horizon, len(bar_t) - 1)
        good[horizon] = (b == a + horizon) & (bar_t[b] - bar_t[a] <= horizon + 10) & real[a] & real[b]
        future[horizon] = 1e4 * np.log(close[b] / close[a])
    return {"x": np.column_stack(parts).astype(np.float32), "origin": origin, "day": data["day"],
            "future": future, "good": good, "release": news[:, 3] > 0}


def join(parts):
    pick = lambda k: np.concatenate([p[k] for p in parts])
    return {"x": pick("x"), "origin": pick("origin"), "day": pick("day"), "vol": pick("vol"),
            "high": pick("high"), "release": pick("release"),
            "future": {k: np.concatenate([p["future"][k] for p in parts]) for k in HORIZONS},
            "good": {k: np.concatenate([p["good"][k] for p in parts]) for k in HORIZONS}}


def cut(p, keep):
    return {k: ({n: q[keep] for n, q in v.items()} if isinstance(v, dict) else v[keep]) for k, v in p.items()}


def fit_predict(kind, train, test, horizon, shift):
    keep = train["good"][horizon]
    x = np.column_stack([train["x"], train["vol"]])[keep]
    y = np.clip(train["future"][horizon] / train["vol"] / np.sqrt(horizon / 60), -4, 4)[keep]
    if shift:
        y = np.roll(y, 20 * 288)
    other = np.column_stack([test["x"], test["vol"]])
    if kind == "trees":
        m = HistGradientBoostingRegressor(max_leaf_nodes=7, max_iter=150, learning_rate=.02,
                                          min_samples_leaf=1500, random_state=18).fit(x, y)
        return m.predict(x), m.predict(other)
    mean = np.nan_to_num(np.nanmean(x, 0))
    sd = np.nan_to_num(np.nanstd(x, 0))
    sd = np.where(sd > 1e-9, sd, 1)
    scale = lambda q: np.nan_to_num(np.clip((q - mean) / sd, -5, 5))
    m = Ridge(alpha=3000.0).fit(scale(x), y)
    return m.predict(scale(x)), m.predict(scale(other))


def trades(test, pred, line, gate, horizon):
    allowed = test["good"][horizon] & (np.abs(pred) >= line)
    if gate == "high_or_news":
        allowed &= test["high"] | test["release"]
    out, free = [], -1
    for i in np.flatnonzero(allowed):
        if test["origin"][i] < free:
            continue
        out.append((np.sign(pred[i]) * test["future"][horizon][i], test["day"][i]))
        free = test["origin"][i] + horizon + 1
    return np.array(out, float).reshape(-1, 2)


def run(folds, shift):
    report = []
    for kind, horizon in itertools.product(MODELS, HORIZONS):
        fitted = [fit_predict(kind, train, test, horizon, shift) for train, test in folds]
        for top, gate in itertools.product(TOPS, GATES):
            q = [trades(test, out, np.quantile(np.abs(own), 1 - top), gate, horizon)
                 for (own, out), (_, test) in zip(fitted, folds)]
            net = [np.column_stack([x[:, 0] - COST, x[:, 1]]) for x in q]
            pooled = np.concatenate(net)
            report.append({
                "model": kind, "horizon": horizon, "top": top, "gate": gate,
                "periods": [{"trades": len(x), "gross_bps": round(float(x[:, 0].mean()), 2) if len(x) else 0.0} for x in q],
                "t_net": round(day_t(pooled), 2),
                "passed": bool(all(len(x) >= 50 and x[:, 0].mean() > 1 for x in net) and day_t(pooled) > 2)})
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    for flag in ("ratios-bin", "vol-bin", "b2025", "b2026", "y2022", "y2023", "y2024",
                 "filled2022", "filled2023", "filled2024", "news"):
        parser.add_argument("--" + flag, required=True)
    parser.add_argument("--binance-zips", nargs="+", required=True)
    a = parser.parse_args()
    calendar = pd.read_csv(a.news, dtype=str, keep_default_na=False)
    schedule, votes = nv.schedule(calendar), news18.releases(calendar)
    flows = flow(a.binance_zips)
    none = np.array([], np.int64)
    raw = {}
    for key, path, name, filled in (("b25", a.b2025, "EURUSDT", none), ("b26", a.b2026, "EURUSDT", none),
                                    ("r22", a.y2022, "EURUSD", h.filled_minutes(a.filled2022)),
                                    ("r23", a.y2023, "EURUSD", h.filled_minutes(a.filled2023)),
                                    ("r24", a.y2024, "EURUSD", h.filled_minutes(a.filled2024))):
        z = np.load(path)
        data = s.table(a, path, name)
        z = {k: z[k] for k in ("bar_t", "bar_ohlc", "bar_return_bps")}
        labelled = h.at_horizon((data, z, filled), 60)
        raw[key] = (data, z, filled, labelled, name)
    base = raw["b25"][3]
    out = {}
    for key, (data, z, filled, labelled, name) in raw.items():
        p = prepare(data, z, filled, schedule, votes, flows if name == "EURUSDT" else None)
        forecast = t.forecast(base, data)
        p["vol"] = np.maximum(np.exp(forecast) - r.FLOOR_BPS, .5)
        at = np.searchsorted(z["bar_t"], data["origin"])
        hour = np.sqrt(pd.Series(z["bar_return_bps"].astype(np.float64) ** 2).rolling(60).sum())
        average = hour.rolling(20 * 1440, min_periods=1440).mean().to_numpy()[at]
        p["high"] = np.nan_to_num(forecast >= np.log(1.5 * average + r.FLOOR_BPS), nan=0).astype(bool)
        out[key] = p
        print("prepared", key, p["x"].shape, flush=True)
    month = (out["b25"]["origin"] // 1440).astype("datetime64[D]").astype("datetime64[M]").astype(int) % 12 + 1
    tracks = {"real": [(out["r22"], out["r23"]), (join([out["r22"], out["r23"]]), out["r24"])],
              "binance": [(cut(out["b25"], month <= 8), cut(out["b25"], month > 8)), (out["b25"], out["b26"])]}
    for name, folds in tracks.items():
        for shift in (False, True):
            report = run(folds, shift)
            print(json.dumps({"track": name, "placebo": shift, "passes": sum(x["passed"] for x in report),
                              "variants": report}), flush=True)


if __name__ == "__main__":
    main()
