"""R164 offline quantity-grid and fee-floor sensitivity. No broker authority."""
from dataclasses import dataclass, replace
from r161.hedge import Policy, S, SLIP, STRESS, FEE, ceiling, require
from r162.compare import physical
from r163.progressive import BPS, replay, adapt

@dataclass(frozen=True)
class Rules:
    minimum: int
    step: int
    fee_floor: int = 0  # USD fixed-point minimum fee per transaction

    def __post_init__(self):
        require(type(self.minimum) is int and type(self.step) is int and
                1 <= self.step <= self.minimum <= 5000 and self.minimum % self.step == 0 and
                type(self.fee_floor) is int and 0 <= self.fee_floor <= S, 'GRID')

    def valid(self, qty):
        return type(qty) is int and (qty == 0 or self.minimum <= abs(qty) <= 5000 and qty % self.step == 0)

    def fee(self, qty):
        return max(self.fee_floor, ceiling(abs(qty)*FEE,1000)) if qty else 0

    def transition(self, cash, old, new, q):
        a=old[0]-old[1]; b=new[0]-new[1]; delta=b-a
        require(old==physical(a) and new==physical(b) and self.valid(a) and self.valid(b) and self.valid(delta),'QUANTITY_GRID')
        price=q.ask+SLIP if delta>0 else q.bid-SLIP
        return cash-delta*price-self.fee(delta),abs(delta)

    def liquid(self,cash,legs,q):
        return self.transition(cash,legs,(0,0),q)[0]

    def capacity(self,cash,net,q,p,base,direction,cap):
        require(direction in (-1,1) and (net==0 or net*direction>0) and self.valid(net) and 0<=cap<=5000,'CAPACITY')
        if q.ask-q.bid>p.spread_cap:return 0
        # Any same-direction resize cannot improve liquidation equity at the same quote.
        # Proportional commission with a floor is subadditive. Stress loss >= qty*STRESS+base-current_mark.
        mark=self.liquid(cash,physical(net),q)
        upper=min(cap,p.gross_cap//q.ask,max(0,(p.risk+mark-base)//STRESS))
        for qty in range(upper//self.step*self.step,self.minimum-1,-self.step):
            target=direction*qty
            if not self.valid(target-net):continue
            trial,_=self.transition(cash,physical(net),physical(target),q)
            eq=self.liquid(trial,physical(target),q)
            loss=max(0,base-eq+qty*STRESS)
            margin=ceiling(qty*q.ask,p.leverage)
            if loss<=p.risk and margin+p.reserve+loss<=eq:return qty
        return 0

    def allocate(self,cash,net,q,p,base,direction,reference,tier):
        full=self.capacity(cash,net,q,p,base,direction,reference)
        cap=full*BPS[tier]//10000//self.step*self.step
        return self.capacity(cash,net,q,replace(p,risk=p.risk*BPS[tier]//10000),base,direction,cap)


def benchmark():
    from r162.compare import random_paths
    configs=[(1000,1000,0),(1000,1,0),(100,100,0),(1,1,0),(100,100,1_000_000),(1,1,1_000_000)]
    paths=[list(adapt(p)) for p in random_paths()]
    result=[]
    for lev in (30,100):
        for minimum,step,floor in configs:
            rules=Rules(minimum,step,floor);policy=Policy(leverage=lev)
            for gate in (False,True):
                runs=[replay(path,policy=policy,forecast_gate=gate,rules=rules) for path in paths]
                vals=[r['pnl'] for r in runs if r['pnl'] is not None]
                result.append(dict(leverage=lev,minimum=minimum,step=step,fee_floor=floor,forecast_gate=gate,
                    paths=len(runs),traded=sum(bool(r['turnover']) for r in runs),unresolved=len(runs)-len(vals),
                    wins=sum(x>0 for x in vals),losses=sum(x<0 for x in vals),pnl=sum(vals),fees=sum(r['fees'] for r in runs),
                    worst=min(vals),max_drawdown=max(r['max_drawdown'] for r in runs),max_margin=max(r['max_margin'] for r in runs)))
    return dict(kind='R164_GRID_SENSITIVITY1',seed=162,results=result,data_qualified=False,forecast_qualified=False,execution_enabled=False)

if __name__=='__main__':
    import json
    print(json.dumps(benchmark(),indent=2,sort_keys=True))
