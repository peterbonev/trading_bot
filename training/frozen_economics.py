"""Offline frozen-policy economics. No Argmax selection or live activation."""
from bisect import bisect_left
from dataclasses import dataclass
import copy
import math
import numpy as np
import torch
from torch import nn
from torch.nn import functional as F
from causal_corpus import require, floats
from fit_method_bank import bank_input, tensor, optimize, check_rows
from joint_argmax import HORIZONS, BUY, SELL, HOLD, STOP, TARGET, TIME, _grid


@dataclass(frozen=True)
class Candidate:
    action: int
    horizon: int = 0
    entry: float = 0.
    sl: float = 0.
    tp: float = 0.
    deadline: int = 0
    valid_until: int = 0
    net_rr: float = 0.


def geometry(c, logits):
    """Replicate native pre-economic guards. None means rejected, HOLD is valid."""
    z=np.asarray(logits,dtype=float);require(z.shape==(11,) and np.isfinite(z).all(),'logits')
    w=c.words;bid,ask,tick,distance,fee,slip=floats(w[26:32]);k=floats(w[34:41])
    age=c.now-int(w[25]);remaining=int(w[24])-c.now
    if age>int(w[32]) or not c.ratios.valid[4,2]:return None
    scale=(bid+(ask-bid)*.5)*c.ratios.values[4,2];cost=(fee+slip)/10000
    if not math.isfinite(scale) or scale<=0 or not math.isfinite(cost) or (ask-bid)/scale>k[6]:return None
    a=BUY if z[1]>z[0] and z[1]>z[2] else SELL if z[2]>z[0] and z[2]>z[1] else HOLD
    if not a:return Candidate(HOLD)
    h=HORIZONS[int(np.argmax(z[3:7]))];duration=h*60000
    if duration>remaining:return None
    alpha,beta=(max(v,0.)+math.log1p(math.exp(-abs(v))) for v in z[7:9])
    if not (k[0]<=alpha<=k[1] and k[2]<=beta<=k[3]):return None
    d=1 if a==BUY else -1;entry,liquidation=(ask,bid) if a==BUY else (bid,ask)
    sl=_grid(entry-d*alpha*scale,tick,d<0);tp=_grid(entry+d*beta*scale,tick,d>0)
    if not (math.isfinite(sl) and math.isfinite(tp) and min(sl,tp)>0 and d*(liquidation-sl)>0 and d*(tp-liquidation)>0 and d*(liquidation-sl)>=distance and d*(tp-liquidation)>=distance):return None
    risk,reward=d*(entry-sl),d*(tp-entry);fee=entry*cost
    rr=(reward-fee)/(risk+fee) if risk+fee>0 else math.nan
    if not (math.isfinite(rr) and rr>=k[4] and k[0]<=risk/scale<=k[1] and k[2]<=reward/scale<=k[3]):return None
    ttl=min(int(w[33]),int(w[32])-age,59999-c.now%60000)
    if ttl<=0:return None
    return Candidate(a,h,float(entry),float(sl),float(tp),c.now+duration,c.now+ttl,float(rr))


def replay(c,candidate,quotes,max_gap_ms):
    """Evaluate exactly one frozen candidate. Full chosen-horizon path required."""
    require(candidate is not None and candidate.action in (BUY,SELL),'directional candidate required')
    require(type(max_gap_ms) is int and max_gap_ms>0,'gap policy')
    qs=tuple(quotes);bid,ask,_,_,fee,slip=floats(c.words[26:32])
    require(qs and (qs[0].ms,qs[0].bid,qs[0].ask)==(c.now,bid,ask) and qs[0].session,'entry quote')
    times=[q.ms for q in qs];require(all(type(t) is int and 0<t<2**63 for t in times) and all(a<b for a,b in zip(times,times[1:])),'quote order')
    end=bisect_left(times,candidate.deadline)
    require(0<end<len(qs) and times[end]<=int(c.words[24]) and times[end]-candidate.deadline<=max_gap_ms,'incomplete path')
    require(all(q.session==qs[0].session and math.isfinite(q.bid) and math.isfinite(q.ask) and 0<q.bid<=q.ask for q in qs[:end+1]) and all(b-a<=max_gap_ms for a,b in zip(times[:end],times[1:end+1])),'invalid path')
    d=1 if candidate.action==BUY else -1
    for q in qs[1:end+1]:
        x=q.bid if d==1 else q.ask
        if d*(x-candidate.sl)<=0:reason,fill=STOP,x;break
        if d*(x-candidate.tp)>=0:reason,fill=TARGET,candidate.tp;break
        reason,fill=TIME,x
    net=10000*d*(fill-candidate.entry)/candidate.entry-fee-slip
    require(math.isfinite(net),'nonfinite economic label')
    return net,q.ms,reason,times[end]


@dataclass
class Frozen:
    bank: object
    consultant: object


def freeze(bank,consultant):
    """Private copy; callers must not mutate returned models or provenance."""
    require(consultant.fit_end>=bank.fit_end and not bank.ids.intersection(consultant.ids),'fit metadata')
    require(not torch.count_nonzero(consultant.model.layers[-1].weight[9:]).item() and not torch.count_nonzero(consultant.model.layers[-1].bias[9:]).item(),'expected disabled economic heads')
    b,s=copy.deepcopy(bank),copy.deepcopy(consultant)
    for net in [*b.models,s.model]:
        net.eval()
        for p in net.parameters():p.requires_grad_(False)
    return Frozen(b,s)


def predict(f,c):
    require(c.ratios.origin>f.consultant.fit_end,'frozen cutoff')
    x,_,_=bank_input(f.bank,c)
    with torch.no_grad():
        h=f.consultant.model.hidden(tensor(x)[None,:]);z=f.consultant.model.layers[-1](h)
    return geometry(c,z.numpy().ravel()),h.numpy().ravel().copy()


@dataclass(frozen=True)
class Example:
    c: object
    candidate: Candidate | None
    hidden: np.ndarray
    net: float | None


def collect(f,rows,fold,after_ms,used_ids,max_gap_ms):
    """Partition check includes all captures, even HOLD/rejected. No selection by net."""
    end,start=check_rows(rows,fold);ids=frozenset(r['capture'].id for r in rows)
    require(start>after_ms and not ids.intersection(used_ids),'economic fold overlap')
    keys=[(int(r['capture'].words[1]),int(r['capture'].words[2]),r['capture'].ratios.origin) for r in rows]
    require(len(set(keys))==len(keys),'duplicate market origin')
    out=[]
    for r in rows:
        c=r['capture'];p,h=predict(f,c);net=None
        if p is not None and p.action:
            net,_,_,required_end=replay(c,p,r['quotes'],max_gap_ms)
            require(required_end<=r['target_end_ms'],'target outside declared fold')
        out.append(Example(c,p,h,net))
    return out,end,ids


@dataclass
class Economics:
    frozen: Frozen
    head: nn.Linear
    history: list
    scale: float
    fit_end_ms: int
    ids: frozenset
    fit_counts: dict
    max_gap_ms: int
    calibration_end_ms: int = 0
    calibration_ids: frozenset = frozenset()


def counts(examples):
    return dict(total=len(examples),hold=sum(e.candidate is not None and not e.candidate.action for e in examples),rejected=sum(e.candidate is None for e in examples),directional=sum(e.net is not None for e in examples),positive=int(sum(e.net is not None and e.net>0 for e in examples)),nonpositive=int(sum(e.net is not None and e.net<=0 for e in examples)))


def design(examples):
    a=[e for e in examples if e.net is not None]
    require(a,'no directional candidates')
    return tensor([e.hidden for e in a]),tensor([e.net for e in a])


def fit(f,rows,*,max_gap_ms,epochs=80,lr=.03):
    used=f.bank.ids|f.consultant.ids
    examples,end,ids=collect(f,rows,3,f.consultant.fit_end*60000,used,max_gap_ms)
    x,y=design(examples);binary=(y>0).double();require(bool(binary.any() and (binary==0).any()),'both economic classes required')
    scale=float(y.square().mean().sqrt().clamp_min(1.));head=nn.Linear(16,2,dtype=torch.float64)
    with torch.no_grad():head.weight.zero_();head.bias.zero_()
    def loss():
        z=head(x);return F.binary_cross_entropy_with_logits(z[:,0],binary)+((z[:,1]-y/scale)**2).mean()
    hist=optimize(head.parameters(),loss,epochs,lr)
    # Fold the training-only scaling into the expected-bps output row.
    with torch.no_grad():head.weight[1]*=scale;head.bias[1]*=scale
    return Economics(f,head.eval(),hist,scale,end,used|ids,counts(examples),max_gap_ms)


def calibrate(e,rows):
    require(not e.calibration_end_ms,'already calibrated')
    examples,end,ids=collect(e.frozen,rows,4,e.fit_end_ms,e.ids,e.max_gap_ms)
    x,y=design(examples);rate=float((y>0).double().mean());require(0<rate<1,'calibration needs both classes')
    result=copy.deepcopy(e)
    with torch.no_grad():
        z=result.head(x);require(bool(torch.isfinite(z).all()),'calibration predictions')
        # Fixed slope, intercept-only logistic calibration on this partition.
        lo=-float(z[:,0].max())-100.;hi=-float(z[:,0].min())+100.
        for _ in range(100):
            mid=(lo+hi)*.5
            if float((z[:,0]+mid).sigmoid().mean())<rate:lo=mid
            else:hi=mid
        result.head.bias[0]+=(lo+hi)*.5
        result.head.bias[1]+=(y-z[:,1]).mean()
    require(all(bool(torch.isfinite(p).all()) for p in result.head.parameters()),'nonfinite calibration')
    result.calibration_end_ms=end;result.calibration_ids=ids
    return result


def evaluate(e,rows):
    """Frozen calibration and capture policy thresholds; no fit or selection tuning."""
    require(e.calibration_end_ms>e.fit_end_ms,'calibration required')
    a,_,_=collect(e.frozen,rows,5,e.calibration_end_ms,e.ids|e.calibration_ids,e.max_gap_ms)
    x,y=design(a)
    with torch.no_grad():z=e.head(x);require(bool(torch.isfinite(z).all()),'holdout predictions');p=z[:,0].sigmoid();net=z[:,1]
    directional=[v for v in a if v.net is not None];threshold=tensor([floats(v.c.words[39:40])[0] for v in directional]);take=(p>=threshold)&(net>0)
    return {**counts(a),'brier':float((p-(y>0).double()).square().mean()),'net_mae_bps':float((net-y).abs().mean()),'mean_realized_bps':float(y.mean()),'selected':int(take.sum()),'selected_nonpositive':int(((y<=0)&take).sum()),'selected_mean_bps':float(y[take].mean()) if take.any() else None}
