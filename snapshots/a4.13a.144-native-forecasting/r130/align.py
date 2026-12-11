"""R130: structural time alignment; unchanged technical admission, risk and R126 gates."""
import os,sys,json,datetime as dt,collections as C
from pathlib import Path
from dataclasses import replace
from types import SimpleNamespace
from itertools import groupby
import numpy as np
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import r115.diagnostic as data
import r122.hybrid as hybrid
from r122.hybrid import (contexts,proposals,Candidate,Quote,planned,settle,select,grid_state,decisions,ohlc,blocks,reference,stage,context,LongTimestral,Indicators,FRAMES,evidence,Event,admit,account_stress)
from fibonacci import Structure,Bar,Pivot,Swing
from r126.recovery import State,Policy,observe,update,flags
from r125.blockers import evidence as blocker_evidence
from r129.audit import geometry_trace
M=60000; FR=(5,15,30,60);COSTS=(0,1,2,5)
OUT=Path(os.environ.get('R130_OUTPUT_DIR','/tmp/timestral-r130'));OUT.mkdir(parents=True,exist_ok=True)
class SwingState:
    """R97 five-bar structure with explicit timeframe; identical causal confirmation."""
    def __init__(self,step):
        self.step=step;self.last=None;self.bars=[];self.pivots=[];self.swing=None;self.lo=self.hi=None
    def push(self,t,o,h,l,c,atr):
        if self.last is not None and t<=self.last:raise ValueError('unordered')
        if self.last is not None and t-self.last!=self.step:
            self.bars=[];self.pivots=[];self.swing=None;self.lo=self.hi=None
        self.last=t;self.bars=(self.bars+[(t,h,l)])[-5:]
        if self.lo is not None:self.lo=min(self.lo,l);self.hi=max(self.hi,h)
        if len(self.bars)==5:
            a,b,x,y,z=self.bars;others=(a,b,y,z)
            hi=all(x[1]>r[1] for r in others);lo=all(x[2]<r[2] for r in others)
            if hi!=lo:
                p=Pivot(x[0],1 if hi else -1,x[1] if hi else x[2]);changed=False
                if not self.pivots or self.pivots[-1].direction!=p.direction:self.pivots=(self.pivots+[p])[-2:];changed=True
                elif p.direction*(p.price-self.pivots[-1].price)>0:self.pivots[-1]=p;changed=True
                if changed:
                    self.lo=min(y[2],z[2]);self.hi=max(y[1],z[1]);self.swing=None
                    if len(self.pivots)==2:
                        s=Swing(*self.pivots)
                        if s.span>=atr:self.swing=s
        s=self.swing
        if s and (self.lo<=s.origin.price if s.direction==1 else self.hi>=s.origin.price):self.swing=None
        return self.swing
def short_features(b,n):
    step=n*M;ind=Indicators('H1');ind.step=step;s=SwingState(step);out={}
    for t,v in ohlc(b,n).items():
        at=t+step;v=tuple(round(x*1e6)/1e6 for x in v);f=ind.push(at,*v)
        sw=s.push(at,*v,f.atr) if f.atr and f.atr>0 else None
        out[at]=(f,sw)
    return out
def candidate_sets(b,rows,start,end):
    cx={x.at:x for x in contexts(rows)};fs={f:{} for f in FRAMES};ind={f:Indicators(f) for f in FRAMES}
    for r in rows:
        at=r['available_at_ms'];f=r['frame'];fs[f][at]=ind[f].push(at,*(p/r['mid2_scale'] for p in r['mid2']))
    sf={n:short_features(b,n) for n in FR}
    # Independent equivalence check against the original H1 structure and indicator arithmetic.
    st=Structure()
    for r in rows:
        if r['frame']!='H1':continue
        t=r['available_at_ms'];f=fs['H1'][t];v=tuple(p/r['mid2_scale'] for p in r['mid2'])
        sw=st.update(Bar(t,*v),f.atr) if f.atr and f.atr>0 else None
        assert sf[60][t]==(f,sw)
    orig=[(Candidate(*x),cx.get(x[0].at),'original') for x in proposals(rows) if start<=x[0].at<end]
    # Every profile retains original H1 candidates. Experimental pivot nominations share
    # identical higher-timeframe evidence and R97 technical rules.
    sets={f'{n}_{mode}':list(orig) for n in FR for mode in ('matched','expanded') if n!=60 or mode=='expanded'}
    counts={k:C.Counter() for k in sets};bars=ohlc(b,5);rr=blocks(bars,5*M,5);prior=last=None
    for t,v in bars.items():
        at=t+5*M;p=v[3];g=reference(rr,t,5*M,5)
        if last is None or t-last!=5*M:prior=None
        last=t
        if start<=at<end and g is not None and prior is not None:
            for d in (-1,1):
                old=stage(prior,g,d);new=stage(p,g,d)
                if new<2 or new<=old:continue
                ht=at//FRAMES['H1']*FRAMES['H1'];mt=at//FRAMES['M15']*FRAMES['M15']
                ev=evidence(ht,fs);f=fs['H1'].get(ht);m=fs['M15'].get(mt);x=cx.get(ht)
                high_ok=ev is not None and f is not None and m is not None and m.momentum is not None and x is not None
                h1=sf[60].get(ht,(None,None))[1]
                for key in sets:
                    n,mode=key.split('_');n=int(n);cnt=counts[key];cnt['nominations']+=1
                    if not high_ok:cnt['missing_higher_evidence']+=1;continue
                    if mode=='matched' and h1 is None:cnt['missing_H1_swing']+=1;continue
                    ft,sw=sf[n].get(at//(n*M)*(n*M),(None,None))
                    if sw is None or ft is None:cnt['missing_local_swing']+=1;continue
                    if not ev.d1 or ev.d1!=ev.h4:cnt['regime_reject']+=1;continue
                    variant='B' if d==ev.d1 else 'A';level=(g[2] if d==1 else g[3])[new-1]
                    e=Event(at,sw,618 if new==2 else 1000,d,variant,level)
                    sleeve=admit(e,replace(ev,at=at,m15_momentum=m.momentum))
                    if not sleeve:cnt['technical_reject']+=1;continue
                    # Geometry uses local ATR/Bollinger and swing, but ADX holding rule stays H1.
                    ff=replace(ft,at=at,adx=f.adx)
                    sets[key].append((Candidate(e,sleeve,ff),replace(x,at=at),'pivot'))
                    cnt['admitted']+=1
        prior=p
    # Identical candidate membership control; local swing only vs local swing + local geometry.
    identity=lambda r:(r[0].event.at,r[0].event.direction,r[0].event.ratio,r[0].strategy,r[0].event.level,r[2])
    h1={identity(r):r for r in sets['60_expanded']}
    assert len(h1)==len(sets['60_expanded'])
    for n in (5,15,30):
        k=f'{n}_matched';ctrl=[h1[identity(r)] for r in sets[k]]
        sets[f'{n}_control']=ctrl
        counts[f'{n}_control']=counts[k].copy()
        sets[f'{n}_swing_only']=[(Candidate(r[0].event,r[0].strategy,h[0].feature),r[1],r[2]) for r,h in zip(sets[k],ctrl)]
        counts[f'{n}_swing_only']=counts[k].copy()
    return sets,counts,cx
def inference(b,ts,model):
    states={};models={};raw={};calls=0
    for n in (1,5):
        step=n*M;bars=ohlc(b,n);cl={t:v[3] for t,v in bars.items()}
        state,_=grid_state(bars,step,ts);states[n]=state;orig=sorted({t-step for t in ts});needed=sorted(set(orig)|{t-step for t in orig})
        xx=[];valid=[]
        for t in needed:
            x=context(cl,t,step)
            if x is not None:xx.append(x);valid.append(t)
        pred={}
        for i in range(0,len(xx),16):pred.update(zip(valid[i:i+16],model.predict(np.asarray(xx[i:i+16]),7)))
        calls+=len(valid);models[n]={}
        for t in ts:
            past=[cl.get(t-step*j) for j in range(20,0,-1)]
            if None not in past and t-step in pred and t-2*step in pred:models[n][t]=(past,pred[t-step],pred[t-2*step])
        if n==5:raw=pred
    return states,models,raw,calls
def recovery(b,ts,raw,start,end):
    cl={t:v[3] for t,v in ohlc(b,5).items()};p=Policy(calm_bars=5);s=State();out={}
    for t in range(start-256*5*M,end,5*M):
        x=np.array([cl.get(t-j*5*M,np.nan) for j in range(256,0,-1)])
        s=update(s,t,observe(x,p),p)
        if t in ts:
            q=raw.get(t-5*M);out[t]=(flags(s),x,q[1:6] if q is not None else [])
    return out
def run(symbol,year,model):
    start=int(dt.datetime(year,9,3,tzinfo=dt.timezone.utc).timestamp()*1000);end=int(dt.datetime(year+1,1,1,tzinfo=dt.timezone.utc).timestamp()*1000);split=int(dt.datetime(year,11,1,tzinfo=dt.timezone.utc).timestamp()*1000)
    hybrid.START=start;hybrid.END=end
    b,digest=data.load(symbol);rows,_=data.aggregate(b);sets,counts,cx=candidate_sets(b,rows,start,end)
    ts=sorted({c.event.at for cs in sets.values() for c,x,src in cs});states,models,raw,calls=inference(b,ts,model);rec=recovery(b,set(ts),raw,start,end)
    keys=sorted(b);ki={t:i for i,t in enumerate(keys)};res=dict(symbol=symbol,year=year,archive_sha256=digest,contexts=calls,profiles={})
    for key,cs in sets.items():
        n=int(key.split('_')[0]);pout=dict(nomination=dict(counts[key]),candidates=len(cs),costs={});res['profiles'][key]=pout
        fac={};extra={};aug={}
        for i,(c,x,src) in enumerate(cs):
            t=c.event.at;ss={n:states[n][t] for n in (1,5) if t in states[n]};mm={n:models[n][t] for n in (1,5) if t in models[n]}
            v=decisions(c,ss,mm,5);fac[i]=v['both']
            f,h,q=rec.get(t,(('DATA_RECOVERY',),np.full(256,np.nan),[]))
            ev=blocker_evidence(h,q,h[-1],c.event.direction,c.event.variant)
            extra[i]=0. if f or set(ev['flags'])&{'DATA_INVALID','CHOPPY','UNCONFIRMED_CORRECTION'} else fac[i]
            ls=[]
            for g in ss.values():
                if g['grid']:ls.extend(g['grid'][2]+g['grid'][3])
            aug[i]=replace(x,levels=x.levels+tuple(ls)) if x else None
        for cost in COSTS:
            led=[];why=C.Counter();unresolved=[]
            for i,(c,x,src) in enumerate(cs):
                t=c.event.at;en=t+M;x=aug[i]
                if en not in ki or x is None:why['NO_NEXT_BAR_OR_CONTEXT']+=1;continue
                p=b[en][0];plan=planned(c,Quote(en,(p,),(p,),True,False,p,p),x,cost)
                reason,_=geometry_trace(c,x,p,cost);assert bool(plan)==(reason=='PASS')
                why[reason]+=1
                if not plan:continue
                r=settle(c,i,plan,en,keys,b,cx,ki[en])
                if r is None:unresolved.append(i);continue
                led.append(r)
            parts={'all':led,'development':[r for r in led if r['exit']<data.instant(split).isoformat()],'holdout':[r for r in led if r['t']>=data.instant(split).isoformat()]}
            out={}
            for part,rr in parts.items():
                out[part]={a:select(rr,{r['ci']:f[r['ci']] for r in rr},cost) for a,f in [('unfiltered',{i:1. for i in fac}),('hybrid',fac),('recovery',extra)]}
            # Qualification fail closed for unresolved plans, report them instead of hiding.
            pout['costs'][str(cost)]=dict(geometry=dict(why),unresolved=unresolved,scoreable=not unresolved,parts=out)
        print(year,symbol,key,len(cs),pout['costs']['5']['geometry'],flush=True)
    return res
if __name__=='__main__':
    year=int(os.environ.get('R130_YEAR','2025'));m=LongTimestral(data.P+'timestral-5m.onnx')
    if year!=2025:data.P=os.environ.get('R130_ARCHIVE_DIR',str(OUT/str(year)))+'/'
    result=[]
    for s in ('eurusd','xauusd'):
        result.append(run(s,year,m));(OUT/f'results_{year}.json').write_text(json.dumps(result,indent=2,allow_nan=False))
