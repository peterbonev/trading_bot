"""R62 research replay; requires R57, R58 and R61 Python modules alongside.
Usage: python r62_fibonacci_confluence.py H1.csv M15.csv M1.csv
Outputs r62_report.json in the current directory. No broker execution.
"""
import bisect, collections, contextlib, datetime as dt, io, json, statistics as st, sys
from pathlib import Path
from r58_bollinger_exit_benchmark import bars
from r61_fibonacci_bb_exit_benchmark import replay, stat
R=(0,.236,.382,.5,.618,.786,1)
ARMS=('BASE','H4_DIR','M15_DIR','BOTH_DIR','H4_NEAR','M15_NEAR','EITHER_NEAR','BOTH_NEAR','H4_DIR_NEAR','M15_DIR_NEAR','TRIPLE_STRICT')

def aggregate_h4(h):
    groups=collections.defaultdict(list)
    for r in h: groups[r[0].replace(hour=r[0].hour//4*4,minute=0,second=0,microsecond=0)].append(r)
    return [(t,b[0][1],max(x[2] for x in b),min(x[3] for x in b),b[-1][4]) for t,b in groups.items() if len(b)==4 and all(x[0]==t+dt.timedelta(hours=j) for j,x in enumerate(b))]

def states(a,minutes):
    p=[]; out=[]; atr=None; tr=[]
    for i,(t,o,hi,lo,c) in enumerate(a):
        if i:
            pc=a[i-1][4]; v=max(hi-lo,abs(hi-pc),abs(lo-pc))
            if i<=14:
                tr.append(v)
                if i==14: atr=st.mean(tr)
            else: atr=(13*atr+v)/14
        if i>=4:
            j=i-2; ns=(a[j-2],a[j-1],a[j+1],a[j+2]); H=all(a[j][2]>x[2] for x in ns); L=all(a[j][3]<x[3] for x in ns)
            if H!=L:
                d=1 if H else -1; price=a[j][2] if H else a[j][3]
                if not p or p[-1][1]!=d: p.append((j,d,price))
                elif d*(price-p[-1][2])>0: p[-1]=(j,d,price)
        state=None
        if atr and len(p)>=2:
            j,_,origin=p[-2]; k,d,ext=p[-1]; span=d*(ext-origin)
            if span>=2*atr and not any(d*(z[3 if d==1 else 2]-origin)<=0 for z in a[k+1:i+1]):
                state=dict(d=d,atr=atr,levels=[(r,ext-d*r*span) for r in R],origin=origin,ext=ext,k=k,span=span)
        out.append((t+dt.timedelta(minutes=minutes),state))
    return out

def snapshot(a,times,n,t):
    i=bisect.bisect_right(times,t)-1
    if i<0:return None
    ts,s=a[i]
    return s if t-ts<dt.timedelta(minutes=n) else None

def classify(h4,m15,d,q,atr):
    if atr<=0:raise ValueError('ATR must be positive')
    def match(s):
        if not s:return False,False
        return s['d']==d,min(abs(v-q) for r,v in s['levels'][1:-1])/atr<=.25
    hd,hn=match(h4);md,mn=match(m15)
    return dict(zip(ARMS,(True,hd,md,hd and md,hn,mn,hn or mn,hn and mn,hd and hn,md and mn,hd and md and hn and mn)))

def main(h1,m15,m1):
    # Parameterize only the evaluation interval of the frozen R57 entry code.
    # Preserve the original file and all gate thresholds.
    src=Path(__file__).with_name('r57_fibonacci_gate_benchmark.py').read_text()
    old='start=dt.datetime(2026,6,3);end=dt.datetime(2026,10,1)'
    assert src.count(old)==1
    ns={'__name__':'r57_frozen_interval'}
    exec(compile(src.replace(old,'start=dt.datetime(2026,2,3);end=dt.datetime(2026,10,1)'), 'r57_frozen_interval','exec'),ns)
    with contextlib.redirect_stdout(io.StringIO()): report=ns['run'](h1)
    candidates=[r for r in json.loads(Path('r57_rows.json').read_text()) if r['flags'][ns['ARMS'].index('TURN_ALL')]]
    h=list(bars(h1));m=list(bars(m15));idx={b[0]:i for i,b in enumerate(h)}
    S={n:states(a,n) for n,a in ((240,aggregate_h4(h)),(60,h),(15,m))};T={n:[x[0] for x in a] for n,a in S.items()}
    groups={dt.datetime.fromisoformat(r['t']):[] for r in candidates}
    for b in bars(m1):
        t=b[0].replace(minute=0,second=0,microsecond=0)
        if t in groups:groups[t].append(b)
    out=[];excluded=[]
    for r in candidates:
        t=dt.datetime.fromisoformat(r['t']);i=idx[t];b=h[i];a=groups[t];d=r['d'];ep=b[1]
        if len(a)!=60 or any(x[0]!=t+dt.timedelta(minutes=k) for k,x in enumerate(a)):
            excluded.append([r['t'],'M1_COVERAGE']);continue
        agg=(a[0][1],max(x[2] for x in a),min(x[3] for x in a),a[-1][4])
        if any(abs(x-y)>1e-6 for x,y in zip(agg,b[1:])):excluded.append([r['t'],'OHLC_MISMATCH']);continue
        s=snapshot(S[60],T[60],60,t);assert s and s['d']==d
        q=r['price'];atr=r['atr'];assert abs(dict(s['levels'])[r['level']]-q)<1e-8
        stop=next(v for z,v in s['levels'] if z>r['level'])-d*.15*atr
        c=[x[4] for x in h[i-20:i]];mid=st.mean(c);sd=st.pstdev(c);bl=mid-2*sd;bh=mid+2*sd
        target=any(z<r['level'] and d*(v-ep)>0 for z,v in s['levels'])
        if not(bl<ep<bh and d*(ep-(q-d*.15*atr))>0 and d*(ep-stop)>0 and target):
            excluded.append([r['t'],'INVALID_GEOMETRY']);continue
        flags=classify(snapshot(S[240],T[240],240,t),snapshot(S[15],T[15],15,t),d,q,atr)
        gross,reason,k=replay(a,d,ep,bl,bh,stop)
        out.append(dict(t=r['t'],period=int(t>=dt.datetime(2026,6,3)),d=d,correct=d==r['y'],gross=gross,reason=reason,minute=k,flags=flags))
    def score(a):
        return dict(**stat(a,'gross',1),correct=sum(x['correct'] for x in a),long=sum(x['d']==1 for x in a),long_correct=sum(x['d']==1 and x['correct'] for x in a),short=sum(x['d']==-1 for x in a),short_correct=sum(x['d']==-1 and x['correct'] for x in a),net5=stat(a,'gross',5)['mean'])
    result=dict(research_only=True,eligible=report['eligible'],candidates=len(candidates),excluded=excluded,arms={str(p):{k:score([r for r in out if (p==2 or r['period']==p) and r['flags'][k]]) for k in ARMS} for p in (0,1,2)},rows=out)
    Path('r62_report.json').write_text(json.dumps(result,indent=2)); print(json.dumps({k:v for k,v in result.items() if k!='rows'}));return result

def selftest():
    t=dt.datetime(2026,1,1,8);a=[(t,{'d':1})];times=[t]
    assert snapshot(a,times,15,t-dt.timedelta(seconds=1)) is None
    assert snapshot(a,times,15,t)=={'d':1}
    assert snapshot(a,times,15,t+dt.timedelta(minutes=15)) is None
    s=lambda d,p:dict(d=d,levels=[(r,p) for r in R])
    assert classify(s(1,100),s(1,100),1,100,4)['TRIPLE_STRICT']
    assert not classify(s(-1,100),s(1,100),1,100,4)['TRIPLE_STRICT']
    assert classify(s(1,101),None,1,100,4)['H4_DIR_NEAR']
    assert not classify(s(1,101.01),None,1,100,4)['H4_DIR_NEAR']
    assert not classify(None,None,1,100,4)['EITHER_NEAR']
    h=[(t+dt.timedelta(hours=i),100,101,99,100) for i in range(4)]
    assert len(aggregate_h4(h))==1 and not aggregate_h4(h[:-1])
    print('9 synthetic causal/confluence checks PASS')
if __name__=='__main__':
    if sys.argv[1:]==['--selftest']:selftest()
    else:main(*sys.argv[1:])
