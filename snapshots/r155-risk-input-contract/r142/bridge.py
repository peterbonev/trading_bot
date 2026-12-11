"""Export validated FIX snapshots into causal R95 observation candles.
No R93 provider-complete page is created from a bounded FIX observation.
"""
import datetime as dt
import hashlib
import json
import os
from pathlib import Path
import re
import sqlite3
import stat
import sys
from decimal import Decimal
ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT/'r141'),str(ROOT/'r93'),str(ROOT/'r95')]
from replay import unpack
from tick_store import immutable,canonical
from candles import candles

def exact(s):
    if not re.fullmatch(r'[0-9]+(?:\.[0-9]{1,8})?',s):raise ValueError('decimal syntax')
    n=int(Decimal(s)*100000000)
    if not 0<n<=2**63-1:raise ValueError('decimal bounds')
    return n

def timestamp(s):
    if not re.fullmatch(r'\d{8}-\d{2}:\d{2}:\d{2}(?:\.\d{1,3})?',s):raise ValueError('timestamp')
    t=dt.datetime.strptime(s,'%Y%m%d-%H:%M:%S'+('.%f' if '.' in s else '')).replace(tzinfo=dt.timezone.utc)
    return (t-dt.datetime(1970,1,1,tzinfo=dt.timezone.utc))//dt.timedelta(milliseconds=1)

def export(root,out):
    root=Path(root);out=Path(out)
    st=root.lstat();file=root/'events.sqlite';fs=file.lstat()
    if not stat.S_ISDIR(st.st_mode) or st.st_uid!=os.getuid() or st.st_mode&0o077:raise ValueError('private source')
    if not stat.S_ISREG(fs.st_mode) or fs.st_uid!=os.getuid() or fs.st_mode&0o077 or fs.st_nlink!=1:raise ValueError('private db')
    out.mkdir(mode=0o700,parents=False,exist_ok=False)
    db=sqlite3.connect(file.resolve().as_uri()+'?mode=ro',uri=True)
    records=[];series={}
    try:
        db.execute('BEGIN')
        if db.execute('PRAGMA quick_check').fetchall()!=[('ok',)]:raise ValueError('integrity')
        for ep,seq,raw in db.execute("SELECT e.epoch,e.seq,e.payload FROM events e JOIN accepted_books a ON e.epoch=a.epoch AND e.seq=a.seq JOIN epochs g ON g.id=e.epoch WHERE g.channel='F' AND e.kind='W' ORDER BY e.epoch,e.seq"):
            f,groups=unpack(raw);pair=f[55]
            if not re.fullmatch(r'[A-Z]{3}/[A-Z]{3}',pair) or f[35]!='W' or int(f[34])!=seq or int(f[268])!=len(groups):raise ValueError('metadata')
            bids=[(exact(g[270]),exact(g[271])) for g in groups if g[269]=='0']
            asks=[(exact(g[270]),exact(g[271])) for g in groups if g[269]=='1']
            if not bids or not asks or len(bids)+len(asks)!=len(groups):raise ValueError('sides')
            bid,bid_size=max(bids);ask,ask_size=min(asks)
            if bid>ask:raise ValueError('crossed')
            t=timestamp(f[52])
            # SendingTime is broker message time, not exchange tick time or local receipt time.
            row=dict(epoch=ep,sequence=seq,symbol=pair,sending_ms=t,bid=bid,ask=ask,bid_size=bid_size,ask_size=ask_size,bid_volume=-1,ask_volume=-1,source_sha256=hashlib.sha256(raw.encode()).hexdigest())
            key=(ep,pair);values=series.setdefault(key,[])
            if values and values[-1]['sending_ms']>t:raise ValueError('regressive time')
            values.append(row);records.append(row)
    finally:db.close()
    if not records:raise ValueError('no accepted observations')
    data=b''.join(canonical(r)+b'\n' for r in records)
    immutable(out/'quotes.jsonl',data)
    frames=0
    for (ep,pair),rows in series.items():
        start=rows[0]['sending_ms']//60000*60000;end=(rows[-1]['sending_ms']//60000+1)*60000
        if end-start>86400000:raise ValueError('bounded epoch export')
        b=[(r['sending_ms'],r['bid'],-1) for r in rows];a=[(r['sending_ms'],r['ask'],-1) for r in rows]
        header=dict(kind='FIX_OBSERVED_CANDLES1',epoch=ep,symbol=pair,time_basis='FIX_SendingTime',market_coverage_verified=False,execution_enabled=False,source_sha256=hashlib.sha256(data).hexdigest())
        # Last minute is not known complete; label every bar as diagnostic only.
        bars=[dict(x,diagnostic_only=True,coverage_claim=False) for x in candles(b,a,start,end,0,100000000,True)]
        frames+=len(bars)
        immutable(out/f'{ep}-{pair.replace("/","")}.jsonl',b''.join(canonical(x)+b'\n' for x in [header,*bars]))
    receipt=dict(observations=len(records),symbols=sorted({x['symbol'] for x in records}),epochs=len({x['epoch'] for x in records}),candles=frames,market_coverage_verified=False,execution_enabled=False,source_sha256=hashlib.sha256(data).hexdigest())
    immutable(out/'receipt.json',canonical(receipt)+b'\n')
    return receipt
if __name__=='__main__':
    if len(sys.argv)!=3:sys.exit(2)
    print(json.dumps(export(*sys.argv[1:]),sort_keys=True))
