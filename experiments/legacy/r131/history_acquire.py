"""Resume bounded history pages through the private read-only gateway and R94 binary storage."""
import argparse
from pathlib import Path
import sys
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'r94'))
from dukascopy_import import ingest, MAX_BYTES
from client import Client

SYMBOLS={'EURUSD':'EUR/USD','XAUUSD':'XAU/USD','XAGUSD':'XAG/USD'}

def acquire(state,store,symbol,dataset,start,end,span):
    if symbol not in SYMBOLS or not 1<=span<=3600000 or start<0 or end<=start:
        raise ValueError('invalid acquisition window')
    import re
    if not re.fullmatch('[A-Za-z0-9_-]{1,80}',dataset):raise ValueError('dataset')
    gateway=Client(state/'gateway.sock')
    stats={'pages':0,'empty':0,'paired_ticks':0,'already_exported':0}
    for a in range(start,end,span):
        b=min(a+span,end)
        raw=state/'history'/symbol/dataset/f'{a}-{b}.csv'
        if raw.exists():stats['already_exported']+=1
        else:
            result=gateway.history(SYMBOLS[symbol],a,b,dataset)
            if not result.startswith('OK\t'):raise RuntimeError('history request held')
        with raw.open('rb') as f: content=f.read(MAX_BYTES+1)
        receipt,_=ingest(store,content,symbol,dataset,a,b)
        if receipt['market_coverage_verified'] is not False:raise ValueError('unexpected coverage flag')
        stats['pages']+=1
        stats['paired_ticks']+=receipt['paired_ticks']
        stats['empty']+=int(receipt['paired_ticks']==0)
    return stats

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--state',type=Path,required=True);p.add_argument('--store',type=Path,required=True)
    p.add_argument('--symbol',choices=SYMBOLS,required=True);p.add_argument('--dataset',required=True)
    p.add_argument('--start-ms',type=int,required=True);p.add_argument('--end-ms',type=int,required=True)
    p.add_argument('--span-ms',type=int,default=3600000)
    a=p.parse_args()
    print(acquire(a.state,a.store,a.symbol,a.dataset,a.start_ms,a.end_ms,a.span_ms))
