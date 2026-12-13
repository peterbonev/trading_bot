"""Offline audit of separate H1 side exports; never execution authorization."""
import argparse
import csv
import datetime as dt
import hashlib
import io
import json
import math
from pathlib import Path

MIN_H1 = 101
LIMIT = 32 * 1024 * 1024
SYMBOLS = ('EURUSD', 'GBPUSD', 'XAUUSD', 'XAGUSD')


def need(ok, msg):
    if not ok:
        raise ValueError(msg)


def pin(raw):
    return hashlib.sha256(raw).hexdigest()


def read_side(raw, fmt):
    need(0 < len(raw) <= LIMIT, 'side size')
    reader = csv.reader(io.StringIO(raw.decode('utf-8-sig')))
    header = next(reader, [])
    need(header in (['Etc/UTC','Open','High','Low','Close','Volume'],
                    ['Gmt time','Open','High','Low','Close','Volume']), 'explicit UTC OHLCV schema')
    rows = {}
    last = -1
    for r in reader:
        need(len(r) == 6, 'row width')
        t = dt.datetime.strptime(r[0], fmt)
        need(t.tzinfo is None and t.minute == t.second == t.microsecond == 0, 'UTC H1 alignment')
        minute = int(t.replace(tzinfo=dt.timezone.utc).timestamp()) // 60
        need(minute > last and minute > 0, 'duplicate/reversed timestamp')
        last = minute
        o,h,l,c,v = map(float,r[1:])
        need(all(math.isfinite(x) for x in (o,h,l,c,v)) and
             0 < l <= min(o,c) <= max(o,c) <= h and v >= 0, 'invalid OHLCV')
        if v > 0:
            rows[minute] = (o,h,l,c)
    return rows


def audit(bid, ask, cal, start, end, symbol, fmt):
    need(symbol in SYMBOLS and type(start) is int and type(end) is int and
         0 < start < end <= int(dt.datetime.now(dt.timezone.utc).timestamp())//60 and
         start % 60 == end % 60 == 0 and end-start <= 366*1440, 'window')
    need(type(cal) is dict and set(cal) == {'identity','start','end','sessions'} and
         type(cal['identity']) is int and cal['identity'] > 0 and
         type(cal['start']) is int and type(cal['end']) is int and
         cal['start'] <= start < end <= cal['end'] and
         type(cal['sessions']) is list and cal['sessions'], 'reviewed calendar schema')
    last = cal['start']
    for interval in cal['sessions']:
        need(type(interval) is list and len(interval)==2 and all(type(x) is int for x in interval), 'session schema')
        a,b = interval
        need(last <= a < b <= cal['end'], 'session order')
        last = b
    expected = set()
    partial = set()
    for t in range(start,end,60):
        n = sum(max(0,min(b,t+60)-max(a,t)) for a,b in cal['sessions'])
        if n == 60: expected.add(t)
        elif n: partial.add(t)
    bs, az = read_side(bid,fmt), read_side(ask,fmt)
    need(set(bs) <= expected|partial and set(az) <= expected|partial, 'out of window or closed hour')
    common = set(bs)&set(az)&expected
    crossed = [t for t in sorted(common) if any(b>a for b,a in zip(bs[t],az[t]))]
    valid = common-set(crossed)
    blockers = []
    if len(valid) < MIN_H1: blockers.append('H1_COUNT_HOLD')
    if valid != expected: blockers.append('H1_COVERAGE_HOLD')
    if set(bs) != set(az): blockers.append('UNMATCHED_SIDE_HOLD')
    if crossed: blockers.append('CROSSED_SIDE_HOLD')
    if pin(bid) == pin(ask): blockers.append('IDENTICAL_FILE_HOLD')
    return dict(schema='TBH1SIDEIMPORT01',provider='dukascopy',symbol=symbol,
                start=start,end=end,calendar_sha256=pin(json.dumps(cal,sort_keys=True,separators=(',',':')).encode()),
                bid_sha256=pin(bid),ask_sha256=pin(ask),minimum=MIN_H1,
                expected_h1=len(expected),bid_h1=len(set(bs)&expected),ask_h1=len(set(az)&expected),
                paired_h1=len(valid),missing_bid=sorted(expected-set(bs)),missing_ask=sorted(expected-set(az)),
                crossed=crossed,blockers=blockers,structural_pass=not blockers,
                status='IMPORT_STRUCTURAL_PASS_PROVENANCE_HOLD' if not blockers else 'HOLD',
                source_authenticated=False,execution_qualified=False,training_qualified=False,economic_qualified=False,
                rows=[dict(start=t,bid=bs[t],ask=az[t]) for t in sorted(valid)])


def main():
    p=argparse.ArgumentParser(description=__doc__)
    for k in ('bid','ask','calendar','report'): p.add_argument('--'+k,type=Path,required=True)
    for k in ('start','end'): p.add_argument('--'+k,type=int,required=True)
    p.add_argument('--symbol',required=True,choices=SYMBOLS)
    p.add_argument('--format',required=True,help='reviewed UTC timestamp strptime format')
    p.add_argument('--terms-reviewed',action='store_true')
    a=p.parse_args()
    need(a.terms_reviewed and not a.report.exists() and a.bid.stat().st_size<=LIMIT and a.ask.stat().st_size<=LIMIT,'review terms and file bounds')
    report=audit(a.bid.read_bytes(),a.ask.read_bytes(),json.loads(a.calendar.read_text()),a.start,a.end,a.symbol,a.format)
    with a.report.open('x') as f: json.dump(report,f,indent=2)
    print(json.dumps({k:v for k,v in report.items() if k!='rows'},indent=2))
    return 0 if report['structural_pass'] else 2


if __name__=='__main__': raise SystemExit(main())
