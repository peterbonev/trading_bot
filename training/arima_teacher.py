"""Causal ARIMA(1,1,0) auxiliary teacher for offline supervision only."""
from dataclasses import dataclass
import math
from joint_argmax import HORIZONS


@dataclass(frozen=True)
class ArimaTeacher:
    info_start_ms: int
    fit_end_ms: int
    intercept: float
    phi: float
    forecast_bps: tuple
    residual_variance: float


def fit_teacher(closes, origin_ms):
    """Conditional least squares on M1 log-price differences in bps.

    closes is a sequence of (completed UTC minute in ms, positive price).
    It must end at the origin's completed minute. No future samples accepted.
    Flat/constant differences use the intercept-only nested model. Unstable
    fitted AR coefficients are rejected, not silently used as forecasts.
    """
    if type(origin_ms) is not int or origin_ms <= 0:
        raise ValueError("invalid origin")
    rows = tuple(closes)
    if len(rows) < 33 or rows[-1][0] != origin_ms//60000*60000:
        raise ValueError("insufficient or misaligned history")
    prev = None
    logp = []
    for t, p in rows:
        if (type(t) is not int or t <= 0 or t % 60000 or t > origin_ms or
                (prev is not None and t-prev != 60000) or
                not math.isfinite(p) or p <= 0):
            raise ValueError("invalid completed M1 history")
        prev = t
        logp.append(math.log(p))
    r = [10000*(b-a) for a, b in zip(logp, logp[1:])]
    x, y = r[:-1], r[1:]
    mx, my = math.fsum(x)/len(x), math.fsum(y)/len(y)
    ss = math.fsum((v-mx)**2 for v in x)
    # Numerical degeneracy of constant log returns is not meaningful AR signal.
    phi = (math.fsum((a-mx)*(b-my) for a, b in zip(x, y))/ss
           if ss > 1e-18*len(x) else 0.)
    if not math.isfinite(phi) or abs(phi) >= 1:
        raise ValueError("unstable AR fit")
    intercept = my-phi*mx
    variance = math.fsum((b-intercept-phi*a)**2 for a, b in zip(x, y))/len(x)
    last, total, out = r[-1], 0., []
    for h in range(1, max(HORIZONS)+1):
        last = intercept+phi*last
        total += last
        if h in HORIZONS:
            out.append(total)
    if not all(math.isfinite(v) for v in (intercept, variance, *out)):
        raise ValueError("nonfinite ARIMA teacher")
    return ArimaTeacher(rows[0][0], rows[-1][0], intercept, phi, tuple(out), variance)
