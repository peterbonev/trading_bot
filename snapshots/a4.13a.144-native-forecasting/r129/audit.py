"""Audit R122/R123 candidate admission and geometry; no policy changes or orders."""
import os,sys,json,bisect,math,collections as C
from pathlib import Path
from dataclasses import replace
from itertools import groupby
import numpy as np
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from r115.diagnostic import load,aggregate,START,END,M,instant
from r117.follow import SPLIT
from r122.hybrid import (new_candidates,contexts,proposals,Candidate,Quote,planned,ohlc,blocks,reference,stage,grid_state,select)
from technical import Indicators,FRAMES,evidence,geometry
from fibonacci import Structure,Bar,Event,admit
ROOT=Path(__file__).resolve().parents[1]
OUT=Path(os.environ.get('R129_OUTPUT_DIR','/tmp/timestral-r129'));OUT.mkdir(parents=True,exist_ok=True)
def technical_checks(e,d,v):
    """Only on complete, valid inputs; mirror R97B admit predicates."""
    mom=e.h1_momentum+e.m15_momentum
    score=sum(d*x>0 for x in mom)+int(e.di==d)
    return dict(REGIME=bool(e.d1 and e.d1==e.h4),RSI=25<=e.rsi<=75,
        MOMENTUM=score>=5,ADX=v!='B' or e.adx>=20,DI=v!='B' or e.di==d,
        SLEEVE=v==('B' if d==e.d1 else 'A'))
def geometry_trace(c,x,p,cost):
    """Ordered reasons corresponding to unmodified R97C and R97D predicates."""
    e=c.event;f=c.feature;d=e.direction;v=e.variant;s=e.swing;q=e.level
    a,mid,sd,adx=f.atr,f.bb_mean,f.bb_sd,f.adx
    if f.at!=e.at or x.at!=e.at or d not in (-1,1) or v not in ('A','B') or None in (a,mid,sd,adx):
        return 'INPUT',{}
    if not all(math.isfinite(z) for z in (a,mid,sd,adx,p,q,cost,s.span)) or min(a,mid,sd,p,q,s.span)<=0 or cost<0:
        return 'INPUT',{}
    dist=d*(p-q)/a;z=dict(distance_atr=dist)
    if not -.15*a<d*(p-q)<=1.25*a:return 'ENTRY_DISTANCE',z
    low,high=sorted((s.origin.price,s.extreme.price));zone=(p-low)/(high-low) if d==1 else (high-p)/(high-low)
    k=(1.75 if zone<.382 else 2.) if v=='A' else (2.5 if zone>.618 else 2.)
    lo,hi=mid-k*sd,mid+k*sd
    if not lo<p<hi:return 'BOLLINGER_ENTRY',z
    fib=[s.level(r) for r in (0,236,382,500,618,786,1000)]
    valid=[u for u in (*x.levels,*fib) if math.isfinite(u) and u>0 and .25*a<=d*(p-u)<=2.5*a and d*(u-q)<=0]
    if not valid:return 'NO_STOP_ANCHOR',z
    anchor=min(valid,key=lambda u:d*(p-u));buf=(.10 if sd/a<=1 else .20) if v=='A' else (.15 if sd/a<=1 else .25)
    stop=anchor-d*buf*a;stop=max(stop,lo) if d==1 else min(stop,hi)
    if v=='A':
        ahead=[u for u in fib if d*(u-p)>0]
        if not ahead:return 'NO_FORWARD_TARGET',z
        target=min(ahead,key=lambda u:d*(u-p))
    else:target=high+.272*s.span if d==1 else low-.272*s.span
    target=min(target,hi) if d==1 else max(target,lo)
    risk=d*(p-stop);reward=d*(target-p);fee=p*cost/10000
    z.update(stop=stop,target=target,risk_bps=risk/p*10000,reward_bps=reward/p*10000)
    if min(stop,target,risk,reward)<=0:return 'NONPOSITIVE_GEOMETRY',z
    rr=(reward-fee)/(risk+fee);z['net_rr']=rr
    if rr<(1 if v=='B' else .5):return 'NET_REWARD_RISK',z
    if d*(stop-anchor)>-buf*a+1e-10:return 'CLAMPED_STOP_ANCHOR',z
    if not (d*(p-stop)>0 and d*(target-p)>0):return 'QUOTE_OUTSIDE',z
    return 'PASS',z
def excursions(b,t,d,h):
    """Fixed 1-minute delayed bid-open proxy, complete horizon only, no trading."""
    en=t+M;end=en+h*M
    if end>=END or (t<SPLIT<=end):return None
    if en not in b or end not in b:return None
    path=[b.get(k) for k in range(en,end,M)]
    if None in path:return None
    p=b[en][0];exit=b[end][0]
    hi=max(v[1] for v in path);lo=min(v[2] for v in path)
    return dict(terminal=d*(exit/p-1)*10000,mfe=max(0,d*((hi if d==1 else lo)/p-1)*10000),mae=max(0,-d*((lo if d==1 else hi)/p-1)*10000))
def stats(rr):
    a=[r['outcome'] for r in rr if r.get('outcome') is not None]
    if not a:return dict(n=len(rr),scoreable=0)
    y=np.array([r['terminal'] for r in a]);mfe=np.array([r['mfe'] for r in a]);mae=np.array([r['mae'] for r in a])
    return dict(n=len(rr),scoreable=len(a),mean_bps=float(y.mean()),median_bps=float(np.median(y)),positive=float(np.mean(y>0)),above_5bps=float(np.mean(y>5)),median_mfe=float(np.median(mfe)),median_mae=float(np.median(mae)))
def collect(b,rows,cx):
    fs={f:{} for f in FRAMES};ind={f:Indicators(f) for f in FRAMES};sw=Structure();swings={}
    for at,g in groupby(rows,key=lambda r:r['available_at_ms']):
        for r in g:
            f=r['frame'];v=tuple(p/r['mid2_scale'] for p in r['mid2']);x=ind[f].push(at,*v);fs[f][at]=x
            if f=='H1' and x.atr and x.atr>0:swings[at]=sw.update(Bar(at,*v),x.atr)
    bars=ohlc(b,5);step=5*M;refs=blocks(bars,step,5);last=prior=None;out=[];cand=[]
    for t,bar in bars.items():
        at=t+step;g=reference(refs,t,step,5);p=bar[3]
        if last is None or t-last!=step:prior=None
        last=t
        if START<=at<END and g is not None and prior is not None:
            for d in (-1,1):
                old=stage(prior,g,d);new=stage(p,g,d)
                if new<2 or new<=old:continue
                ht=at//FRAMES['H1']*FRAMES['H1'];mt=at//FRAMES['M15']*FRAMES['M15']
                ev=evidence(ht,fs);f=fs['H1'].get(ht);m=fs['M15'].get(mt);s=swings.get(ht);x=cx.get(ht)
                missing=[]
                for name,ft in [('H1',f),('M15_AT_H1',fs['M15'].get(ht)),('M15_CURRENT',m),('H4',fs['H4'].get(ht//FRAMES['H4']*FRAMES['H4'])),('D1',fs['D1'].get(ht//FRAMES['D1']*FRAMES['D1']))]:
                    if ft is None:missing.append(name+'_BAR')
                    elif name.startswith('M15') and ft.momentum is None:missing.append(name+'_MOMENTUM')
                    elif name=='H1' and None in (ft.rsi,ft.adx,ft.momentum):missing.append('H1_INDICATORS')
                if s is None:missing.append('H1_SWING')
                if x is None:missing.append('H1_CONTEXT')
                r=dict(at=at,d=d,tier=new,missing=missing,outcome=excursions(b,at,d,60))
                if ev is None or f is None or m is None or m.momentum is None or s is None or x is None:
                    assert missing
                    r['result']='MISSING_ORIGINAL_EVIDENCE'
                elif not ev.d1 or ev.d1!=ev.h4:r['result']='REGIME_REJECT';r['regimes']=[ev.d1,ev.h4]
                else:
                    v='B' if d==ev.d1 else 'A';event=Event(at,s,618 if new==2 else 1000,d,v,(g[2] if d==1 else g[3])[new-1])
                    e=replace(ev,at=at,m15_momentum=m.momentum);checks=technical_checks(e,d,v);sleeve=admit(event,e)
                    assert bool(sleeve)==all(checks.values())
                    r.update(variant=v,checks=checks,result='DETERMINISTIC_ADMITTED' if sleeve else 'TECHNICAL_ADMISSION_REJECT')
                    if sleeve:cand.append(Candidate(event,sleeve,replace(f,at=at)))
                out.append(r)
        prior=p
    return out,cand
def run(symbol,old):
    b,digest=load(symbol);assert digest==old['archive_sha256']
    rows,_=aggregate(b);cx={x.at:x for x in contexts(rows)}
    nom,extra=collect(b,rows,cx);orig=[Candidate(*x) for x in proposals(rows) if START<=x[0].at<END]
    c2,local,counts=new_candidates(b,rows,cx);assert c2==extra
    assert dict(C.Counter(r['result'] for r in nom))=={k:v for k,v in counts.items() if k!='R2_R3_CROSS'}
    cand=orig+extra;assert len(cand)==len(old['candidates'])
    for c,r in zip(cand,old['candidates']):
        assert c.strategy==r['s'] and instant(c.event.at).isoformat()==r['at'] and c.event.level==r['level']
    res=dict(symbol=symbol,archive_sha256=digest,nomination=counts,missing=dict(C.Counter(k for r in nom for k in r['missing'])),missing_only=dict(C.Counter(r['missing'][0] for r in nom if len(r['missing'])==1)),technical={},geometry={},coverage={})
    for part in ('development','holdout','all'):
        rr=[r for r in nom if part=='all' or (r['at']<SPLIT)==(part=='development')]
        tech=[r for r in rr if 'checks' in r]
        res['technical'][part]=dict(failures=dict(C.Counter(k for r in tech for k,v in r['checks'].items() if not v)),sole_failures=dict(C.Counter(k for r in tech for k,v in r['checks'].items() if not v and sum(not a for a in r['checks'].values())==1)),outcomes={k:stats([r for r in rr if r['result']==k]) for k in counts if k!='R2_R3_CROSS'},single_gate_outcomes={k:stats([r for r in tech if not r['checks'][k] and all(v for j,v in r['checks'].items() if j!=k)]) for k in ('RSI','MOMENTUM','ADX','DI')})
    for cost in (0,1,2,5):
        cr={}
        for kind in ('baseline','augmented'):
            rec=[];passes=[]
            for i,c in enumerate(cand):
                t=c.event.at;x=(cx if i<len(orig) else local).get(t);en=t+M
                if x is None or en not in b:reason='NO_NEXT_BAR_OR_CONTEXT';z={}
                else:
                    p=b[en][0]
                    if kind=='augmented':
                        ls=[]
                        for n in ('1','5'):
                            g=old['candidates'][i]['states'].get(n,{}).get('grid')
                            if g:ls.extend(g[2]+g[3])
                        x=replace(x,levels=x.levels+tuple(ls))
                    reason,z=geometry_trace(c,x,p,cost)
                    plan=planned(c,Quote(en,(p,),(p,),True,False,p,p),x,cost)
                    assert (reason=='PASS')==bool(plan),(symbol,i,cost,kind,reason)
                    if plan:
                        passes.append(i)
                        path=excursions(b,t,c.event.direction,plan.horizon_minutes)
                        if path is not None:
                            z['planned_excursion']=dict(stop_touched=path['mae']>=z['risk_bps'],target_touched=path['mfe']>=z['reward_bps'],**path)
                rec.append(dict(ci=i,at=t,variant=c.event.variant,d=c.event.direction,reason=reason,geometry=z,outcome=excursions(b,t,c.event.direction,60)))
            expected=old['costs'][str(cost)]['ledgers'][kind];assert passes==[r['ci'] for r in expected]
            out={}
            for part in ('all','development','holdout'):
                sub=[r for r in rec if part=='all' or (r['at']<SPLIT)==(part=='development')]
                out[part]={k:stats([r for r in sub if r['reason']==k]) for k in sorted({r['reason'] for r in sub})}
            cr[kind]=out
            eligible=[r['geometry'] for r in rec if 'planned_excursion' in r['geometry']]
            cr[kind]['stop_target_audit']=dict(n=len(eligible),stop_touched=sum(z['planned_excursion']['stop_touched'] for z in eligible),target_touched=sum(z['planned_excursion']['target_touched'] for z in eligible),both_touched=sum(z['planned_excursion']['stop_touched'] and z['planned_excursion']['target_touched'] for z in eligible),median_planned_risk_bps=float(np.median([z['risk_bps'] for z in eligible])) if eligible else None,median_planned_reward_bps=float(np.median([z['reward_bps'] for z in eligible])) if eligible else None)
        # identical augmented plans and candidates, no new model inference
        led=old['costs'][str(cost)]['ledgers']['augmented'];factors={r['ci']:old['candidates'][r['ci']]['decisions']['5'] for r in led}
        cr['matched_ablation']={}
        for part in ('all','development','holdout'):
            rs=[r for r in led if part=='all' or (instant(SPLIT).isoformat()>r['exit'] if part=='development' else r['t']>=instant(SPLIT).isoformat())]
            cr['matched_ablation'][part]={key:select(rs,{r['ci']:1. if key=='deterministic' else factors[r['ci']][key] for r in rs},cost) for key in ('deterministic','fib','model','both')}
        res['geometry'][str(cost)]=cr
    # diagnostic coverage: all observable M5 origins with 60-minute complete future,
    # direction defined from prior 20 closes, not hindsight-selected.
    cl={t:v[3] for t,v in ohlc(b,5).items()};noms={r['at'] for r in nom};ad={c.event.at for c in cand}
    cov=[]
    for t in range(START,END,5*M):
        past=[cl.get(t-j*5*M) for j in range(20,0,-1)]
        if None in past:continue
        d=int(past[-1]>past[0])-int(past[-1]<past[0])
        if not d:continue
        o=excursions(b,t,d,60)
        if o:cov.append(dict(at=t,outcome=o,nominated=t in noms,admitted=t in ad))
    for part in ('all','development','holdout'):
        rr=[r for r in cov if part=='all' or (r['at']<SPLIT)==(part=='development')]
        res['coverage'][part]={k:stats([r for r in rr if test(r)]) for k,test in [('all',lambda r:True),('nominated',lambda r:r['nominated']),('admitted',lambda r:r['admitted']),('not_nominated',lambda r:not r['nominated'])]}
    print(symbol,'parity PASS',counts,flush=True)
    return res
if __name__=='__main__':
    old=json.loads((ROOT/'r123/hybrid_results.json').read_text());out=[]
    for d in old:
        out.append(run(d['symbol'],d));(OUT/'results.json').write_text(json.dumps(out,indent=2,allow_nan=False))
