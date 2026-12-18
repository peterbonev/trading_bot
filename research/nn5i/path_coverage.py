"""NN.5I: offline synthetic path replay, not market or HF-X qualification.
Fixed entry delays and separate executable bid/ask paths; no mirrored labels.
Train chooses one candidate per observable cell; calibration independently
qualifies that fixed choice using block means, Bonferroni normal approximation.
"""
import itertools, json, numpy as np
BLOCK=16
# sign, entry delay, stop, target, in units of observed volatility
CAND=list(itertools.product((1,-1),(0,3,6),(.75,1.5),(1.,2.)))
BASE=[CAND.index((d,0,.75,1.)) for d in (1,-1)]
FIXED=len(CAND)
CAND+=list(itertools.product((2,-2),(3,6),(.75,1.5),(1.,2.)))
NC=3*7*2
Z=3.65  # conservative approximate simultaneous lower bounds across 126 cells/policies

def corpus(seed,blocks,neutral_signal=False):
    rng=np.random.default_rng(seed)
    vol=rng.integers(0,3,blocks); trend=rng.integers(-3,4,blocks); phase=rng.integers(0,2,blocks)
    cell=(vol*7+trend+3)*2+phase
    v,t,h=[np.repeat(a,BLOCK) for a in (vol,trend,phase)]
    n=len(v); scale=np.array([.65,1.,1.6])[v]
    # Observable state is generated before future prices. Delayed regime has
    # an initial counter-move; neutral trend has no designed directional edge.
    drift=.21*t[:,None]*np.ones((n,12))
    drift[:,:3]*=np.where(h==1,-1.4,1.)[:,None]
    drift[:,3:6]*=np.where(h==1,.45,1.)[:,None]
    common=np.repeat(rng.normal(0,.12,(blocks,12)),BLOCK,axis=0)
    steps=scale[:,None]*(drift+common+rng.normal(0,.70,(n,12)))
    # Separate positive control: a temporary neutral-regime dislocation reverses.
    # Its sign is not known at origin; only the observed first three steps reveal it.
    if neutral_signal:
        sign=rng.choice((-1,1),n); neutral=t==0
        steps[neutral,:3]+=scale[neutral,None]*sign[neutral,None]*.85
        steps[neutral,3:]+=scale[neutral,None]*sign[neutral,None]*(-.53)
    mid=np.concatenate([np.zeros((n,1)),steps.cumsum(1)],1)
    # Observable wide-spread veto independent of future returns.
    wide=rng.random(n)<.04
    spread=scale[:,None]*(.10+.035*v[:,None]+.025*rng.random((n,13))+.7*wide[:,None])
    bid=mid-spread/2; ask=mid+spread/2
    outcomes=[]; wins=[]
    for side,delay,sl,tp in CAND:
        # Independent directional fills, adverse slippage and costs.
        direction=np.full(n,side) if abs(side)==1 else np.where(mid[:,delay]>=mid[:,0],1,-1)*(side//2)
        long=direction==1
        slip=scale*np.where(long,.025,.045)
        entry=np.where(long,ask[:,delay]+slip,bid[:,delay]-slip)
        executable=np.where(long[:,None],bid[:,delay+1:]-entry[:,None],entry[:,None]-ask[:,delay+1:])
        ret=executable/scale[:,None]
        stop=ret<=-sl; take=ret>=tp; hit=stop|take
        first=np.where(hit.any(1),hit.argmax(1),ret.shape[1]-1)
        # Discrete observed quote exit, including overshoot; never assume barrier fill.
        y=ret[np.arange(n),first]-np.where(long,.045,.065)-.06
        outcomes.append(y); wins.append(y>0)
    return np.repeat(cell,BLOCK),~wide,np.stack(outcomes,1),np.stack(wins,1)

def block_scores(data):
    cell,eligible,y,_=data
    # Each block contributes once, averaging only pretrade eligible origins.
    ids=cell[::BLOCK]; m=eligible.reshape(-1,BLOCK); a=y.reshape(-1,BLOCK,len(CAND)); count=m.sum(1)
    good=count>0
    return ids[good],(a*m[...,None]).sum(1)[good]/count[good,None]

def fit(train,cal,choices):
    ids,a=block_scores(train); ci,b=block_scores(cal)
    selected=np.full(NC,-1); bounds=np.full(NC,-np.inf); means=np.full(NC,np.nan); counts=np.zeros(NC,int)
    for c in range(NC):
        x=a[ids==c][:,choices]; z=b[ci==c]; counts[c]=len(z)
        if len(x)<20 or len(z)<20: continue
        j=choices[int(x.mean(0).argmax())]; selected[c]=j
        v=z[:,j]; means[c]=v.mean(); bounds[c]=v.mean()-Z*v.std(ddof=1)/np.sqrt(len(v))
    return selected,bounds,means,counts

def evaluate(data,policy):
    cell,eligible,y,wins=data; chosen,lb,_,_=policy
    j=chosen[cell]; a=eligible&(j>=0)&(lb[cell]>0); safe=np.maximum(j,0); ix=np.arange(len(j))
    payoff=np.where(a,y[ix,safe],0.); pos=(payoff>0)&a
    assert not (a&~eligible).any()
    return dict(origins=len(a),eligible=int(eligible.sum()),trades=int(a.sum()),coverage=float(a.mean()),eligible_coverage=float(a.sum()/eligible.sum()),positive=float(pos.sum()/a.sum()) if a.any() else None,utility=float(payoff.mean()),veto=int((~eligible).sum()),unresolved=int((eligible&~a).sum()),by_vol=[dict(coverage=float(a[(cell//14)==v].mean()),utility=float(payoff[(cell//14)==v].mean())) for v in range(3)],long=int((a&(safe<12)).sum()),short=int((a&(safe>=12)&(safe<FIXED)).sum()),adaptive=int((a&(safe>=FIXED)).sum()),delayed=int((a&np.array([CAND[k][1]>0 for k in safe])).sum())),a,payoff

def paired(a,b):
    d=(b-a).reshape(-1,BLOCK).mean(1); se=d.std(ddof=1)/np.sqrt(len(d)); return dict(mean=float(d.mean()),lower95=float(d.mean()-1.96*se),upper95=float(d.mean()+1.96*se))

def experiment(neutral_signal):
    train=corpus(101,4096,neutral_signal); cal=corpus(202,4096,neutral_signal)
    policies={k:fit(train,cal,c) for k,c in [('baseline',BASE),('expanded',list(range(FIXED))),('adaptive',list(range(len(CAND))))]}
    out=dict(candidates=len(CAND),baseline_candidates=len(BASE),train_origins=len(train[0]),cal_origins=len(cal[0]),calibration_z=Z,policies={k:dict(admitted_cells=int((p[1]>0).sum()),total_cells=NC,minimum_calibration_blocks=int(p[3].min())) for k,p in policies.items()},tests={})
    for seed in (303,404,505):
        data=corpus(seed,512,neutral_signal); b,ba,bp=evaluate(data,policies['baseline']); e,ea,ep=evaluate(data,policies['expanded']); f,fa,fp=evaluate(data,policies['adaptive']); out['tests'][str(seed)]=dict(baseline=b,expanded=e,adaptive=f,paired_coverage=paired(ea.astype(float),fa.astype(float)),paired_utility=paired(ep,fp),adaptive_coverage_ci=paired(np.zeros(len(fa)),fa.astype(float)))
    return out
def main():
    print(json.dumps(dict(null_neutral=experiment(False),reversion_neutral=experiment(True)),indent=2))
if __name__=='__main__': main()
