"""Import JForex returned tick pages into R93; not a market completeness certificate."""
import argparse
import csv
import io
import sys
from decimal import Decimal, InvalidOperation
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'r93'))
from tick_store import Stream, Store, Page, canonical, digest, immutable, bounds, identifier, MAX_RECORDS

HEADER = 'epoch_ms,bid,ask,bid_volume,ask_volume'
SCALE = 100000000
MAX_BYTES = 256 * 1024 * 1024


def scaled(text, positive):
    try:
        d = Decimal(text)
        n = d * SCALE
        if not n.is_finite() or not (int(positive) <= n <= 2**63-1) or n != n.to_integral_value():
            raise ValueError('invalid fixed-point value')
        return int(n)
    except InvalidOperation as e:
        raise ValueError('invalid decimal') from e


def decode(raw, symbol, dataset, start, end):
    bounds(start, end); identifier(symbol); identifier(dataset)
    if len(raw) > MAX_BYTES: raise ValueError('oversized raw page')
    lines = raw.decode('ascii').splitlines()
    expected = f'R94JFOREX1,dukascopy_demo,{symbol},{dataset},{start},{end},SDK_RETURNED'
    if len(lines) < 3 or lines[0] != expected or lines[1] != HEADER or lines[-1] != f'END,{len(lines)-3}':
        raise ValueError('page identity/header/footer mismatch')
    if len(lines)-3 > MAX_RECORDS: raise ValueError('too many ticks')
    bid, ask = [], []
    prev = start
    for row in csv.reader(lines[2:-1], strict=True):
        if len(row) != 5 or not row[0].isdigit(): raise ValueError('invalid tick row')
        t = int(row[0]); b, a = (scaled(x, True) for x in row[1:3])
        bv, av = (scaled(x, False) for x in row[3:5])
        if not prev <= t < end or a < b: raise ValueError('unordered/out-of-window/crossed quote')
        bid.append((t,b,bv)); ask.append((t,a,av)); prev=t
    return tuple(bid), tuple(ask)


def ingest(root, raw, symbol, dataset, start, end):
    # Validate both sides before any publication. Dataset is operator-selected,
    # not proof of broker contract identity. SDK_RETURNED is not session coverage.
    sides = decode(raw, symbol, dataset, start, end)
    sha = digest(raw)
    base = Path(root) / 'dukascopy_demo' / symbol / dataset
    immutable(base / 'raw' / f'{start}-{end}.csv', raw)
    stats = {}
    for side, rows in zip(('bid','ask'), sides):
        store = Store(root, Stream('dukascopy_demo', symbol, side, dataset, SCALE, SCALE))
        expected = Page(rows, False, sha)
        stats[side] = store.acquire(start, end, lambda *args: expected, end-start)
        if store.read(start,end) != expected: raise ValueError('existing binary page differs from raw source')
    receipt = {'symbol':symbol,'dataset':dataset,'start':start,'end':end,'source_sha256':sha,
               'paired_ticks':len(sides[0]),'sdk_returned':True,'market_coverage_verified':False}
    immutable(base / 'receipts' / f'{start}-{end}.json', canonical(receipt))
    return receipt, stats


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--root',type=Path,required=True); p.add_argument('--source',type=Path,required=True)
    p.add_argument('--symbol',required=True); p.add_argument('--dataset',required=True)
    p.add_argument('--start-ms',type=int,required=True); p.add_argument('--end-ms',type=int,required=True)
    p.add_argument('--span-ms',type=int,default=3600000)
    a=p.parse_args(); bounds(a.start_ms,a.end_ms); identifier(a.symbol); identifier(a.dataset)
    if not 1<=a.span_ms<=86400000: p.error('invalid span')
    for start in range(a.start_ms,a.end_ms,a.span_ms):
        end=min(start+a.span_ms,a.end_ms)
        path=a.source/a.symbol/a.dataset/f'{start}-{end}.csv'
        with path.open('rb') as f: raw=f.read(MAX_BYTES+1)
        receipt, stats=ingest(a.root,raw,a.symbol,a.dataset,start,end)
        print(receipt,stats,flush=True)


if __name__=='__main__': main()
