"""Verify MT5 terminal samples and store paired snapshots in R93 on POSIX."""
import argparse
import json
import os
from decimal import Decimal
from pathlib import Path
from r105.mt5_capture import BROKERS, METALS, START, END, MAX_ROWS, sha, canonical


def fixed(text, scale):
    n = Decimal(text)*scale
    if not n.is_finite() or not 0 < n <= 2**63-1 or n != n.to_integral_value():
        raise ValueError('price not positive exact fixed point')
    return int(n)


def decode(page, manifest, symbol):
    if (page['kind'],page['venue'],page['dataset'],page['symbol'],page['start_ms'],page['end_ms']) != ('R105_MT5_PAGE1',manifest['venue'],manifest['dataset'],symbol,START,END):
        raise ValueError('page identity mismatch')
    spec=page['spec']; digits=spec['digits']
    if type(digits) is not int or not 0<=digits<=8 or spec['currency_base']!=METALS[symbol] or spec['currency_profit']!='USD':
        raise ValueError('metal specification mismatch')
    scale=10**digits; bid=[]; ask=[]; prev=START
    raw=page['rows']
    if not 0<len(raw)<=MAX_ROWS: raise ValueError('invalid tick count')
    for sec,b,a,last,vol,t,flags,real in raw:
        if any(type(x) is not int for x in (sec,vol,t,flags)) or not prev<=t<END+1000 or sec!=t//1000 or min(vol,flags)<0:
            raise ValueError('invalid timestamp or flags')
        prev=t
        if t>=END: continue
        bp,ap=fixed(b,scale),fixed(a,scale)
        if bp>ap: raise ValueError('crossed quote')
        bid.append((t,bp,-1)); ask.append((t,ap,-1))
    if not bid: raise ValueError('empty in-window sample')
    return scale,tuple(bid),tuple(ask)


def ingest(source, root, expected):
    from r93.tick_store import Store, Stream, Page, immutable, identifier
    if os.name!='posix': raise ValueError('R93 requires POSIX')
    raw=(source/'manifest.json').read_bytes()
    if sha(raw)!=expected: raise ValueError('manifest digest mismatch')
    m=json.loads(raw); identifier(m['dataset'])
    if (m['kind']!='R105_MT5_MANIFEST1' or m['venue'] not in BROKERS.values() or set(m['pages'])!=set(METALS)
            or (m['start_ms'],m['end_ms'])!=(START,END) or m['market_coverage_verified'] is not False):
        raise ValueError('manifest mismatch')
    validated={}
    for symbol in METALS:
        data=(source/(symbol+'.json')).read_bytes(); meta=m['pages'][symbol]
        if sha(data)!=meta['sha256']: raise ValueError('source digest mismatch')
        page=json.loads(data); scale,bid,ask=decode(page,m,symbol)
        if len(page['rows'])!=meta['returned'] or len(bid)!=meta['in_window']: raise ValueError('count mismatch')
        validated[symbol]=(data,scale,bid,ask)
    receipts={}
    for symbol,(data,scale,bid,ask) in validated.items():
        base=root/m['venue']/symbol/m['dataset']; stem=f'{START}-{END}'
        immutable(base/'raw'/f'{stem}.json',data); immutable(base/'manifest.json',raw)
        for side,values in (('bid',bid),('ask',ask)):
            store=Store(root,Stream(m['venue'],symbol,side,m['dataset'],scale,1))
            page=Page(values,False,sha(data)); store.acquire(START,END,lambda *args:page,END-START)
            if store.read(START,END)!=page: raise ValueError('binary page conflicts with native source')
        receipt=dict(kind='R105_MT5_PAIR1',venue=m['venue'],symbol=symbol,dataset=m['dataset'],start=START,end=END,
                     source_sha256=sha(data),manifest_sha256=expected,paired_snapshots=len(bid),market_coverage_verified=False)
        immutable(base/'receipts'/f'{stem}.json',canonical(receipt)); receipts[symbol]=receipt
    return receipts


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__); p.add_argument('--source',type=Path,required=True); p.add_argument('--root',type=Path,required=True); p.add_argument('--manifest-sha',required=True)
    a=p.parse_args(); print(json.dumps(ingest(a.source,a.root,a.manifest_sha),indent=2))
