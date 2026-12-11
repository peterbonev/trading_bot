"""Java-free BI5 importer. Preserve bytes, pair provenance and unknown coverage."""
import argparse
import datetime as dt
import json
import lzma
import math
import struct
import sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'r93'))
from tick_store import Stream,Store,Page,immutable,canonical,digest,MAX_RECORDS,identifier
HOUR=3600000
DAY=24*HOUR
SCALE=100000000
MAX_COMPRESSED=32*1024*1024
MAX_RAW=20*MAX_RECORDS
RECORD=struct.Struct('>IIIff')
# Explicit FX-only scale allowlist. Metals require independently confirmed scales.
POINTS={'EURUSD':100000,'GBPUSD':100000,'USDJPY':1000}
VENUE='dukascopy_public_bi5'
def contract(symbol,start,span):
    if symbol not in POINTS or type(start) is not int or type(span) is not int or span not in (HOUR,DAY) or start<0 or start%span or start+span>2**63-1:raise ValueError('unsupported symbol or window')
    return POINTS[symbol]
def hourly_url(symbol,start):
    contract(symbol,start,HOUR)
    t=dt.datetime(1970,1,1,tzinfo=dt.timezone.utc)+dt.timedelta(milliseconds=start)
    return f'https://datafeed.dukascopy.com/datafeed/{symbol}/{t.year:04d}/{t.month-1:02d}/{t.day:02d}/{t.hour:02d}h_ticks.bi5'
def decode(raw,symbol,start,span):
    point=contract(symbol,start,span)
    if not isinstance(raw,bytes) or not 0<len(raw)<=MAX_COMPRESSED:raise ValueError('missing or oversized compressed file')
    dec=lzma.LZMADecompressor(format=lzma.FORMAT_ALONE,memlimit=128*1024*1024)
    data=dec.decompress(raw,max_length=MAX_RAW+1)
    if not dec.eof or dec.unused_data or len(data)>MAX_RAW or len(data)%RECORD.size:raise ValueError('truncated, trailing or oversized BI5')
    bid=[];ask=[];prev=0
    for ms,a,b,av,bv in RECORD.iter_unpack(data):
        if not prev<=ms<span or not 0<b<=a or not all(math.isfinite(v) and v>=0 for v in (av,bv)):raise ValueError('invalid BI5 record')
        # Preserve provider float bytes in raw file; no inferred trade volume.
        bid.append((start+ms,b*(SCALE//point),-1))
        ask.append((start+ms,a*(SCALE//point),-1))
        prev=ms
    return tuple(bid),tuple(ask)
def basepath(root,symbol,dataset):
    if symbol not in POINTS:raise ValueError('unsupported symbol')
    identifier(dataset)
    return Path(root)/VENUE/symbol/dataset
def receipt_for(raw,symbol,dataset,start,span,sides):
    return dict(kind='R144_BI5_PAIR1',venue=VENUE,symbol=symbol,dataset=dataset,start=start,end=start+span,source_sha256=digest(raw),point_divisor=POINTS[symbol],paired_ticks=len(sides[0]),source_format='LZMA_ALONE_BE_IIIff',file_decoded=True,market_coverage_verified=False,volume_policy='RAW_FLOAT_PRESERVED_R93_UNKNOWN',source_authentication='UNVERIFIED_LOCAL_INPUT')
def ingest(root,raw,symbol,dataset,start,span):
    sides=decode(raw,symbol,start,span);base=basepath(root,symbol,dataset)
    end=start+span;stem=f'{start}-{end}';r=receipt_for(raw,symbol,dataset,start,span,sides)
    immutable(base/'raw'/f'{stem}.bi5',raw)
    for side,rows in zip(('bid','ask'),sides):
        store=Store(root,Stream(VENUE,symbol,side,dataset,SCALE,1))
        page=Page(rows,False,r['source_sha256'])
        immutable(store.path(start,end),store.encode(start,end,page))
        if store.read(start,end)!=page:raise ValueError('page mismatch')
    immutable(base/'receipts'/f'{stem}.json',canonical(r))
    return r
def verified_pair(root,symbol,dataset,start,span):
    contract(symbol,start,span);base=basepath(root,symbol,dataset);end=start+span;stem=f'{start}-{end}'
    with (base/'raw'/f'{stem}.bi5').open('rb') as f:raw=f.read(MAX_COMPRESSED+1)
    sides=decode(raw,symbol,start,span)
    r=receipt_for(raw,symbol,dataset,start,span,sides)
    if json.loads((base/'receipts'/f'{stem}.json').read_bytes())!=r:raise ValueError('receipt mismatch')
    for side,rows in zip(('bid','ask'),sides):
        stream=Stream(VENUE,symbol,side,dataset,SCALE,1)
        if json.loads((base/side/'stream.json').read_bytes())!=stream.identity():raise ValueError('stream identity mismatch')
        if Store(root,stream).read(start,end)!=Page(rows,False,r['source_sha256']):raise ValueError('raw-to-binary mismatch')
    return sides,r
def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--root',required=True,type=Path);p.add_argument('--source',required=True,type=Path)
    p.add_argument('--symbol',required=True);p.add_argument('--dataset',required=True)
    p.add_argument('--start-ms',required=True,type=int);p.add_argument('--span-ms',required=True,type=int,choices=(HOUR,DAY))
    a=p.parse_args()
    with a.source.open('rb') as f:raw=f.read(MAX_COMPRESSED+1)
    print(json.dumps(ingest(a.root,raw,a.symbol,a.dataset,a.start_ms,a.span_ms),sort_keys=True))
if __name__=='__main__':main()
