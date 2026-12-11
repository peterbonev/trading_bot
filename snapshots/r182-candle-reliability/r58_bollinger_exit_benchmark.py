"""R58: R57 entries unchanged; strict two-sided H1 Bollinger exit, M1 replay.
Usage: python r58_bollinger_exit_benchmark.py H1.csv M1.csv
Requires r57_fibonacci_gate_benchmark.py beside this script. Research only.
"""
import csv,datetime as dt,json,statistics as st,sys,contextlib,io,hashlib
from pathlib import Path
from r57_fibonacci_gate_benchmark import run,ARMS

def bars(path):
    with open(path,newline='') as f:
        for r in csv.DictReader(f):
            yield (dt.datetime.fromisoformat(r['time']),*[float(r[k]) for k in ('open','high','low','close')])

def exit_trade(entry,d,lo,hi,minutes):
    for t,o,h,l,c in minutes:
        if o<=lo or o>=hi:return o,'OPEN_OUTSIDE',t
        low=l<=lo;high=h>=hi
        if low and high:return (lo if d==1 else hi),'DUAL_TOUCH_ADVERSE',t
        if low:return lo,'LOWER_BAND',t
        if high:return hi,'UPPER_BAND',t
    return minutes[-1][4],'TIME',minutes[-1][0]

def main(h1,m1):
    with contextlib.redirect_stdout(io.StringIO()):report=run(h1)
    selected=[r for r in json.loads(Path('r57_rows.json').read_text()) if r['flags'][ARMS.index('TURN_ALL')]]
    h=list(bars(h1));index={x[0]:i for i,x in enumerate(h)};times={dt.datetime.fromisoformat(r['t']) for r in selected}; groups={t:[] for t in times}
    for b in bars(m1):
        t=b[0].replace(minute=0,second=0,microsecond=0)
        if t in groups:groups[t].append(b)
    records=[];excluded=[]
    for r in selected:
        t=dt.datetime.fromisoformat(r['t']);i=index[t];a=h[i];m=groups[t];d=r['d']
        # Full minute coverage and independently matching H1 OHLC required.
        if len(m)!=60 or any(x[0]!=t+dt.timedelta(minutes=j) for j,x in enumerate(m)):
            excluded.append([r['t'],'M1_COVERAGE',len(m)]);continue
        agg=(m[0][1],max(x[2] for x in m),min(x[3] for x in m),m[-1][4])
        if any(abs(x-y)>1e-6 for x,y in zip(agg,a[1:])):
            excluded.append([r['t'],'OHLC_MISMATCH',agg,a[1:]]);continue
        c=[x[4] for x in h[i-20:i]];mid=st.mean(c);sd=st.pstdev(c);lo=mid-2*sd;hi=mid+2*sd
        if not lo<a[1]<hi:
            # no entry if already outside; matched baseline excluded from paired stats
            excluded.append([r['t'],'ENTRY_OUTSIDE']);continue
        px,reason,et=exit_trade(a[1],d,lo,hi,m)
        g=d*(px/a[1]-1)*10000
        records.append(dict(t=r['t'],d=d,level=r['level'],correct=d==r['y'],lo=lo,hi=hi,entry=a[1],exit=px,exit_at=str(et),reason=reason,baseline=r['gross'],gated=g))
    def stats(rr,key,cost):
        v=[x[key]-cost for x in rr]; wins=[x for x in v if x>0];loss=[x for x in v if x<0];eq=peak=dd=0
        for x in v:eq+=x;peak=max(peak,eq);dd=max(dd,peak-eq)
        return dict(n=len(v),win=len(wins),mean=st.mean(v) if v else None,total=sum(v),pf=sum(wins)/-sum(loss) if loss else None,dd=dd,worst=min(v) if v else None)
    report=dict(schema='R58_BB_STRICT_EXIT',research_only=True,signals=len(selected),matched=len(records),excluded=excluded,reasons={k:sum(r['reason']==k for r in records) for k in ('TIME','LOWER_BAND','UPPER_BAND','OPEN_OUTSIDE','DUAL_TOUCH_ADVERSE')},metrics={str(c):{k:stats(records,k,c) for k in ('baseline','gated')} for c in (1,3,5,10)},sides={str(d):{k:stats([r for r in records if r['d']==d],k,1) for k in ('baseline','gated')} for d in (1,-1)},direction_accuracy=dict(correct=sum(r['correct'] for r in records),n=len(records)),rows=records)
    Path('r58_results.json').write_text(json.dumps(report,indent=2));print(json.dumps(report))
    return report

if __name__=='__main__':main(*sys.argv[1:])
