"""Offline conditional position supervision and validation-only policy admission."""
from dataclasses import dataclass, replace
import copy
import math
import numpy as np
import torch
from torch.nn import functional as F
from fit_method_bank import Net, tensor, optimize
from fit_position import WIDTHS, Fitted, inputs, decide
from position_replay import KEEP, EXTEND, PAIR, CLOSE, teacher, replay, keep, need


@dataclass(frozen=True)
class Risk:
    min_gain: float = 1.
    downside_penalty: float = 1.
    max_underperform: float = .25


@dataclass(frozen=True)
class Value:
    decision: object
    mean_net: float
    mean_gain: float
    downside: float
    underperform: float
    utility: float


def conditional_teacher(p, branches, k, weights, sl_axis, tp_axis, risk=Risk(), *, resume_ms=None):
    """One action for a common observed state, evaluated on every future branch.

    Weights must be fixed from training-only information. No branch-dependent
    action, no hindsight maximum averaged across branches. Returns None on
    independent guard exit. Future branches are labels, never inference inputs.
    """
    paths=tuple(tuple(path) for path in branches);w=np.asarray(weights,dtype=float)
    need(len(paths)>=2 and all(paths) and len(set(paths))==len(paths) and
         w.shape==(len(paths),) and np.isfinite(w).all() and (w>0).all() and
         math.isclose(float(w.sum()),1.,rel_tol=0,abs_tol=1e-12),'scenario distribution')
    w=w/float(w.sum())
    need(all(path[0]==paths[0][0] for path in paths) and paths[0][0].ack=='accept','common acknowledged scenario origin')
    need(math.isfinite(risk.min_gain) and risk.min_gain>=0 and math.isfinite(risk.downside_penalty) and risk.downside_penalty>=0 and 0<=risk.max_underperform<=1,'risk policy')
    sl_axis,tp_axis=tuple(sl_axis),tuple(tp_axis)
    tables=[teacher(p,path,k,sl_axis,tp_axis,resume_ms=resume_ms) for path in paths]
    if tables[0] is None:
        need(all(t is None for t in tables),'inconsistent guard');return None
    actions=tuple(a for a,_ in tables[0][1]);need(actions[0].action==KEEP,'baseline')
    need(all(t is not None and tuple(a for a,_ in t[1])==actions for t in tables),'scenario candidate mismatch')
    net=np.asarray([[v for _,v in t[1]] for t in tables]);delta=net-net[:,0:1]
    values=[];best=None
    for i,a in enumerate(actions):
        gain=float(w@delta[:,i]);down=float(w@np.maximum(-delta[:,i],0));under=min(1.,max(0.,float(w@(delta[:,i]<0))));utility=gain-risk.downside_penalty*down
        v=Value(a,float(w@net[:,i]),gain,down,under,utility)
        need(all(math.isfinite(x) for x in (v.mean_net,gain,down,under,utility)),'nonfinite conditional value')
        values.append(v)
        if best is None or (utility>best.utility and gain>=risk.min_gain and under<=risk.max_underperform):best=v
    return best,tuple(values)


@dataclass
class ConditionalFitted(Fitted):
    value_model: Net
    value_scale: float
    value_loss: tuple


def candidate_features(a):
    need(a.action in (KEEP,EXTEND,PAIR,CLOSE) and all(math.isfinite(x) and x>=0 for x in (a.sl_ratio,a.tp_ratio)),'candidate action/geometry')
    return [float(i==a.action) for i in range(4)]+[a.sl_ratio,a.tp_ratio]


def fit(bank,groups,*,after_ms,sl_axis,tp_axis,risk=Risk(),epochs=80,lr=.003):
    """Distill decisions and train an offline conditional-value auxiliary head."""
    need(bool(groups) and after_ms>=bank.fit_end*60000,'fit settings');b=copy.deepcopy(bank)
    ids=set();origins=set();xs=[];ys=[];gs=[];vs=[];cs=[];owner=[];weights=[];end=0
    for g in groups:
        p=g['position'];k=g['policy'];c=g['capture'];paths=g['branches']
        need(len(paths)>=2 and all(paths),'missing scenario branches');m=paths[0][0].market
        key=(int(c.words[1]),int(c.words[2]),c.ratios.origin)
        need(g['fold']==8 and p.id not in ids and key not in origins and after_ms<g['info_start_ms']<=p.opened and all(path[-1].market.quote.ms<=g['target_end_ms'] for path in paths),'group fold/interval')
        ids.add(p.id);origins.add(key);end=max(end,g['target_end_ms'])
        label=conditional_teacher(p,paths,k,g['weights'],sl_axis,tp_axis,risk)
        if label is None or (m.quote.ask-m.quote.bid)/m.scale>k.max_spread:continue
        x=inputs(b,c,p,m,k);a=label[0].decision
        for v in label[1]:
            owner.append(len(xs));cs.append(candidate_features(v.decision));vs.append((v.mean_gain,v.downside,v.underperform));weights.append(1/len(label[1]))
        xs.append(x);ys.append(a.action);gs.append((a.sl_ratio,a.tp_ratio))
    need(bool(xs),'no conditional labels');x=tensor(xs);a=torch.tensor(ys,dtype=torch.long);g=tensor(gs);net=Net(WIDTHS)
    aux=Net((22,32,3));idx=torch.tensor(owner,dtype=torch.long);c=tensor(cs);vtarget=tensor(vs);w=tensor(weights)
    scale=float(vtarget[:,:2].square().mean().sqrt().clamp_min(1.))
    def value_loss(h):
        z=aux(torch.cat((h[idx],c),1));target=vtarget[:,:2]/scale
        err=(z[:,0]-target[:,0]).square()+(F.softplus(z[:,1])-target[:,1]).square()+F.binary_cross_entropy_with_logits(z[:,2],vtarget[:,2],reduction='none')
        return (w*err).sum()/len(xs)
    def loss():
        h=net.hidden(x);z=net.layers[-1](h);v=F.cross_entropy(z[:,:4],a);s=a==PAIR;t=(a==PAIR)|(a==EXTEND)
        if s.any():v=v+(F.softplus(z[s,4])-g[s,0]).square().mean()
        if t.any():v=v+(F.softplus(z[t,5])-g[t,1]).square().mean()
        return v+.5*value_loss(h)
    initial=float(value_loss(net.hidden(x)).detach())
    hist=optimize(list(net.parameters())+list(aux.parameters()),loss,epochs,lr)
    final=float(value_loss(net.hidden(x)).detach())
    return ConditionalFitted(b,net.eval(),end,frozenset(ids),hist,tuple(torch.bincount(a,minlength=4).tolist()),.5,aux.eval(),scale,(initial,final))


def estimate(f,c,p,m,k,a):
    """Offline diagnostics only: gain bps, expected downside bps, underperformance probability."""
    from position_replay import update, exit_before_policy
    need(c.ratios.origin>(f.end_ms+59999)//60000 and not exit_before_policy(p,m) and a.revision==p.revision,'candidate context')
    need(a.action in (KEEP,CLOSE) or update(p,m,k,a) is not None,'inadmissible candidate')
    x=inputs(f.bank,c,p,m,k)
    if a.action==KEEP:return (0.,0.,0.)
    with torch.no_grad():
        h=f.model.hidden(tensor(x)[None,:]);z=f.value_model(torch.cat((h,tensor(candidate_features(a))[None,:]),1))[0]
    result=(float(z[0])*f.value_scale,float(F.softplus(z[1]))*f.value_scale,float(z[2].sigmoid()))
    need(all(math.isfinite(v) for v in result),'nonfinite estimate');return result


def _rollout(f,rows,fold,after_ms,used_ids,enabled):
    need(bool(rows),'empty evaluation fold');ids=set();origins=set();pairs=[];end=0
    for r in rows:
        p=r['position'];events=tuple(r['events']);k=r['policy'];cs=r['captures'];c=cs[events[0].market.quote.ms]
        key=(int(c.words[1]),int(c.words[2]),c.ratios.origin)
        need(r['fold']==fold and p.id not in ids and p.id not in used_ids and key not in origins and after_ms<r['info_start_ms']<=p.opened and events[-1].market.quote.ms<=r['target_end_ms'],'evaluation fold/interval')
        ids.add(p.id);origins.add(key);end=max(end,r['target_end_ms'])
        a=replay(p,events,k,keep);b=replay(p,events,k,lambda p,m:decide(f,cs[m.quote.ms],p,m,k) if enabled else keep(p,m));pairs.append((a,b))
    valid=[(a,b) for a,b in pairs if a.net_bps is not None and b.net_bps is not None];gain=[b.net_bps-a.net_bps for a,b in valid]
    report=dict(total=len(pairs),resolved=len(valid),unresolved=len(pairs)-len(valid),static_mean=float(np.mean([a.net_bps for a,b in valid])) if valid else None,dynamic_mean=float(np.mean([b.net_bps for a,b in valid])) if valid else None,mean_gain=float(np.mean(gain)) if gain else None,worsened=sum(g<0 for g in gain),improved=sum(g>0 for g in gain),updates=sum(b.updates for a,b in pairs))
    return report,end,frozenset(ids)


@dataclass(frozen=True)
class Selection:
    fitted: Fitted
    enabled: bool
    validation_end: int
    validation_ids: frozenset
    report: dict
    trials: tuple = ()


def calibrate(f,rows,thresholds=(.5,.7,.9),*,min_gain=1.,max_underperform=.25):
    """Select a confidence threshold using only validation rollouts; fallback KEEP.

    Softmax threshold is an admission score, not a calibrated probability.
    No unresolved runs or nonpositive improvement allowed for admission.
    """
    need(thresholds and all(0<t<=1 for t in thresholds) and len(set(thresholds))==len(thresholds) and math.isfinite(min_gain) and min_gain>0 and 0<=max_underperform<=1,'validation policy')
    baseline,end,ids=_rollout(f,rows,9,f.end_ms,f.ids,False)
    best=Selection(copy.deepcopy(f),False,end,ids,baseline)
    trials=[]
    for t in sorted(thresholds,reverse=True):
        candidate=replace(f,confidence=t);r,_,_=_rollout(candidate,rows,9,f.end_ms,f.ids,True)
        trials.append((t,r))
        if (not r['unresolved'] and r['mean_gain']>=min_gain and r['worsened']/r['total']<=max_underperform and r['mean_gain']>best.report['mean_gain']):
            best=Selection(copy.deepcopy(candidate),True,end,ids,r)
    return replace(best,trials=tuple(trials))


def evaluate(s,rows):
    """Later untouched fold, no optimization or threshold selection."""
    return _rollout(s.fitted,rows,10,s.validation_end,s.fitted.ids|s.validation_ids,s.enabled)[0]
