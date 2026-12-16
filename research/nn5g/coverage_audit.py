"""NN.5G coverage audit of the NN.5F synthetic research fixture.
Run: python coverage_audit.py /path/to/nn5f/reliability.py
No real market data, no production authority. No-trade bounds are finite scenarios,
not calibrated confidence intervals. The oracle veto is explicitly synthetic.
"""
import importlib.util, json, sys
import numpy as np
import torch

TARGET=.95

def load(path):
    spec=importlib.util.spec_from_file_location('nn5f',path)
    m=importlib.util.module_from_spec(spec); spec.loader.exec_module(m); return m

def audit(m, model, data):
    (q,r,w,mag,y), mask, neg=data
    with torch.no_grad(): est=model(q,r)
    p,g,l=est.unbind(-1); base=(p*g-(1-p)*l-.06).numpy()
    lower=m.robust(est).numpy()
    # Favorable end of the stress envelope, with lowest declared cost.
    up=(p+.035).clamp(0,1)
    upper=(up*1.05*g-(1-up)*.95*l-.06).numpy()
    assert np.all(lower<=upper+1e-6)
    eligible=mask.any(1); ix=np.arange(len(mask)); n=len(ix)
    lo=np.where(mask,lower,-np.inf); hi=np.where(mask,upper,-np.inf)
    best=lo.argmax(1); lb=lo[ix,best]; ub=hi.max(1)
    trade=lb>0; veto=~eligible; no_trade=eligible&(ub<=0); unresolved=~(trade|veto|no_trade)
    assert (trade.astype(int)+veto+no_trade+unresolved==1).all()
    def row(active, choice):
        pay=y[ix,choice].numpy()-.10
        return dict(trades=int(active.sum()),coverage=float(active.mean()),eligible_coverage=float(active.sum()/eligible.sum()),positive=float((pay[active]>0).mean()) if active.any() else None,utility=float(np.where(active,pay,0).mean()),negative_admissions=int((active&neg).sum()))
    frontier=[]
    for t in (0,-.025,-.05,-.10,-.15,-.25,-.50,-1.,-10.):
        a=eligible&(lb>t); frontier.append(dict(threshold=t,**row(a,best)))
    nominal=np.where(mask,base,-np.inf); nb=nominal.argmax(1)
    return dict(origins=n,eligible=int(eligible.sum()),veto=int(veto.sum()),trade=int(trade.sum()),scenario_no_trade=int(no_trade.sum()),unresolved=int(unresolved.sum()),decision_coverage=float(1-unresolved.mean()),execution_ceiling=float(eligible.mean()),extra_resolutions_for_95=max(0,int(np.ceil(TARGET*n))-int((~unresolved).sum())),strict=row(trade,best),nominal=row(eligible&(nominal[ix,nb]>0),nb),frontier=frontier)

def main():
    m=load(sys.argv[1]); tr,va,te=[m.corpus(s) for s in (101,202,303)]; model=m.EmpiricalReliability(tr)
    out=dict(target=TARGET,validation=audit(m,model,va),test=audit(m,model,te)); print(json.dumps(out,indent=2))
if __name__=='__main__': main()
