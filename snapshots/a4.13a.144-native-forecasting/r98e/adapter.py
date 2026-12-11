"""R97D proposal/geometry adapter for R98E; upstream review remains required."""
from r98e.engine import Signal,Plan,replay
from r98d.sequence import batches


def compare(proposals,contexts,event_factory,factor_factory,spec,identity,scale,age,paired,cost=5.):
    from r97d.execution import Candidate, Quote, planned
    ordered=sorted(proposals,key=lambda x:(x[0].at,x[1],x[0].ratio,x[0].direction))
    signals=[Signal(i,e.at,s,e.level,Candidate(e,s,f)) for i,(e,s,f) in enumerate(ordered)]
    contexts=list(contexts);by_at={c.at:c for c in contexts}
    if len(by_at)!=len(contexts):raise ValueError('duplicate contexts')
    def planner(s,t,bid,ask):
        c=by_at.get(s.at)
        if c is None:return None
        q=Quote(t,(float(bid),),(float(ask),),True,False,float(bid),float(ask))
        p=planned(s.payload,q,c,cost)
        return None if p is None else Plan(p.stop,p.target,p.horizon_minutes*60000)
    results={}
    for arm in ('technical','availability_control','oracle'):
        factors={s.ci:factor_factory(s,arm) if arm!='technical' else 1 for s in signals}
        results[arm]=replay(signals,factors,contexts,batches(event_factory(),paired),spec,identity,scale,age,planner)
    return dict(decision='HOLD' if any(r['decision']=='HOLD' for r in results.values()) else 'ACCOUNT_RESEARCH_ONLY' if any(r['settled'] for r in results.values()) else 'NO_FEASIBLE_TRADES',qualification='HOLD',live_trading_authorized=False,arms=results)
