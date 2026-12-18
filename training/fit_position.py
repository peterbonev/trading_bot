"""Offline position imitation and frozen sequential evaluation; not a live adapter."""
from dataclasses import dataclass
import math
import copy
import numpy as np
import torch
from torch.nn import functional as F
from fit_method_bank import Net, bank_input, tensor, optimize
from position_replay import (KEEP, EXTEND, PAIR, CLOSE, Decision, keep, replay,
                             teacher, update, validate, exit_before_policy, liquidation, need)

WIDTHS = (2830,64,32,32,16,16,6)


def inputs(bank,c,p,m,k):
    """Native position context; capture and replay market must agree."""
    from causal_corpus import floats
    q=m.quote; w=c.words
    bid,ask,tick,distance,fee,slip=floats(w[26:32])
    scale=(bid+(ask-bid)*.5)*c.ratios.values[4,2]
    need(c.now==q.ms and (bid,ask,tick,distance,fee+slip)==(q.bid,q.ask,k.tick,k.min_distance,k.cost_bps) and
         0<=c.now-int(w[25])<=int(w[32]) and p.deadline<=int(w[24]) and
         c.ratios.valid[4,2] and math.isfinite(scale) and scale>0 and scale==m.scale and p.deadline>q.ms,'position capture mismatch')
    # Match the native H1/H4 extension guard, not an externally asserted trend.
    v=c.ratios.values[4:];mask=c.ratios.valid[4:];cols=(7,8,9,10,11,12)
    trend=0
    if mask[:,cols].all():
        for d in (1,-1):
            if (v[:,7:10]*d>0).all() and (v[:,10]>=.2).all() and (v[:,11:13]==d).all():trend=d
    need(m.trend==trend,'trend mismatch')
    x,_,_=bank_input(bank,c);d=p.side;l=liquidation(p,m)
    context=[d,d*(l-p.entry)/scale,d*(l-p.sl)/scale,d*(p.tp-l)/scale,(ask-bid)/scale,
             min(1.,(p.deadline-q.ms)/3600000),min(1.,(q.ms-p.opened)/3600000),
             k.cost_bps/10000,distance/scale,(l-m.lower)/scale,(m.upper-l)/scale,tick/scale]
    result=np.concatenate((x[:2822-4],context))
    need(result.shape==(2830,) and np.isfinite(result).all(),'position inputs')
    return result


def choose_label(p,m,k,labels):
    best,all_=labels
    # Do not change KEEP/CLOSE winners. Among equally profitable updates prefer
    # the tighter stop. This is a risk tie-break, not extra realized profit.
    if best[0].action in (EXTEND,PAIR):
        same=[a for a in all_ if a[0].action in (EXTEND,PAIR) and a[1]==best[1]]
        best=max(same,key=lambda a:p.side*update(p,m,k,a[0]).sl)
    return best[0]


def collect(bank,rows,fold,after_ms,used_ids,sl_axis,tp_axis,behavior=keep):
    """One original trade per row; causal behavior visits intermediate states.

    Future suffix is used only to label states. No label-driven rollout.
    Entire trade dependency interval stays within the caller's partition.
    """
    need(bool(rows),'empty fold');ids=set();samples=[];end=0
    for r in rows:
        p=r['position'];events=tuple(r['events']);k=r['policy'];cs=r['captures']
        need(r['fold']==fold and p.id not in ids and p.id not in used_ids and
             after_ms<r['info_start_ms']<=p.opened and events and events[-1].market.quote.ms<=r['target_end_ms'],'trade fold/interval')
        ids.add(p.id);end=max(end,r['target_end_ms']);validate(p,events,k)
        prev=p.opened
        for i,e in enumerate(events):
            m=e.market
            if exit_before_policy(p,m):break
            c=cs[m.quote.ms];x=inputs(bank,c,p,m,k)
            if e.ack=='accept' and (m.quote.ask-m.quote.bid)/m.scale<=k.max_spread:
                label=teacher(p,events[i:],k,sl_axis,tp_axis,resume_ms=prev)
                a=choose_label(p,m,k,label);samples.append((x,a.action,a.sl_ratio,a.tp_ratio))
            a=behavior(p,m);need(isinstance(a,Decision) and a.revision==p.revision and a.action in (KEEP,EXTEND,PAIR,CLOSE),'behavior decision')
            if a.action==CLOSE:break
            if a.action in (EXTEND,PAIR):
                new=update(p,m,k,a)
                if new is not None:
                    if e.ack=='unknown':break
                    if e.ack=='accept':p=new
            prev=m.quote.ms
    return samples,end,frozenset(ids)


@dataclass
class Fitted:
    bank: object
    model: Net
    end_ms: int
    ids: frozenset
    history: list
    counts: tuple
    confidence: float


def fit(bank,rows,*,after_ms,sl_axis,tp_axis,behavior=keep,confidence=.5,epochs=40,lr=.003):
    need(after_ms>=bank.fit_end*60000 and 0<confidence<=1,'fit settings')
    b=copy.deepcopy(bank)
    samples,end,ids=collect(b,rows,6,after_ms,frozenset(),sl_axis,tp_axis,behavior)
    need(bool(samples),'no supervised states')
    x=tensor([r[0] for r in samples]);a=torch.tensor([r[1] for r in samples],dtype=torch.long);g=tensor([r[2:] for r in samples]);net=Net(WIDTHS)
    # Average each action-dependent regression over its own valid subset.
    def loss():
        z=net(x);v=F.cross_entropy(z[:,:4],a);s=a==PAIR;t=(a==PAIR)|(a==EXTEND)
        if s.any():v=v+(F.softplus(z[s,4])-g[s,0]).square().mean()
        if t.any():v=v+(F.softplus(z[t,5])-g[t,1]).square().mean()
        return v
    hist=optimize(net.parameters(),loss,epochs,lr)
    return Fitted(b,net.eval(),end,ids,hist,tuple(torch.bincount(a,minlength=4).tolist()),confidence)


def decide(f,c,p,m,k):
    need(c.ratios.origin>(f.end_ms+59999)//60000,'position fit cutoff')
    if exit_before_policy(p,m):return Decision(CLOSE,p.revision)
    x=inputs(f.bank,c,p,m,k)
    if (m.quote.ask-m.quote.bid)/m.scale>k.max_spread:return keep(p,m)
    age=c.now-int(c.words[25]);ttl=min(int(c.words[33]),int(c.words[32])-age,59999-c.now%60000,p.deadline-c.now-1)
    with torch.no_grad():z=f.model(tensor(x)[None,:])[0]
    if not torch.isfinite(z).all():return keep(p,m)
    a=int(z[:4].argmax());score=float(z[:4].softmax(0)[a])
    if score<f.confidence or int((z[:4]==z[a]).sum())!=1:return keep(p,m)
    s,t=map(float,F.softplus(z[4:]));d=Decision(a,p.revision,s,t)
    return keep(p,m) if a in (EXTEND,PAIR) and (ttl<=0 or update(p,m,k,d) is None) else d


def evaluate(f,rows):
    """Frozen dynamic versus static replay; unresolved pairs never zero-filled."""
    ids=set();pairs=[]
    for r in rows:
        p=r['position'];events=tuple(r['events']);k=r['policy'];cs=r['captures']
        need(r['fold']==7 and p.id not in ids and p.id not in f.ids and f.end_ms<r['info_start_ms']<=p.opened and events and events[-1].market.quote.ms<=r['target_end_ms'],'holdout fold/interval')
        ids.add(p.id)
        a=replay(p,events,k,keep);b=replay(p,events,k,lambda p,m:decide(f,cs[m.quote.ms],p,m,k));pairs.append((a,b))
    valid=[(a,b) for a,b in pairs if a.net_bps is not None and b.net_bps is not None]
    return dict(total=len(pairs),resolved=len(valid),unresolved=len(pairs)-len(valid),
                static_mean=float(np.mean([a.net_bps for a,b in valid])) if valid else None,
                dynamic_mean=float(np.mean([b.net_bps for a,b in valid])) if valid else None,
                improved=sum(b.net_bps>a.net_bps for a,b in valid),
                worsened=sum(b.net_bps<a.net_bps for a,b in valid),
                updates=sum(b.updates for a,b in pairs))


def export_dev(path,f):
    """Test-only bank and position weights, no activation metadata/signature."""
    import struct
    arrays=[f.bank.mean,f.bank.scale,*[m.native() for m in f.bank.models],f.model.native()]
    need([len(a) for a in arrays]==[2232,2232]+[168240]*8+[185222] and all(np.isfinite(a).all() for a in arrays),'position export')
    with open(path,'xb') as out:
        out.write(struct.pack('<8s9Qd',b'TBDEVPC1',f.bank.generation,f.bank.fit_end,(f.end_ms+59999)//60000,*f.bank.required,f.confidence))
        for a in arrays:out.write(np.asarray(a,dtype='<f8').tobytes())
