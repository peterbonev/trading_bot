"""Bind monthly paired archives to a bounded UTC evaluation interval; no data admission."""
import argparse
import datetime as dt
import hashlib
import json
from pathlib import Path
from r166.histdata import EST,EPOCH,SYMBOLS,HOUR,audit,paired,require

START=1785456000000
END=1795824000000
DAY=24*HOUR


def months(start=START,end=END):
    require(type(start) is int and type(end) is int and 0<=start<end<=start+120*DAY and start%HOUR==end%HOUR==0,'WINDOW')
    first=(EPOCH+dt.timedelta(milliseconds=start)).astimezone(EST)
    last=(EPOCH+dt.timedelta(milliseconds=end-1)).astimezone(EST)
    out=[];y,m=first.year,first.month
    while (y,m)<=(last.year,last.month):
        out.append(f'{y:04d}{m:02d}');m+=1
        if m==13:y+=1;m=1
    return tuple(out)


def inventory(directory,symbol,start=START,end=END):
    require(symbol in SYMBOLS,'SYMBOL')
    directory=Path(directory);expected=months(start,end)
    # Host operator may rename official downloads to these canonical local names.
    files={m:directory/f'DAT_ASCII_{symbol}_T_{m}.zip' for m in expected}
    return dict(symbol=symbol,start_ms=start,end_ms=end,expected_months=list(expected),present=[m for m,p in files.items() if p.is_file()],missing=[m for m,p in files.items() if not p.is_file()],coverage_verified=False,execution_enabled=False,admission='HOLD')


def verify(directory,symbol,pins,start=START,end=END):
    """Pins supplied independently by operator; no inferred source authenticity.
    All archives validated before reporting window stats. No empty-month substitution.
    """
    expected=months(start,end);require(symbol in SYMBOLS and type(pins) is dict and set(pins)==set(expected),'MONTH_SET')
    directory=Path(directory);receipts=[];counts={};ticks=0;duplicates=0;last=None
    for m in expected:
        path=directory/f'DAT_ASCII_{symbol}_T_{m}.zip';r=audit(path,symbol,m,pins[m]);receipts.append(r)
        for t,b,a in paired(path,r):
            if not start<=t<end:continue
            require(last is None or t>=last,'CROSS_MONTH_ORDER');duplicates+=t==last;last=t;ticks+=1
            minute=t//60000*60000;counts[minute]=counts.get(minute,0)+1
    return dict(kind='R166_WINDOW_INVENTORY1',venue='histdata_generic_ascii_ticks',symbol=symbol,start_ms=start,end_ms=end,
                months=list(expected),archive_sha256s=[r['archive_sha256'] for r in receipts],receipts_sha256=hashlib.sha256(json.dumps(receipts,sort_keys=True,separators=(',',':')).encode()).hexdigest(),
                ticks=ticks,duplicate_timestamps=duplicates,observed_minutes=len(counts),unobserved_minutes=(end-start)//60000-len(counts),calendar_reviewed=False,coverage_verified=False,source_authenticated=False,execution_enabled=False,admission='HOLD')

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--directory',required=True);p.add_argument('--symbol',required=True,choices=sorted(SYMBOLS));p.add_argument('--pins');a=p.parse_args()
    r=verify(a.directory,a.symbol,json.loads(Path(a.pins).read_text())) if a.pins else inventory(a.directory,a.symbol)
    print(json.dumps(r,sort_keys=True,indent=2))
