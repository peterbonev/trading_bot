"""Offline R97/R122/R125/R126 plan handoff. No market data or order transport."""
from dataclasses import dataclass
from decimal import Decimal, ROUND_FLOOR, ROUND_CEILING
from pathlib import Path
import sys
import numpy as np
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from r97d.execution import Candidate, Quote, planned
from fibonacci import admit
from r122.gate import decisions
from r125.blockers import evidence
from r126.recovery import flags, restrict, STEP
SCALE=100000000
@dataclass(frozen=True)
class Forecast:
    current_origin:int
    prior_origin:int
    past:tuple
    current:object
    prior:object
def model_inputs(forecasts,at):
    out={}
    for n in (1,5):
        f=forecasts[n];step=n*60000
        if at%step or (f.current_origin,f.prior_origin)!=(at-step,at-2*step):raise ValueError('forecast availability')
        past=np.asarray(f.past,float);q=np.asarray(f.current,float);prior=np.asarray(f.prior,float)
        if past.shape!=(20,) or q.shape!=(7,21) or prior.shape!=(7,21):raise ValueError('forecast shape')
        if any(not np.isfinite(a).all() or np.any(a<=0) for a in (past,q,prior)) or any(np.any(np.diff(a,axis=1)<-1e-5) for a in (q,prior)):raise ValueError('forecast value')
        out[n]=(past,q,prior)
    return out
def rounded(x,tick,up):
    n=Decimal(str(x))*SCALE/Decimal(tick)
    return int(n.to_integral_value(rounding=ROUND_CEILING if up else ROUND_FLOOR))*tick
def prepare(candidate,technical,context,states,forecasts,history,recovery,quote,tick,cost_bps):
    """Existing R130 recovery arm: no model nomination, no risk amplification.
    Caller supplies causal strategy objects and fixture forecasts; not authenticated data."""
    try:
        at=candidate.event.at
        if admit(candidate.event,technical)!=candidate.strategy:return None,'TECHNICAL_VETO'
        if type(quote.at) is not int or not at<=quote.at<=at+60000 or not quote.fresh or quote.ambiguous or type(tick) is not int or tick<=0:return None,'QUOTE_VETO'
        if recovery.at!=at//STEP*STEP or flags(recovery):return None,'RECOVERY_VETO'
        mm=model_inputs(forecasts,at)
        if set(states)!={1,5}:return None,'MISSING_PIVOTS'
        h=np.asarray(history,float)
        if h.shape!=(256,) or not np.array_equal(h[-20:],mm[5][0]):return None,'HISTORY_MISMATCH'
        for n in (1,5):
            if states[n]['price']!=mm[n][0][-1]:return None,'PIVOT_PRICE_MISMATCH'
        d=candidate.event.direction
        model=decisions(candidate,states,mm,5)
        factor=restrict(model['both'],recovery)
        ev=evidence(h,mm[5][1][1:6],h[-1],d,candidate.event.variant)
        # Exact R130 recovery-arm blocker selection (not all experimental R125 flags).
        if not ev['valid'] or set(ev['flags'])&{'DATA_INVALID','CHOPPY','UNCONFIRMED_CORRECTION'}:return None,'MARKET_VETO'
        if factor not in (.5,1.):return None,'MODEL_OR_FIB_VETO'
        from dataclasses import replace
        ls=[]
        for g in states.values():
            if g['grid']:ls.extend(g['grid'][2]+g['grid'][3])
        plan=planned(candidate,quote,replace(context,levels=context.levels+tuple(ls)),cost_bps)
        if plan is None:return None,'GEOMETRY_VETO'
        # Outward stop / inward target rounding; recheck R97 net reward/risk.
        stop=rounded(plan.stop,tick,d<0);target=rounded(plan.target,tick,d<0)
        risk=d*(plan.entry-stop/SCALE);reward=d*(target/SCALE-plan.entry);cost=plan.entry*cost_bps/10000
        if risk<=0 or reward<=0 or (reward-cost)/(risk+cost)<(1 if candidate.event.variant=='B' else .5):return None,'ROUNDING_VETO'
        return dict(sleeve=plan.strategy,signal_ms=at,quote_ms=quote.at,stop=stop,target=target,factor_bp=int(factor*10000),horizon_minutes=plan.horizon_minutes,execution_enabled=False),'SHADOW_PLAN'
    except (ValueError,TypeError,KeyError,AttributeError,IndexError,OverflowError):return None,'INVALID_EVIDENCE'
