"""R92: offline quote synchronization. No network, accounts, or orders."""
import argparse
import bisect
import csv
import hashlib
import json
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation, ROUND_HALF_EVEN
from pathlib import Path


@dataclass(frozen=True)
class Quote:
    bid: Decimal
    ask: Decimal
    bid_ms: int
    ask_ms: int

    @property
    def mid(self):
        return (self.bid + self.ask) / 2

    @property
    def spread_bps(self):
        return (self.ask - self.bid) / self.mid * 10000


def integer(v):
    if type(v) is int:
        return v
    if isinstance(v, str) and v and (v.isascii() and v.lstrip('-').isdigit() and v.count('-') <= 1):
        return int(v)
    raise ValueError('expected integer')


def price(v):
    try:
        d = Decimal(str(v))
    except InvalidOperation as e:
        raise ValueError('invalid price') from e
    if not d.is_finite() or d <= 0:
        raise ValueError('invalid price')
    return d


def window(start, end):
    if type(start) is not int or type(end) is not int or not 0 <= start < end <= 2147483646001:
        raise ValueError('invalid half-open UTC millisecond window')


def decode_ctrader(rows, start, end, digits):
    """Signed cumulative deltas (newest first); price scale 1e5.

    Equal timestamps retain source-side order after reversal; inter-side ordering
    at the same millisecond is unknown. This is not a fill simulator.
    """
    window(start, end)
    if type(digits) is not int or not 0 <= digits <= 8:
        raise ValueError('invalid symbol digits')
    out = []
    quantum = Decimal(1).scaleb(-digits)
    t = None
    for row in rows:
        delta = integer(row['timestamp'])
        if t is None:
            t = delta
        else:
            if delta > 0:
                raise ValueError('positive newest-first timestamp delta')
            t += delta
        if not start <= t < end:
            raise ValueError('tick outside requested window')
        p = price((Decimal(integer(row['tick'])) / 100000).quantize(quantum, rounding=ROUND_HALF_EVEN))
        out.append((t, p))
    return list(reversed(out))


def load_pepperstone(raw, symbol, start, end):
    # R91 uses an inclusive request end. No hasMore evidence survives its export.
    if [integer(x) for x in raw['window_ms']] != [start, end - 1]:
        raise ValueError('Pepperstone window mismatch')
    sid = integer(raw['symbols'][symbol])
    specs = [s for s in raw['specifications'] if integer(s['symbolId']) == sid]
    if len(specs) != 1:
        raise ValueError('missing or ambiguous symbol specifications')
    digits = integer(specs[0]['digits'])
    sides = raw['ticks'][symbol]
    return tuple(decode_ctrader(sides[s], start, end, digits) for s in ('bid', 'ask'))


def load_dukascopy(path, start, end):
    window(start, end)
    bid, ask = [], []
    with Path(path).open(newline='', encoding='utf-8') as f:
        reader = csv.DictReader(f)
        if reader.fieldnames != ['epoch_ms', 'bid', 'ask', 'bid_volume', 'ask_volume']:
            raise ValueError('unexpected JForex CSV header')
        previous = -1
        for row in reader:
            t = integer(row['epoch_ms'])
            b, a = price(row['bid']), price(row['ask'])
            if not start <= t < end or t < previous or a < b:
                raise ValueError('invalid JForex quote or ordering')
            for k in ('bid_volume', 'ask_volume'):
                v = Decimal(row[k])
                if not v.is_finite() or v < 0:
                    raise ValueError('invalid JForex quote volume')
            bid.append((t, b)); ask.append((t, a)); previous = t
    return bid, ask


class AsOf:
    def __init__(self, sides):
        self.sides = tuple(tuple(side) for side in sides)
        if len(self.sides) != 2:
            raise ValueError('two independent quote sides required')
        self.times = tuple(tuple(t for t, _ in side) for side in self.sides)
        if any(any(a > b for a, b in zip(ts, ts[1:])) for ts in self.times):
            raise ValueError('unordered quote side')

    def at(self, t, max_age):
        positions = [bisect.bisect_right(ts, t) - 1 for ts in self.times]
        if min(positions) < 0:
            return None, 'missing'
        (bt, b), (at, a) = (self.sides[i][j] for i, j in enumerate(positions))
        if t - min(bt, at) > max_age:
            return None, 'stale'
        if a < b:
            return None, 'crossed'
        return Quote(b, a, bt, at), 'ok'


def percentile(values, p):
    if not values:
        return None
    values = sorted(values)
    k = (len(values)-1)*p
    lo = int(k)
    return float(values[lo] + (values[min(lo+1, len(values)-1)]-values[lo])*(k-lo))


def compare(reference, broker, start, end, step=1000, max_age=1000):
    window(start, end)
    if type(step) is not int or step <= 0 or type(max_age) is not int or max_age < 0:
        raise ValueError('invalid sampling settings')
    if (end-start+step-1)//step > 2_000_000:
        raise ValueError('split large reports into windows')
    a, b = AsOf(reference), AsOf(broker)
    counts = {name: dict.fromkeys(('ok','missing','stale','crossed'), 0) for name in ('reference','broker')}
    spreads_a, spreads_b, gaps, times = [], [], [], []
    for t in range(start, end, step):
        q1, s1 = a.at(t, max_age); q2, s2 = b.at(t, max_age)
        counts['reference'][s1] += 1; counts['broker'][s2] += 1
        if q1 is None or q2 is None:
            continue
        spreads_a.append(q1.spread_bps); spreads_b.append(q2.spread_bps)
        gaps.append((q2.mid / q1.mid - 1)*10000)
        times.append(t)
    n = (end-start+step-1)//step
    def stats(x):
        return {name:percentile(x,p) for name,p in [('p50',Decimal('.50')),('p95',Decimal('.95')),('p99',Decimal('.99'))]}
    return {'window_ms':[start,end], 'step_ms':step, 'max_side_age_ms':max_age,
            'grid_points':n,'matched_points':len(gaps),'matched_fraction':len(gaps)/n,
            'quality':counts,'raw_side_counts':{'reference':[len(s) for s in reference], 'broker':[len(s) for s in broker]},
            'reference_spread_bps_matched':stats(spreads_a),'broker_spread_bps_matched':stats(spreads_b),
            'signed_mid_deviation_bps':stats(gaps),'absolute_mid_deviation_bps':stats([abs(x) for x in gaps]),
            'first_match_ms':times[0] if times else None,'last_match_ms':times[-1] if times else None,
            'qualified':False,'qualification_note':'Diagnostic only; source completeness, contract equivalence and authenticated provenance unverified.'}


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--dukascopy',type=Path,required=True)
    parser.add_argument('--pepperstone',type=Path,required=True)
    parser.add_argument('--symbol',choices=['XAUUSD','XAGUSD'],required=True)
    parser.add_argument('--start-ms',type=int,required=True)
    parser.add_argument('--end-ms',type=int,required=True,help='Exclusive UTC milliseconds')
    parser.add_argument('--step-ms',type=int,default=1000)
    parser.add_argument('--max-age-ms',type=int,default=1000)
    parser.add_argument('--output',type=Path,required=True)
    args=parser.parse_args()
    start,end=args.start_ms,args.end_ms
    data=compare(load_dukascopy(args.dukascopy,start,end),load_pepperstone(json.loads(args.pepperstone.read_text()),args.symbol,start,end),start,end,args.step_ms,args.max_age_ms)
    data['symbol']=args.symbol
    data['source_sha256']={name:hashlib.sha256(path.read_bytes()).hexdigest() for name,path in [('dukascopy',args.dukascopy),('pepperstone',args.pepperstone)]}
    with args.output.open('x') as out:
        json.dump(data,out,indent=2,allow_nan=False);out.write('\n')
    print('MATCHED',data['matched_points'],'OF',data['grid_points'],'DIAGNOSTIC_ONLY')


if __name__ == '__main__':
    main()
