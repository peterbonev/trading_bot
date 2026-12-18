"""NN.5H: synthetic candidate expansion; never authorizes live orders.
Usage: python coverage_expansion.py ../nn5f/reliability.py
A mirror is a separate, hypothetical candidate with gross payoff -Y.
This symmetric-payoff assumption is NOT a broker execution or SL/TP model.
Original origin-wide veto is preserved in the locked-policy comparison.
The candidate-scope research policy instead uses only a pre-trade stress bound;
no generator oracle labels enter its decision. No actual HF-X authorization exists.
"""
import importlib.util, json, sys
import numpy as np
import torch

TARGET=.95
COST=.10
Z=2.576

def load(path):
    s=importlib.util.spec_from_file_location('nn5f',path)
    m=importlib.util.module_from_spec(s); s.loader.exec_module(m); return m

def mirror(q):
    p,g,l=q.unbind(-1)
    return torch.stack((1-p,l,g),-1)

def decide(m, q, y, mask):
    lo=m.robust(q).numpy()
    p,g,l=q.unbind(-1); up=(p+.035).clamp(0,1)
    hi=(up*1.05*g-(1-up)*.95*l-.06).numpy()
    assert np.isfinite(lo).all() and np.all(lo<=hi+1e-6)
    ix=np.arange(len(lo)); eligible=mask.any(1)
    lo=np.where(mask,lo,-np.inf); hi=np.where(mask,hi,-np.inf)
    choice=lo.argmax(1); active=lo[ix,choice]>0
    no_trade=eligible&(hi.max(1)<=0); veto=~eligible
    unresolved=~(active|no_trade|veto)
    assert np.all(active.astype(int)+no_trade+veto+unresolved==1)
    payoff=np.where(active,y[ix,choice]-COST,0.)
    return dict(active=active,choice=choice,payoff=payoff,unresolved=unresolved,no_trade=no_trade,veto=veto,eligible=eligible,lower=lo[ix,choice])

def summarize(d, neg, c):
    a=d['active']; p=d['payoff']; i=d['choice']; rev=i>=c
    return dict(origins=len(a),trades=int(a.sum()),execution_coverage=float(a.mean()),eligible_coverage=float(a.sum()/d['eligible'].sum()),decision_coverage=float(1-d['unresolved'].mean()),unresolved=int(d['unresolved'].sum()),no_trade=int(d['no_trade'].sum()),veto=int(d['veto'].sum()),positive=float((p[a]>0).mean()) if a.any() else None,utility=float(p.mean()),mirror_trades=int((a&rev).sum()),original_negative_origin_forward_trades=int((a&neg&~rev).sum()),original_negative_origin_mirror_trades=int((a&neg&rev).sum()))

def ci(x,block):
    b=np.asarray(x,dtype=float).reshape(-1,block).mean(1); se=b.std(ddof=1)/np.sqrt(len(b)); return dict(mean=float(b.mean()),lower=float(b.mean()-Z*se),upper=float(b.mean()+Z*se))

def run(m, model, data):
    (q,r,w,mag,y),mask,neg=data
    with torch.no_grad(): est=model(q,r)
    y=y.numpy(); n,c=y.shape
    both=torch.cat((est,mirror(est)),1); outcomes=np.concatenate((y,-y),1)
    assert torch.allclose(mirror(mirror(est)),est,atol=1e-7)
    assert torch.allclose(m.utility(mirror(est)),-m.utility(est),atol=2e-7)
    locked=decide(m,est,y,mask)
    locked_both=decide(m,both,outcomes,np.concatenate((mask,mask),1))
    forward=decide(m,est,y,np.ones_like(mask))
    expanded=decide(m,both,outcomes,np.ones((n,c*2),dtype=bool))
    assert not (locked_both['active']&~mask.any(1)).any()
    assert (expanded['active']>=forward['active']).all()
    assert (locked_both['active']>=locked['active']).all()
    assert np.all(expanded['lower'][expanded['active']]>0)
    rows={k:summarize(d,neg,c) for k,d in [('locked_baseline',locked),('locked_expanded',locked_both),('forward_no_oracle',forward),('expanded_no_oracle',expanded)]}
    for k,d in [('locked_baseline',locked),('locked_expanded',locked_both),('forward_no_oracle',forward),('expanded_no_oracle',expanded)]:
        rows[k]['coverage_ci']=ci(d['active'],m.BLOCK)
    comparisons={}
    for k,a,b in [('locked',locked,locked_both),('no_oracle',forward,expanded)]:
        comparisons[k]=dict(coverage_delta=ci(b['active'].astype(float)-a['active'],m.BLOCK),utility_delta=ci(b['payoff']-a['payoff'],m.BLOCK))
    return dict(methods=rows,paired=comparisons)

def main():
    m=load(sys.argv[1]); model=m.EmpiricalReliability(m.corpus(101))
    val=run(m,model,m.corpus(202)); test=run(m,model,m.corpus(303))
    v=val['methods']['expanded_no_oracle']; d=val['paired']['no_oracle']
    gate=v['coverage_ci']['lower']>=TARGET and d['utility_delta']['lower']>0 and v['original_negative_origin_forward_trades']==0
    out=dict(target=TARGET,confidence_z=Z,validation_admitted=bool(gate),validation=val,test=test,additional_independent_seeds={str(s):run(m,model,m.corpus(s)) for s in (404,505)},limitations=['mirror gross payoff symmetry','synthetic stress scenarios not calibrated uncertainty','no HF-X or broker admission'])
    print(json.dumps(out,indent=2))
if __name__=='__main__': main()
