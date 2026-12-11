"""R88 offline regime-warning research. No broker or order interfaces.

Timestral produces warnings only. Entry/exit proposals must come from the frozen
technical strategy. The CLI consumes a raw technical candidate ledger and causal
regime/forecast observations; see --help. The bundled self-test is synthetic.
The model export is a pinned third-party ONNX conversion, not native HyperROOT.
"""
import argparse, bisect, collections as C, datetime as dt, json, math, statistics as st
from dataclasses import dataclass
from pathlib import Path
import numpy as np
from r84_timestral5m_adapter import TimestralCPU, CONTEXT, MIN_OBSERVED

UTC=dt.timezone.utc

def timestamp(x):
    t=dt.datetime.fromisoformat(x.replace('Z','+00:00')) if isinstance(x,str) else x
    if t.tzinfo is None or t.utcoffset()!=dt.timedelta(0): raise ValueError('UTC timestamp required')
    return t

@dataclass(frozen=True)
class Policy:
    warning_atr: float=.75
    weakening_atr: float=.25
    confirmation_updates: int=2
    recovery_updates: int=2
    max_age_hours: int=4
    weakening_factor: float=.5

@dataclass(frozen=True)
class Warning:
    state: str
    direction: int
    at: dt.datetime
    reason: str


def classify(direction, price, atr, h1, h4=None, policy=Policy()):
    """Independent observed trend direction; forecasts are marginal quantiles.
    No interpretation as first-passage or joint reversal probabilities.
    H1 requires four future closes; optional H4 requires three future closes.
    """
    if direction==0:return 'SIDEWAYS'
    if direction not in (-1,1) or not math.isfinite(price) or price<=0 or not math.isfinite(atr) or atr<=0:return 'UNKNOWN'
    if h1 is None:return 'UNKNOWN'
    f=np.asarray(h1,float)
    if f.shape!=(4,21) or not np.isfinite(f).all() or np.any(f<=0) or np.any(np.diff(f,axis=1)<-1e-5):return 'UNKNOWN'
    if h4 is not None:
        g=np.asarray(h4,float)
        if g.shape!=(3,21) or not np.isfinite(g).all() or np.any(g<=0) or np.any(np.diff(g,axis=1)<-1e-5):return 'UNKNOWN'
    adverse=direction*(f[:,10]-price)/atr
    # Direction-normalized favorable quartile. No probability of crossing is inferred.
    quartile=direction*(f[:,15 if direction==1 else 5]-price)/atr
    confirmed=bool(np.all(adverse[-2:]<=-policy.warning_atr))
    strong=bool(confirmed and np.all(quartile[-2:]<=0))
    corroborated=h4 is not None and bool(np.all(direction*(g[-2:,10]-price)/atr<=-policy.warning_atr))
    if strong or (confirmed and corroborated):return 'STRONG_ADVERSE'
    if confirmed:return 'ADVERSE'
    if np.all(adverse[-2:]<=-policy.weakening_atr):return 'WEAKENING'
    return 'CLEAR'

class Controller:
    def __init__(self, policy=Policy()):
        self.p=policy;self.last=None;self.adverse=0;self.clear=0
    def update(self, at, direction, price, atr, h1, h4=None):
        at=timestamp(at)
        if self.last is not None and at<=self.last.at:raise ValueError('non-monotonic oracle update')
        new_regime=self.last is None or self.last.direction!=direction
        stale=self.last is not None and at-self.last.at>dt.timedelta(hours=self.p.max_age_hours)
        previous='UNKNOWN' if new_regime or stale else self.last.state
        if new_regime or stale:self.adverse=self.clear=0
        evidence=classify(direction,price,atr,h1,h4,self.p)
        if evidence in ('UNKNOWN','SIDEWAYS'):
            self.adverse=self.clear=0;state=evidence
        elif evidence in ('ADVERSE','STRONG_ADVERSE'):
            self.clear=0;self.adverse+=1
            state='REVERSAL_WARNING' if evidence=='STRONG_ADVERSE' or self.adverse>=self.p.confirmation_updates or previous=='REVERSAL_WARNING' else 'WEAKENING'
        elif evidence=='WEAKENING':
            self.adverse=self.clear=0;state='REVERSAL_WARNING' if previous=='REVERSAL_WARNING' else 'WEAKENING'
        else:
            self.adverse=0;self.clear+=1
            # Reversal warnings cannot clear on a single favorable update.
            state=previous if previous in ('WEAKENING','REVERSAL_WARNING') and self.clear<self.p.recovery_updates else 'STABLE'
        self.last=Warning(state,direction,at,evidence);return self.last
    def factor(self, at, observed_direction, strategy):
        return eligibility(self.last, at, observed_direction, strategy, self.p)

def eligibility(w, at, observed_direction, strategy, policy=Policy()):
    """No entry is generated. The factor only restricts an existing technical proposal."""
    at=timestamp(at)
    if strategy not in ('LONG_A','LONG_B','SHORT_A','SHORT_B'):raise ValueError('invalid strategy')
    if observed_direction not in (-1,1):return 0.,'SIDEWAYS'
    d=1 if strategy.startswith('LONG') else -1
    if (strategy.endswith('_B') and d!=observed_direction) or (strategy.endswith('_A') and d==observed_direction):return 0.,'TECHNICAL_REGIME_CONFLICT'
    if w is None or w.at>at or at-w.at>dt.timedelta(hours=policy.max_age_hours) or w.direction!=observed_direction:return 0.,'STALE_OR_MISSING'
    if w.state in ('UNKNOWN','SIDEWAYS'):return 0.,w.state
    if strategy.endswith('_A'):return 1.,'CORRECTION_UNCHANGED'
    if w.state=='REVERSAL_WARNING':return 0.,'REVERSAL_WARNING'
    if w.state=='WEAKENING':return policy.weakening_factor,'WEAKENING'
    return 1.,'STABLE'

class TrendTimestralCPU(TimestralCPU):
    """Pinned CPU ONNX adapter; 4 H1 steps or 3 H4 steps, no trading gate."""
    def predict(self, context, horizon):
        x=np.asarray(context,np.float32)
        if x.ndim==1:x=x[None,:]
        if x.ndim!=2 or x.shape[1]!=CONTEXT or horizon not in (3,4):raise ValueError('forecast shape/horizon')
        mask=np.isfinite(x);n=len(x)
        if np.any(mask.sum(axis=1)<MIN_OBSERVED) or not mask[:,-1].all() or np.any(x[mask]<=0):raise ValueError('invalid observations')
        fill=np.zeros_like(x)
        for j in range(CONTEXT):fill[:,j]=np.where(mask[:,j],x[:,j],fill[:,j-1] if j else 0)
        v=np.concatenate([fill,-fill]);o=np.concatenate([mask,mask]);nr=2*n
        q,scale=self.session.run(['quantiles','last_scale'],{'x':v,'obs':o,'group_ids':np.arange(nr,dtype=np.int64),'role_ids':np.zeros(nr,dtype=np.int64),'known_future':np.zeros((nr,32),np.float32),'known_future_mask':np.zeros((nr,32),bool)})
        if q.shape!=(nr,32,21) or scale.shape!=(nr,) or not np.isfinite(scale).all() or np.any(scale<0):raise ValueError('invalid graph output')
        lo=np.min(np.where(o,v,np.inf),axis=1)-1e4*scale;hi=np.max(np.where(o,v,-np.inf),axis=1)+1e4*scale
        q=np.clip(q,lo[:,None,None],hi[:,None,None]);q=np.maximum(0,(q[:n,:horizon]-q[n:,:horizon,::-1])*.5)
        if not np.isfinite(q).all() or np.any(np.diff(q,axis=-1)<-1e-5):raise ValueError('invalid quantiles')
        return q

def contexts(closes, origins, minutes):
    """closes keyed by bar open; only fully completed bar slots strictly before origin."""
    if minutes not in (60,240):raise ValueError('unsupported interval')
    parsed={timestamp(k):v for k,v in closes.items()};valid=[];xs=[]
    for t in map(timestamp,origins):
        if t.second or t.microsecond or t.minute or (minutes==240 and t.hour%4):raise ValueError('unaligned origin')
        x=np.array([parsed.get(t-dt.timedelta(minutes=minutes*j),np.nan) for j in range(CONTEXT,0,-1)],np.float32)
        mask=np.isfinite(x)
        if mask.sum()>=MIN_OBSERVED and mask[-1] and np.all(x[mask]>0):valid.append(t);xs.append(x)
    return valid,np.asarray(xs,np.float32).reshape(-1,CONTEXT)

def observation_stream(schedule, h1_closes, h4_closes, model, batch=16):
    """schedule: independent periodic UTC observations containing direction, price, ATR.
    Caller must generate regime using observed data only, not future reversal labels.
    No trade timestamps are used to choose forecast origins.
    """
    rows=sorted(schedule,key=lambda x:timestamp(x['at']));times=[timestamp(r['at']) for r in rows]
    if len(set(times))!=len(times):raise ValueError('duplicate forecast origins')
    forecasts={}
    for n,closes,horizon in [(60,h1_closes,4),(240,h4_closes,3)]:
        tt,xx=contexts(closes,times,n);out={}
        for i in range(0,len(tt),batch):
            for t,q in zip(tt[i:i+batch],model.predict(xx[i:i+batch],horizon)):out[t]=q.tolist()
        forecasts[n]=out
    return [dict(r,h1=forecasts[60].get(t),h4=forecasts[240].get(t)) for r,t in zip(rows,times)]

def build_warnings(observations, policy=Policy()):
    ctl=Controller(policy);out=[]
    for r in observations:
        out.append(ctl.update(r['at'],r['direction'],r['price'],r['atr'],r.get('h1'),r.get('h4')))
    return out

def score(rows,cost):
    returns=[r['gross']-cost for r in rows];weighted=[v*r.get('factor',1.) for r,v in zip(rows,returns)]
    gain=sum(v for v in weighted if v>0);loss=-sum(v for v in weighted if v<0)
    eq=peak=dd=0.
    for _,v in sorted(zip([timestamp(r['exit']) for r in rows],weighted)):
        eq+=v;peak=max(peak,eq);dd=max(dd,peak-eq)
    return dict(n=len(rows),win=sum(v>0 for v in returns),net_bps_per_trade=st.mean(returns) if rows else None,weighted_bps=sum(weighted),profit_factor=gain/loss if loss else None,weighted_bps_drawdown=dd)

def select(raw,warnings,mode='oracle',policy=Policy()):
    """One independent simulated position per instrument. Raw candidates must include
    exit results from a frozen deterministic replay (not used by oracle decisions).
    Tie-breaking uses only current entry and level. Rejected positions don't occupy a slot.
    """
    ts=[w.at for w in warnings];free=None;accepted=[];rejected=[]
    assert all(a<b for a,b in zip(ts,ts[1:]))
    for r in sorted(raw,key=lambda x:(timestamp(x['t']),x['s'],abs(x['entry']-x['level']),x.get('ci',0))):
        t=timestamp(r['t']);xt=timestamp(r['exit']);release=timestamp(r['free'])
        if xt<t or release<xt:raise ValueError('invalid position lifecycle')
        if free is not None and t<free:continue
        j=bisect.bisect_right(ts,t)-1
        f,reason=(1.,'BASE') if mode=='base' else eligibility(warnings[j] if j>=0 else None,t,r['regime'],r['s'],policy)
        row=dict(r,factor=f,gate_reason=reason)
        if f<=0:rejected.append(row);continue
        accepted.append(row);free=release
    return accepted,rejected

def evaluate(raw,observations,cost=5,policy=Policy()):
    warnings=build_warnings(observations,policy);a,_=select(raw,warnings,'base',policy);b,rejected=select(raw,warnings,'oracle',policy)
    keys=lambda r:(r['t'],r['s'],r.get('ci',0))
    matched={keys(r) for r in b};blocked=[r for r in a if keys(r) not in matched]
    return dict(baseline=score(a,cost),oracle=score(b,cost),warning_states=dict(C.Counter(w.state for w in warnings)),rejection_reasons=dict(C.Counter(r['gate_reason'] for r in rejected)),baseline_blocked=len(blocked),baseline_losses_removed=sum(r['gross']<cost for r in blocked),baseline_wins_removed=sum(r['gross']>cost for r in blocked),baseline_removed_net_bps=sum(r['gross']-cost for r in blocked),new_admitted=sum(keys(r) not in {keys(x) for x in a} for r in b),accepted=b)

def label_audit(observations, policy=Policy()):
    """Independent label: observed regime flips from +1 to -1 or vice versa,
    optionally through neutral, within the next 24 hours of an oracle observation.
    A later label is never used by the controller. No lead time if no matched warning.
    """
    warnings=build_warnings(observations,policy);future=dt.timedelta(hours=24)
    counts=C.Counter();leads=[]
    for i,w in enumerate(warnings):
        if w.direction not in (-1,1) or w.state=='UNKNOWN':continue
        subsequent=[v for v in warnings[i+1:] if v.at<=w.at+future]
        # Do not score right-censored origins or missing/irregular 4h grid slots.
        if not subsequent or subsequent[-1].at<w.at+future or any(y.at-x.at>dt.timedelta(hours=policy.max_age_hours) for x,y in zip([w]+subsequent,subsequent)):continue
        reversal=next((v for v in subsequent if v.direction==-w.direction),None)
        flagged=w.state=='REVERSAL_WARNING';counts['tp' if flagged and reversal else 'fp' if flagged else 'fn' if reversal else 'tn']+=1
        if flagged and reversal:leads.append((reversal.at-w.at).total_seconds()/3600)
    return dict(confusion=dict(counts),median_warning_lead_hours=st.median(leads) if leads else None,unit='forecast origin, not unique reversal episode')

def selftest():
    t=dt.datetime(2025,1,1,tzinfo=UTC);P=Policy();q=lambda values:np.array([np.linspace(v-.5,v+.5,21) for v in values])
    clear=q([100.4,100.5,100.6,100.7]);weak=q([100,99.9,99.6,99.5]);bad=q([99.9,99.7,99.1,99.1]);strong=q([99.8,99,98.8,98.7]);bull=q([100.1,100.3,100.9,100.9]);n=0
    def check(v):
        nonlocal n
        assert v;n+=1
    check(classify(1,100,1,clear)=='CLEAR');check(classify(1,100,1,weak)=='WEAKENING');check(classify(1,100,1,bad)=='STRONG_ADVERSE')
    # Use a wide interval so marginal upper quartile still spans reference.
    wide=np.array([np.linspace(v-4,v+4,21) for v in [99.9,99.7,99.1,99.1]])
    check(classify(1,100,1,wide)=='ADVERSE');check(classify(-1,100,1,bull)=='STRONG_ADVERSE');check(classify(1,100,1,None)=='UNKNOWN');check(classify(0,100,1,clear)=='SIDEWAYS')
    ctl=Controller();w=ctl.update(t,1,100,1,clear);check(w.state=='STABLE');check(ctl.factor(t,1,'LONG_B')[0]==1);check(ctl.factor(t,1,'SHORT_A')[0]==1);check(ctl.factor(t,1,'SHORT_B')[0]==0)
    w=ctl.update(t+dt.timedelta(hours=4),1,100,1,wide);check(w.state=='WEAKENING');check(ctl.factor(w.at,1,'LONG_B')[0]==.5)
    w=ctl.update(t+dt.timedelta(hours=8),1,100,1,wide);check(w.state=='REVERSAL_WARNING');check(ctl.factor(w.at,1,'LONG_B')[0]==0);check(ctl.factor(w.at,1,'SHORT_A')[0]==1)
    w=ctl.update(t+dt.timedelta(hours=12),1,100,1,clear);check(w.state=='REVERSAL_WARNING');w=ctl.update(t+dt.timedelta(hours=16),1,100,1,clear);check(w.state=='STABLE')
    check(ctl.factor(t+dt.timedelta(hours=21),1,'LONG_B')[0]==0);check(ctl.factor(t+dt.timedelta(hours=16),-1,'SHORT_B')[0]==0)
    w=ctl.update(t+dt.timedelta(hours=20),-1,100,1,100-(clear-100)); # reversed quantiles intentionally invalid
    check(w.state=='UNKNOWN');w=ctl.update(t+dt.timedelta(hours=24),-1,100,1,q([99.6,99.5,99.4,99.3]));check(w.state=='STABLE');check(ctl.factor(w.at,-1,'SHORT_B')[0]==1)
    try:ctl.update(w.at,-1,100,1,clear);raise AssertionError('duplicate accepted')
    except ValueError:n+=1
    hist={t-dt.timedelta(hours=j):100. for j in range(1,257)};tt,x=contexts(hist,[t],60);hist[t]=99999.;_,y=contexts(hist,[t],60);check(len(tt)==1 and np.array_equal(x,y));check(contexts({},[t],60)[1].shape==(0,256))
    # Future forecast must not be used by a candidate at an earlier time.
    check(eligibility(Warning('REVERSAL_WARNING',1,t+dt.timedelta(hours=4),'test'),t,1,'LONG_B')[0]==0)
    schedule=[dict(at=(t+dt.timedelta(hours=i*4)).isoformat(),direction=1 if i<4 else -1,price=100.,atr=1.,h1=(clear if i in (0,2,3) else strong if i==1 else q([99.6,99.5,99.4,99.3])).tolist()) for i in range(8)]
    def row(hour,strategy,regime,gross):
        at=t+dt.timedelta(hours=hour);end=at+dt.timedelta(minutes=30)
        return dict(t=at.isoformat(),exit=end.isoformat(),free=(end+dt.timedelta(minutes=1)).isoformat(),s=strategy,regime=regime,gross=gross,entry=100.,level=99.9,ci=1)
    raw=[row(0,'LONG_B',1,20),row(4,'LONG_B',1,-30),row(5,'SHORT_A',1,15),row(8,'LONG_B',1,20),row(12,'LONG_B',1,20),row(16,'SHORT_B',-1,20)]
    r=evaluate(raw,schedule);check(r['baseline']['n']==6);check(r['oracle']['n']==4);check(r['baseline_losses_removed']==1);check(r['baseline_wins_removed']==1);check(r['baseline_removed_net_bps']==-20);check(r['rejection_reasons']=={'REVERSAL_WARNING':2});check(r['new_admitted']==0)
    audit=label_audit(schedule);check(audit['confusion'].get('tp',0)==1 and audit['confusion'].get('fn',0)==1);check(audit['median_warning_lead_hours']==12)
    # Mutating future labels/forecasts cannot change earlier decisions.
    mutated=[dict(x) for x in schedule];mutated[4]['direction']=1;mutated[4]['h1']=clear.tolist()
    r2=evaluate(raw,mutated);check([x['t'] for x in r2['accepted'] if timestamp(x['t'])<t+dt.timedelta(hours=16)]==[x['t'] for x in r['accepted'] if timestamp(x['t'])<t+dt.timedelta(hours=16)])
    print(f'R88 synthetic contract tests: {n} PASS; no historical market data or actual Timestral weights loaded.')

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--selftest',action='store_true');p.add_argument('--input',help='JSON mapping instrument -> raw_candidates, observations; or schedule + h1_closes + h4_closes');p.add_argument('--model',help='local pinned ONNX path when generating forecasts');p.add_argument('--output',default='r88_report.json');args=p.parse_args()
    if args.selftest:selftest();return
    if not args.input:p.error('--input required')
    data=json.loads(Path(args.input).read_text());out={};model=None
    for symbol,r in data.items():
        obs=r.get('observations')
        if obs is None:
            if not args.model:p.error('--model required for scheduled inference')
            if model is None:model=TrendTimestralCPU(args.model)
            obs=observation_stream(r['schedule'],r['h1_closes'],r['h4_closes'],model)
        out[symbol]={'costs':{str(c):evaluate(r['raw_candidates'],obs,c) for c in (3,5,10)},'warning_audit':label_audit(obs)}
    Path(args.output).write_text(json.dumps(out,indent=2));print('WROTE',args.output)
if __name__=='__main__':main()
