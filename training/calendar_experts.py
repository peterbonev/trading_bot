"""Offline feature parity contract for native calendar expert ABI 2."""
import math
from calendar_corpus import decode, require

BASE_NUMERIC, BASE_INPUT, CALENDAR = 2232, 2562, 18
NUMERIC, INPUT = BASE_NUMERIC + CALENDAR, BASE_INPUT + CALENDAR


def prepare(wire, mean, scale, required, fit_end):
    p = decode(wire)
    require(0 < fit_end < p.origin, 'normalizer fit cutoff')
    return _prepare_packet(p, mean, scale, required)


def _prepare_packet(p, mean, scale, required):
    # Shared numeric kernel. Inference uses prepare() and its strict cutoff.
    # Training callers must independently prove packet/fold admission.
    require(len(mean) == len(scale) == NUMERIC
            and len(required) == 6, 'normalizer')
    require(all(math.isfinite(m) and math.isfinite(s) and s > 0
                for m, s in zip(mean, scale))
            and mean[BASE_NUMERIC+2] == 0 and scale[BASE_NUMERIC+2] == 1, 'scales')
    bits = tuple((mask >> i) & 1 for mask in p.masks for i in range(55))
    for mask, req in zip(p.masks, required):
        require(type(req) is int and req > 0 and req & 1 and req >> 55 == 0
                and mask & req == req, 'required mask')
    for j, (v, valid) in enumerate(zip(p.ratios, bits)):
        i = j % 55
        if valid and (i in (11,12) or 33 <= i < 39):
            require(v in (-1,0,1), 'categorical')
        if valid and 39 <= i < 48:
            require(v in (0,1), 'pattern')
    x = [(v-m)/s if j >= 330 or bits[j] else 0.
         for j,(v,m,s) in enumerate(zip(p.ratios+p.trailing, mean, scale))]
    _,dep,run,_,_,reopened,closed,jump = p.calendar[:8]
    cal = (p.origin-dep,run,int(bool(reopened)),p.origin-reopened if reopened else 0,
           closed,jump)+p.calendar[8:]
    x += list(bits)
    x += [0. if not reopened and 3 <= i <= 5 else
          (v-mean[BASE_NUMERIC+i])/scale[BASE_NUMERIC+i] for i,v in enumerate(cal)]
    require(len(x)==INPUT and all(math.isfinite(v) for v in x), 'features')
    return tuple(x)
