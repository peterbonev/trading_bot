"""R85 research-only forecast-first admission policy. No brokerage or live execution.
Use r84_timestral5m_adapter.TimestralCPU to obtain a 2x21 forecast from completed
H1 bars. TechnicalSignal must be produced by the causal R83 event engine.
Historical evidence is closed, out-of-sample, matched hybrid strategy results;
never supply future outcomes or training trades. This module does not estimate
intrabar barrier-hit probabilities from terminal-price quantiles.
"""
from dataclasses import dataclass
from datetime import datetime
from math import floor, isfinite
from statistics import mean
from typing import Optional

@dataclass(frozen=True)
class TechnicalSignal:
    instrument: str
    decision: datetime
    regime: int                 # D1/H4 agreement, -1 or +1; 0 = HOLD
    direction: int
    event: str                  # REJECT_SEQ (A) or RETEST (B)
    structure_valid: bool
    momentum_valid: bool
    entry: float
    stop: float
    target: float
    horizon_minutes: int        # 60 or 120

@dataclass(frozen=True)
class Forecast:
    instrument: str
    decision: datetime
    quantiles: tuple             # two H1 steps, 21 quantiles each

@dataclass(frozen=True)
class SettledEvidence:
    instrument: str
    strategy: str
    exit_time: datetime
    net_r: float                 # realized P/L net of costs / planned initial risk

@dataclass(frozen=True)
class Account:
    equity: float
    free_margin: float
    aggregate_open_risk: float
    leverage: float
    quantity_step: float
    minimum_quantity: float
    minimum_round_trip_cost: float = 0.0
    max_margin_fraction: float = .50
    used_margin: float = 0.0
    # Supplied from bounded R77 state machine: 0 to .25; no auto escalation.
    allocation: float = .125
    position_already_open: bool = False

@dataclass(frozen=True)
class Decision:
    action: str
    reason: str
    strategy: Optional[str] = None
    quantity: float = 0.0
    planned_risk: float = 0.0
    margin: float = 0.0
    net_rr: float = 0.0
    forecast_move_bps: float = 0.0


def evaluate(signal: TechnicalSignal, forecast: Forecast, account: Account,
             evidence: tuple[SettledEvidence, ...], cost_bps: float = 5.,
             min_evidence: int = 12) -> Decision:
    """Strict research gate. All decisions use only information at decision time.
    PASS means paper-replay eligibility only, never authorization for live orders.
    Forecast quantiles describe terminal price, not TP/SL first-touch probabilities.
    Empirical expectancy gate uses completed hybrid trades, not quantile pseudo-P/L.
    """
    def hold(reason, strategy=None): return Decision('HOLD', reason, strategy)
    s,f,a=signal,forecast,account
    if s.decision.tzinfo is None or s.decision.utcoffset() is None:
        return hold('TIMEZONE_REQUIRED')
    if f.instrument != s.instrument or f.decision != s.decision:
        return hold('STALE_OR_MISMATCHED_FORECAST')
    if s.regime not in (-1,1) or s.direction not in (-1,1): return hold('REGIME')
    if s.horizon_minutes not in (60,120): return hold('HORIZON')
    if not all(isfinite(x) and x>0 for x in (s.entry,s.stop,s.target)): return hold('PRICE')
    if not isfinite(cost_bps) or cost_bps<0: return hold('COST')
    if len(f.quantiles)!=2 or any(len(row)!=21 or any(not isfinite(x) or x<0 for x in row) or any(x>y for x,y in zip(row,row[1:])) for row in f.quantiles):
        return hold('INVALID_FORECAST')
    q=f.quantiles[s.horizon_minutes//60-1]; movement=(q[10]/s.entry-1)*10000
    # Forecast proposes direction. Technical gate independently validates it.
    d=1 if movement>0 else -1 if movement<0 else 0
    if d==0: return hold('FLAT_FORECAST')
    continuation=d==s.regime
    strategy=('LONG' if d==1 else 'SHORT')+('_B' if continuation else '_A')
    if d!=s.direction or not s.structure_valid or not s.momentum_valid:
        return hold('STRUCTURE_OR_MOMENTUM',strategy)
    if s.event!=('RETEST' if continuation else 'REJECT_SEQ'):
        return hold('EVENT_SEQUENCE',strategy)
    risk_bps=d*(s.entry-s.stop)/s.entry*10000
    reward_bps=d*(s.target-s.entry)/s.entry*10000
    if risk_bps<=0 or reward_bps<=0: return hold('TP_SL_GEOMETRY',strategy)
    # Cost and quantization handled separately below. Never move a target to force RR.
    if abs(movement)<=cost_bps: return hold('FORECAST_BELOW_COST',strategy)
    if (reward_bps-cost_bps)/(risk_bps+cost_bps)<(1.0 if continuation else .5):
        return hold('NET_RR',strategy)
    recent=[]
    for e in evidence:
        if e.instrument!=s.instrument or e.strategy!=strategy: continue
        if e.exit_time.tzinfo is None or e.exit_time.utcoffset() is None: return hold('EVIDENCE_TIMEZONE',strategy)
        if e.exit_time>=s.decision or not isfinite(e.net_r): return hold('NONCAUSAL_EVIDENCE',strategy)
        recent.append(e)
    recent=sorted(recent,key=lambda e:e.exit_time)[-24:]
    if len(recent)<min_evidence: return hold('SHADOW_INSUFFICIENT_EVIDENCE',strategy)
    # Shrink toward zero using eight neutral pseudo-observations. Not a guarantee.
    if sum(e.net_r for e in recent)/(len(recent)+8)<=0: return hold('NEGATIVE_EXPECTANCY',strategy)
    if a.position_already_open: return hold('INSTRUMENT_BUSY',strategy)
    if not all(isfinite(x) for x in (a.equity,a.free_margin,a.aggregate_open_risk,a.leverage,a.quantity_step,a.minimum_quantity,a.minimum_round_trip_cost,a.max_margin_fraction,a.used_margin,a.allocation)):
        return hold('ACCOUNT_INVALID',strategy)
    if not (a.equity>0 and a.free_margin>=0 and a.aggregate_open_risk>=0 and a.leverage>=1 and a.quantity_step>0 and a.minimum_quantity>0 and a.minimum_round_trip_cost>=0 and 0<a.max_margin_fraction<=1 and a.used_margin>=0 and 0<=a.allocation<=.25):
        return hold('ACCOUNT_INVALID',strategy)
    budget=min(a.equity*.01*a.allocation,a.equity*.005-a.aggregate_open_risk)
    if budget<=0: return hold('RISK_BUDGET',strategy)
    available_margin=min(a.free_margin,a.equity*a.max_margin_fraction-a.used_margin,a.equity*a.allocation)
    # Conservative cost uses max(proportional, minimum commission). Price units must
    # be quote currency per quantity unit and account must share that currency.
    per_unit_risk=abs(s.entry-s.stop); per_unit_cost=s.entry*cost_bps/10000
    max_qty=max(0.,min(budget/(per_unit_risk+per_unit_cost),(budget-a.minimum_round_trip_cost)/per_unit_risk,available_margin*a.leverage/s.entry))
    qty=floor(max_qty/a.quantity_step+1e-12)*a.quantity_step
    if qty<a.minimum_quantity or qty<=0: return hold('MINIMUM_QUANTITY',strategy)
    total_cost=max(a.minimum_round_trip_cost,qty*per_unit_cost)
    planned=qty*per_unit_risk+total_cost; margin=qty*s.entry/a.leverage
    rr=(qty*abs(s.target-s.entry)-total_cost)/planned
    if planned>budget+1e-9 or margin>available_margin+1e-9 or rr<(1.0 if continuation else .5):
        return hold('ROUNDED_RISK_OR_RR',strategy)
    if qty*abs(q[10]-s.entry)<=total_cost: return hold('ROUNDED_FORECAST_COST',strategy)
    return Decision('PAPER_ELIGIBLE','ALL_GATES_PASS',strategy,qty,planned,margin,rr,abs(movement))

if __name__=='__main__':
    from datetime import timezone,timedelta
    from dataclasses import replace
    t=datetime(2026,1,1,tzinfo=timezone.utc)
    s=TechnicalSignal('XAGUSD',t,1,1,'RETEST',True,True,30,29.9,30.4,60)
    q=tuple(30.05+i*.02 for i in range(21)); f=Forecast('XAGUSD',t,(q,q))
    a=Account(200,200,0,100,1,1)
    e=tuple(SettledEvidence('XAGUSD','LONG_B',t-timedelta(days=i+1),.3) for i in range(12))
    checks=[]
    def expect(name,result,action,reason=None):
        assert result.action==action and (reason is None or result.reason==reason),(name,result)
        checks.append(name)
    good=evaluate(s,f,a,e);expect('paper pass',good,'PAPER_ELIGIBLE');assert good.planned_risk<=.25 and good.quantity==2
    expect('missing history',evaluate(s,f,a,()),'HOLD','SHADOW_INSUFFICIENT_EVIDENCE')
    expect('future leakage',evaluate(s,f,a,e+(replace(e[0],exit_time=t),)),'HOLD','NONCAUSAL_EVIDENCE')
    expect('stale forecast',evaluate(s,replace(f,decision=t-timedelta(hours=1)),a,e),'HOLD','STALE_OR_MISMATCHED_FORECAST')
    expect('structure',evaluate(replace(s,structure_valid=False),f,a,e),'HOLD','STRUCTURE_OR_MOMENTUM')
    expect('wrong event',evaluate(replace(s,event='BREAK'),f,a,e),'HOLD','EVENT_SEQUENCE')
    expect('reversed stop',evaluate(replace(s,stop=30.1),f,a,e),'HOLD','TP_SL_GEOMETRY')
    expect('negative history',evaluate(s,f,a,tuple(replace(x,net_r=-.3) for x in e)),'HOLD','NEGATIVE_EXPECTANCY')
    expect('minimum lot',evaluate(s,f,replace(a,minimum_quantity=50,quantity_step=50),e),'HOLD','MINIMUM_QUANTITY')
    expect('suspended',evaluate(s,f,replace(a,allocation=0),e),'HOLD','RISK_BUDGET')
    expect('busy',evaluate(s,f,replace(a,position_already_open=True),e),'HOLD','INSTRUMENT_BUSY')
    expect('minimum commission',evaluate(s,f,replace(a,minimum_round_trip_cost=1),e),'HOLD','MINIMUM_QUANTITY')
    expect('malformed forecast',evaluate(s,replace(f,quantiles=(q[::-1],q)),a,e),'HOLD','INVALID_FORECAST')
    print(f'R85: {len(checks)}/{len(checks)} synthetic policy checks PASS; no market replay or brokerage execution')
    print(good)
