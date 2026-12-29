"""Block A inputs: technical ratios of the deterministic system plus summary numbers.

Everything is computed from bars at or before the forecast origin. Volume is
left out: its meaning in the EUR/USD files is not known.
"""
import datetime as dt
from zoneinfo import ZoneInfo

import numpy as np
import pandas as pd

import inputs18 as n
import risk18 as r
import shadow18 as s
import tight18 as t
import usual18 as u

SESSIONS = (("Asia/Tokyo", 9), ("Europe/London", 8), ("America/New_York", 8))
MOMENTS = (("Europe/London", 16), ("America/New_York", 17))  # 4 pm fix, rollover


def utc_minute(day, zone, hour):
    local = dt.datetime.combine(dt.date(1970, 1, 1) + dt.timedelta(int(day)), dt.time(hour), ZoneInfo(zone))
    return int(local.timestamp()) // 60


def calendar(origin):
    days, inverse = np.unique(origin // 1440, return_inverse=True)
    columns = []
    for zone, hour in SESSIONS:
        since = (origin - np.array([utc_minute(d, zone, hour) for d in days])[inverse]) % 1440
        columns += [(since < 540).astype(float), since / 1440]
    for zone, hour in MOMENTS:
        columns.append(((np.array([utc_minute(d, zone, hour) for d in days])[inverse] - origin) % 1440) / 1440)
    date = [dt.date(1970, 1, 1) + dt.timedelta(int(d)) for d in days]
    edge = np.array([[(d + dt.timedelta(3)).month != d.month,
                      (d + dt.timedelta(3)).month != d.month and d.month % 3 == 0] for d in date], float)
    return np.column_stack(columns + [edge[inverse]])


def price_path(ohlc, returns, at, hour_vol):
    """Signed moves and distances in units of the current 60-minute volatility (bps)."""
    ret = returns.astype(np.float64)
    total = np.r_[0.0, np.cumsum(ret)]
    close = ohlc[:, 3]
    columns = []
    for w in (5, 60, 240, 1440):
        move = (total[at + 1] - total[np.maximum(at + 1 - w, 0)]) / (hour_vol * np.sqrt(w / 60))
        columns += [move, np.minimum(move, 0)]
    for w in (60, 240):
        net = total[at + 1] - total[np.maximum(at + 1 - w, 0)]
        path = n.trailing(np.abs(ret), at, w)[0] * n.trailing(ret, at, w)[1]
        columns.append(np.abs(net) / (path + 1e-12))
    square = n.trailing(ret ** 2, at, 240)[0]
    for lag in range(1, 6):
        product = ret * np.r_[np.zeros(lag), ret[:-lag]]
        columns.append(n.trailing(product, at, 240)[0] / (square + 1e-12))
    for w in (1440, 7200):
        high = pd.Series(ohlc[:, 1]).rolling(w, min_periods=1).max().to_numpy()[at]
        low = pd.Series(ohlc[:, 2]).rolling(w, min_periods=1).min().to_numpy()[at]
        columns += [1e4 * np.log(high / close[at]) / hour_vol, 1e4 * np.log(close[at] / low) / hour_vol]
    for step in (0.005, 0.01):
        columns.append(np.abs(close[at] - np.round(close[at] / step) * step) / step)
    return np.column_stack(columns)


def add(args, path, name):
    """Rows of shadow18.table with data["new"] set to the block A inputs."""
    data = s.table(args, path, name)
    z = np.load(path)
    bar_t, returns, ohlc = z["bar_t"], z["bar_return_bps"], z["bar_ohlc"]
    at = np.searchsorted(bar_t, data["origin"])
    assert np.array_equal(bar_t[at], data["origin"])
    simple = data["simple"]
    now = np.exp(simple[:, 2]) - r.FLOOR_BPS / 10 + 1e-9  # per-minute volatility, bps
    hour_vol = now * np.sqrt(60) + r.FLOOR_BPS

    ratios = data["ratios"].astype(np.float64)
    speed = ratios[:, t.columns([52, 53])] / ohlc[at, 3][:, None] * 1e4 / hour_vol[:, None]
    existing = np.column_stack([np.log(data[k] + 1e-9) for k in s.EXISTING])

    ret = returns.astype(np.float64)
    extremes = []
    for w in (60, 240):
        largest = pd.Series(np.abs(ret)).rolling(w, min_periods=1).max().to_numpy()[at]
        fourth = n.trailing(ret ** 4, at, w)[0] * w / 3
        extremes += [np.log(largest + 0.1), np.log(fourth + 1e-3)]
    five = pd.Series(ret ** 2).rolling(15, min_periods=1).mean()
    spread = np.log(np.sqrt(five) + 0.05).rolling(960, min_periods=2).std().to_numpy()[at]
    terms = [simple[:, 1] - simple[:, 3], simple[:, 2] - simple[:, 4]]
    quiet = [n.trailing((ret == 0).astype(float), at, w)[0] for w in (60, 240)]

    new = np.column_stack([simple, t.logs(data), np.arcsinh(speed), existing, n.range_group(ohlc, returns, at),
                           n.memory_group(returns, at), u.add(data, path)["new"], *terms, *extremes, spread,
                           price_path(ohlc, returns, at, hour_vol), calendar(data["origin"]), *quiet])
    return dict(data, new=np.nan_to_num(new, nan=0.0, posinf=0.0, neginf=0.0).astype(np.float32))
