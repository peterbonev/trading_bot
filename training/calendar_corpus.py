"""Offline-only TBRATIO2 reader and observed-tick coverage contract."""
from bisect import bisect_right
from dataclasses import dataclass
import math
import struct

FRAMES = (1, 5, 15, 30, 60, 240)
WIRE_BYTES = 18112
BASE_BYTES = 17952
SCHEMA = 'TBRATIO2/raw-330-mask6-trailing1902/calendar20'
UINT64_MAX = (1 << 64) - 1


def require(ok, message):
    if not ok:
        raise ValueError(message)


def uint(x):
    return type(x) is int and 0 <= x <= UINT64_MAX


@dataclass(frozen=True)
class Calendar:
    identity: int
    start: int
    end: int
    sessions: tuple  # immutable UTC minute boundaries [start,end)

    def __post_init__(self):
        require(uint(self.identity) and self.identity != 0 and uint(self.start)
                and uint(self.end) and self.start < self.end <= UINT64_MAX - 240
                and type(self.sessions) is tuple and self.sessions, 'calendar')
        last = self.start
        for interval in self.sessions:
            require(type(interval) is tuple and len(interval) == 2, 'interval')
            a, b = interval
            require(uint(a) and uint(b) and last <= a < b <= self.end, 'interval')
            last = b

    def open(self, minute):
        i = bisect_right(self.sessions, (minute, UINT64_MAX)) - 1
        return i >= 0 and minute < self.sessions[i][1]

    def expected(self, start, end):
        require(self.start <= start <= end <= self.end, 'coverage bounds')
        return sum(max(0, min(b, end) - max(a, start)) for a, b in self.sessions)


@dataclass(frozen=True)
class Provenance:
    source_sha256: str
    calendar_sha256: str
    instrument: str
    feed: str
    price_basis: str  # bid, ask or midpoint, never mixed

    def __post_init__(self):
        for digest in (self.source_sha256, self.calendar_sha256):
            require(isinstance(digest, str) and len(digest) == 64
                    and all(c in '0123456789abcdef' for c in digest), 'digest')
        require(isinstance(self.instrument, str) and self.instrument.strip()
                and isinstance(self.feed, str) and self.feed.strip()
                and self.price_basis in ('bid', 'ask', 'midpoint'), 'provenance')


@dataclass(frozen=True)
class Packet:
    origin: int
    ratios: tuple
    masks: tuple
    trailing: tuple
    calendar: tuple  # raw metadata, not normalized NN features
    schema: str = SCHEMA


def decode(data):
    require(isinstance(data, bytes) and len(data) == WIRE_BYTES, 'V2 size')
    magic, t, version, frames, width, n = struct.unpack_from('<8s5Q', data)
    require((magic, version, frames, width, n) == (b'TBRATIO2', 2, 6, 55, 1902)
            and t > 0, 'V2 header')

    def doubles(offset, count):
        values = struct.unpack_from(f'<{count}d', data, offset)
        require(all(math.isfinite(v) and not (v == 0 and math.copysign(1, v) < 0)
                    for v in values), 'noncanonical float')
        return values

    ratios, masks = [], []
    offset = 48
    for step in FRAMES:
        mask, = struct.unpack_from('<Q', data, offset)
        v = doubles(offset + 8, 55)
        require(mask >> 55 == 0 and mask & 1 and v[0] == (t % step) / step
                and all(mask & (1 << i) or x == 0 for i, x in enumerate(v)), 'mask/phase')
        masks.append(mask)
        ratios.extend(v)
        offset += 448
    trailing = doubles(offset, 1902)
    require(all(i % 6 < 2 or v >= 0 for i, v in enumerate(trailing)), 'trailing')
    m = struct.unpack_from('<7Qd12Q', data, BASE_BYTES)
    cid, dep, run, closures, resets, reopened, closed, jump = m[:8]
    require(cid and dep < t and 241 <= run <= t - dep, 'metadata bounds')
    doubles(BASE_BYTES + 56, 1)
    if reopened:
        require(closures and dep < reopened <= t and 0 < closed < reopened - dep
                and run == t - reopened + 1, 'closure metadata')
    else:
        require(closed == 0 and jump == 0 and run == t - dep, 'no closure metadata')
    for step, count, elapsed in zip(FRAMES, m[8:14], m[14:20]):
        at = t // step * step
        require(at > dep and 50 <= count <= (at - dep) // step
                and step <= elapsed <= at - dep - step and elapsed % step == 0, 'frame metadata')
    require(m[8] >= run and m[14] == 1, 'M1 metadata')
    return Packet(t, tuple(ratios), tuple(masks), trailing, m)


@dataclass(frozen=True)
class Bar:
    end: int  # completed UTC minute, same convention as native observer
    o: float
    h: float
    l: float
    c: float


def tick_bars(ticks, calendar, start, end):
    """Ordered (UTC nanoseconds, selected positive price); caller certifies watermark.

    Only complete minutes in [start,end) are accepted. Equal timestamps preserve
    source order. No forward fill, no sorting, no artificial closed/open bars.
    """
    require(uint(start) and uint(end) and calendar.start <= start < end <= calendar.end,
            'aggregation bounds')
    last_ns, minute, o, h, l, c = -1, None, 0, 0, 0, 0
    for ns, price in ticks:
        require(uint(ns) and ns >= last_ns and type(price) in (float, int)
                and math.isfinite(price) and price > 0, 'tick')
        k = ns // 60_000_000_000
        require(start <= k < end and calendar.open(k), 'tick outside open coverage')
        if k != minute:
            if minute is not None:
                yield Bar(minute + 1, o, h, l, c)
            minute, o, h, l = k, float(price), float(price), float(price)
        c = float(price)
        h, l = max(h, c), min(l, c)
        last_ns = ns
    if minute is not None:
        yield Bar(minute + 1, o, h, l, c)


def coverage(bars, calendar, start, end):
    """Count absent scheduled-open minutes; absence is not proof of feed loss."""
    require(uint(start) and uint(end) and calendar.start <= start < end <= calendar.end,
            'coverage bounds')
    previous, actual, run = start, 0, 0
    for bar in bars:
        require(uint(bar.end) and previous < bar.end <= end and calendar.open(bar.end - 1)
                and all(math.isfinite(v) and v > 0 for v in (bar.o, bar.h, bar.l, bar.c))
                and bar.l <= min(bar.o, bar.c) <= max(bar.o, bar.c) <= bar.h, 'bar coverage')
        run = run + 1 if bar.end == previous + 1 else 1
        previous, actual = bar.end, actual + 1
    expected = calendar.expected(start, end)
    missing = expected - actual
    return {'expected': expected, 'observed': actual, 'missing_open': missing,
            'closed': end - start - expected, 'last_contiguous': run if previous == end else 0,
            'complete': missing == 0 and expected > 0}


def admit(data, calendar, provenance):
    """Structural admission only. Does not authenticate source or prove coverage."""
    require(isinstance(provenance, Provenance), 'provenance required')
    p = decode(data)
    cid, dep, run, _, _, reopened, closed, _ = p.calendar[:8]
    require(cid == calendar.identity and calendar.start <= dep < p.origin <= calendar.end
            and calendar.expected(p.origin - run, p.origin) == run
            and calendar.expected(dep, p.origin) == p.calendar[8], 'calendar mismatch')
    if reopened:
        before = reopened - closed - 1
        require(before > dep and calendar.open(before - 1)
                and calendar.expected(before, reopened - 1) == 0, 'closure mismatch')
    return p, provenance


def admit_observed(data, calendar, provenance, bars):
    """Require observed M1 coverage for the full recursive dependency interval.

    This is not numerical parity with the native encoder or source authentication.
    Caller supplies the bars from the declared feed, clipped to [dependency,origin).
    """
    p, provenance = admit(data, calendar, provenance)
    report = coverage(bars, calendar, p.calendar[1], p.origin)
    require(report['complete'] and report['last_contiguous'] == p.calendar[2],
            'observed coverage incomplete')
    return p, provenance, report
