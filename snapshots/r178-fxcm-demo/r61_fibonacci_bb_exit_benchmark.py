"""R61: causal H1 entry, H1 Bollinger + Fibonacci boundaries, M1 replay.
Usage: python r61_fibonacci_bb_exit_benchmark.py H1.csv M1.csv
Requires r57_fibonacci_gate_benchmark.py in the same folder.
Research only; simulated resting orders; no broker integration.
"""
import contextlib, datetime as dt, hashlib, io, json, statistics as st, sys
from pathlib import Path
from r57_fibonacci_gate_benchmark import run, ARMS
from r58_bollinger_exit_benchmark import bars

RATIOS=(0,.236,.382,.5,.618,.786,1)
POLICIES=('baseline','BB','FIB_STOP','FIB_DEEP_STOP','FIB_TARGET','FIB_BOTH','FIB_DEEP_BOTH','FIB_EXT')

def replay(m,d,entry,bblo,bbhi,stop=None,target=None):
    low=(bblo,'BB_LO'); high=(bbhi,'BB_HI')
    if d==1:
        if stop is not None and stop>low[0]:low=(stop,'FIB_STOP')
        if target is not None and target<high[0]:high=(target,'FIB_TARGET')
    else:
        if stop is not None and stop<high[0]:high=(stop,'FIB_STOP')
        if target is not None and target>low[0]:low=(target,'FIB_TARGET')
    if not low[0]<entry<high[0]:raise ValueError('invalid entry geometry')
    def out(price,reason,k):return d*(price/entry-1)*10000,reason,k
    for k,(_,o,h,l,c) in enumerate(m):
        if o<=low[0]:return out(o,low[1]+'_GAP',k)
        if o>=high[0]:return out(o,high[1]+'_GAP',k)
        L=l<=low[0]; H=h>=high[0]
        if L and H:
            q=low if d==1 else high
            return out(q[0],q[1]+'_DUAL_ADVERSE',k)
        if L:return out(low[0],low[1],k)
        if H:return out(high[0],high[1],k)
    return out(m[-1][4],'TIME',60)

def pivots(h, times):
    p=[]; found={}
    for i in range(4,len(h)-1):
        j=i-2; ns=(h[j-2],h[j-1],h[j+1],h[j+2]); H=all(h[j][2]>x[2] for x in ns); L=all(h[j][3]<x[3] for x in ns)
        if H!=L:
            kind=1 if H else -1; price=h[j][2] if H else h[j][3]
            if not p or p[-1][1]!=kind:p.append((j,kind,price))
            elif kind*(price-p[-1][2])>0:p[-1]=(j,kind,price)
        if h[i+1][0] in times:found[h[i+1][0]]=(p[-2],p[-1])
    return found

def stat(rows,key,cost):
    v=[x[key]-cost for x in rows]; wins=[x for x in v if x>0]; losses=[x for x in v if x<0];eq=peak=dd=0
    for x in v:eq+=x;peak=max(peak,eq);dd=max(dd,peak-eq)
    return dict(n=len(v),win=len(wins),mean=st.mean(v) if v else None,total=sum(v),pf=sum(wins)/-sum(losses) if losses else None,dd=dd,worst=min(v) if v else None)

def main(h1,m1):
    with contextlib.redirect_stdout(io.StringIO()):run(h1)
    selected=[r for r in json.loads(Path('r57_rows.json').read_text()) if r['flags'][ARMS.index('TURN_ALL')]]
    h=list(bars(h1));idx={x[0]:i for i,x in enumerate(h)};groups={dt.datetime.fromisoformat(r['t']):[] for r in selected};piv=pivots(h,groups)
    for b in bars(m1):
        t=b[0].replace(minute=0,second=0,microsecond=0)
        if t in groups:groups[t].append(b)
    rows=[];excluded=[]
    for r in selected:
        t=dt.datetime.fromisoformat(r['t']);i=idx[t];b=h[i];m=groups[t];d=r['d'];entry=b[1]
        if len(m)!=60 or any(x[0]!=t+dt.timedelta(minutes=k) for k,x in enumerate(m)):
            excluded.append([r['t'],'M1_COVERAGE',len(m)]);continue
        agg=(m[0][1],max(x[2] for x in m),min(x[3] for x in m),m[-1][4])
        if any(abs(x-y)>1e-6 for x,y in zip(agg,b[1:])):excluded.append([r['t'],'OHLC_MISMATCH']);continue
        j,_,origin=piv[t][0];k,dd,ext=piv[t][1];atr=r['atr'];span=d*(ext-origin)
        assert dd==d and k<i-1 and span>=2*atr and j<k
        levels=[(z,ext-d*z*span) for z in RATIOS];rr=r['level'];q=r['price'];tol=.15*atr
        assert abs(dict(levels)[rr]-q)<1e-6
        stop=q-d*tol;deepstop=next(v for z,v in levels if z>rr)-d*tol
        targets=[v for z,v in levels if z<rr and d*(v-entry)>0];target=targets[-1] if targets else None;extension=ext+d*.272*span
        c=[x[4] for x in h[i-20:i]];mid=st.mean(c);sd=st.pstdev(c);bl=mid-2*sd;bh=mid+2*sd
        if not(bl<entry<bh and d*(entry-stop)>0 and d*(entry-deepstop)>0 and target is not None and d*(extension-entry)>0):
            excluded.append([r['t'],'INVALID_GEOMETRY']);continue
        modes={'BB':(None,None),'FIB_STOP':(stop,None),'FIB_DEEP_STOP':(deepstop,None),'FIB_TARGET':(None,target),'FIB_BOTH':(stop,target),'FIB_DEEP_BOTH':(deepstop,target),'FIB_EXT':(stop,extension)}
        z=dict(t=r['t'],day=r['day'],d=d,level=rr,entry=entry,stop=stop,deepstop=deepstop,target=target,bblo=bl,bbhi=bh,correct=d==r['y'],baseline=r['gross'])
        for name,(s,v) in modes.items():z[name],z[name+'_why'],z[name+'_minute']=replay(m,d,entry,bl,bh,s,v)
        rows.append(z)
    report=dict(schema='R61_H1_BB_M1_FIB_EXIT',research_only=True,signals=len(selected),n=len(rows),excluded=excluded,accuracy=sum(x['correct'] for x in rows),h1_sha=hashlib.sha256(Path(h1).read_bytes()).hexdigest(),m1_sha=hashlib.sha256(Path(m1).read_bytes()).hexdigest(),metrics={str(c):{k:stat(rows,k,c) for k in POLICIES} for c in (1,3,5,10)},sides={str(d):{k:stat([x for x in rows if x['d']==d],k,1) for k in POLICIES} for d in (1,-1)},periods={k:[stat([x for x in rows if a<=x['day']<b],k,1) for a,b in ((0,30),(30,60),(60,120))] for k in POLICIES},rows=rows)
    Path('r61_results.json').write_text(json.dumps(report,indent=2));print(json.dumps({k:v for k,v in report.items() if k!='rows'}));return report

def selftest():
    t=dt.datetime(2026,1,1);m=lambda o,h,l,c:[(t,o,h,l,c)]
    checks=[(m(100,105,95,101),1,None,None,'TIME'),(m(100,111,99,109),1,None,None,'BB_HI'),(m(100,101,89,90),1,None,None,'BB_LO'),(m(100,104,96,98),1,97,None,'FIB_STOP'),(m(100,104,96,102),-1,103,None,'FIB_STOP'),(m(100,104,96,102),1,None,103,'FIB_TARGET'),(m(100,104,96,102),-1,None,97,'FIB_TARGET'),(m(100,106,94,100),1,95,105,'FIB_STOP_DUAL_ADVERSE'),(m(100,106,94,100),-1,105,95,'FIB_STOP_DUAL_ADVERSE'),(m(94,99,93,98),1,95,None,'FIB_STOP_GAP')]
    for data,d,s,v,reason in checks:assert replay(data,d,100,90,110,s,v)[1]==reason
    print('10/10 synthetic exit cases PASS')
if __name__=='__main__':
    if sys.argv[1:]==['--selftest']:selftest()
    else:main(*sys.argv[1:])
