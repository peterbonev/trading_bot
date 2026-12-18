"""NN.5E: synthetic conditional residual component, NOT predecessor D/E/F."""
import json, time
import numpy as np
import torch
from torch import nn

torch.set_num_threads(2)
BLOCK=16
COST=.05
CAP=.8
Z=2.9  # conservative normal approximation for multiple validation comparisons

def pool(p,g,l,r,groups):
    # Collapse explicitly equivalent evidence channels before weighting.
    # Exact replicas only: inconsistent equivalence claims fail closed.
    unique=[]
    for key in dict.fromkeys(groups):
        idx=[i for i,k in enumerate(groups) if k==key]
        for a in (p,g,l,r):
            if not np.all(a[...,idx]==a[...,idx[:1]]):
                raise ValueError('inconsistent equivalent evidence')
        unique.append(idx[0])
    p,g,l,r=(a[...,unique] for a in (p,g,l,r))
    if np.any(r.sum(-1)<=0): raise ValueError('no evidence')
    return (r*(p*g-(1-p)*l)).sum(-1)/r.sum(-1)

def corpus(seed, blocks):
    rng=np.random.default_rng(seed); n=blocks*BLOCK; c=8
    regime=np.repeat(np.arange(blocks)%2,BLOCK)
    negative=rng.random(n)<.18
    b=rng.uniform(-.35,.35,(n,c)); b[negative]-=1.1
    # Six timeframes, four strategy families; four causal proposal snapshots.
    h=rng.uniform(-1,1,(n,c,4,24)).astype('float32')
    r=rng.uniform(.25,1,(n,c,24))
    d=.24*h[:,:,3,:]; d-= (d*r).sum(-1,keepdims=True)/r.sum(-1,keepdims=True)
    p=.5+(b[...,None]+d)/3.2; g=np.full_like(p,1.6); l=g.copy()
    base=pool(p,g,l,r,list(range(24)))
    assert np.max(np.abs(base-b))<1e-6
    # Explicit time/strategy contradiction descriptors, derived from past proposals.
    a=h[:,:,:,0]; k=h[:,:,:,20]; q=h[:,:,:,6]
    f=np.stack([a[:,:,-1],k[:,:,-1],q[:,:,-1],a[:,:,-1]-a[:,:,0],
                k[:,:,-1]-k[:,:,0],a[:,:,-1]-k[:,:,-1],
                h[:,:,-1,:].std(-1),r.mean(-1),base,
                np.broadcast_to(regime[:,None],base.shape)],-1).astype('float32')
    # Deliberately learnable omitted interaction. Null regime has no residual signal.
    hidden=.65*np.tanh(2.5*f[...,5]*f[...,3])+.25*f[...,2]*f[...,4]
    mu=base+regime[:,None]*hidden
    y=mu+np.repeat(rng.normal(0,.12,(blocks,1)),BLOCK,axis=0)+rng.normal(0,.25,base.shape)
    return f,base,y,regime,negative

class Residual(nn.Module):
    def __init__(self,width):
        super().__init__(); self.net=nn.Sequential(nn.Linear(10,width),nn.Tanh(),nn.Linear(width,width),nn.Tanh(),nn.Linear(width,1))
    def forward(self,x): return CAP*torch.tanh(self.net(x).squeeze(-1))

def train(data,width,seed):
    torch.manual_seed(seed); gen=torch.Generator().manual_seed(seed+1000)
    f,b,y,_,_=data; x=torch.tensor(f.reshape(-1,10)); target=torch.tensor((y-b).reshape(-1),dtype=torch.float32)
    m=Residual(width); opt=torch.optim.Adam(m.parameters(),lr=.004)
    start=time.perf_counter()
    for _ in range(128):
        idx=torch.randint(len(x),(512,),generator=gen); pred=m(x[idx]); loss=(pred-target[idx]).square().mean()
        opt.zero_grad(); loss.backward(); opt.step()
    return m, time.perf_counter()-start

def evaluate(score,y,negative):
    i=score.argmax(1); ix=np.arange(len(i)); active=score[ix,i]>COST
    payoff=np.where(active,y[ix,i]-COST,0.)
    return payoff,active,dict(utility=float(payoff.mean()),coverage=float(active.mean()),positive=float((payoff[active]>0).mean()) if active.any() else None,negative_accepts=int((active&negative).sum()))

def comparison(a,b):
    delta=(b-a).reshape(-1,BLOCK).mean(1)
    return dict(delta=float(delta.mean()),lcb=float(delta.mean()-Z*delta.std(ddof=1)/np.sqrt(len(delta))),blocks=len(delta))

def assess(model,data,gate=None):
    f,b,y,regime,negative=data
    with torch.no_grad(): residual=model(torch.tensor(f)).numpy()
    rows=[]; enabled=[]
    for reg in (0,1):
        idx=regime==reg; base,_,bs=evaluate(b[idx],y[idx],negative[idx]); corr,_,cs=evaluate((b+residual)[idx],y[idx],negative[idx]); diff=comparison(base,corr)
        admit=(diff['lcb']>0 and cs['negative_accepts']==0 and cs['coverage']>=.1) if gate is None else gate[reg]
        enabled.append(bool(admit)); rows.append(dict(regime=reg,baseline=bs,correction=cs,comparison=diff,admitted=bool(admit),selected=cs if admit else bs))
    return rows,enabled

def invariant_tests():
    p=np.array([[.2,.7]]); g=np.ones_like(p); l=g.copy(); r=np.array([[.3,.8]])
    a=pool(p,g,l,r,[0,1]); args=[np.concatenate((x,x[:,:1]),axis=-1) for x in (p,g,l,r)]
    assert np.array_equal(a,pool(*args,[0,1,0]))
    args[0][0,-1]=.9
    try: pool(*args,[0,1,0])
    except ValueError: pass
    else: raise AssertionError('false equivalence accepted')
    try: pool(p,g,l,np.zeros_like(r),[0,1])
    except ValueError: pass
    else: raise AssertionError('zero evidence accepted')
    return 3

if __name__=='__main__':
    tests=invariant_tests(); train_data=corpus(100,256); val=corpus(200,256); test=corpus(300,256)
    rows=[]
    for width in (32,64,128):
        for seed in (17,29):
            m,elapsed=train(train_data,width,seed); v,gate=assess(m,val); t,_=assess(m,test,gate)
            rows.append(dict(width=width,parameters=sum(p.numel() for p in m.parameters()),seed=seed,train_seconds=elapsed,validation=v,test=t))
    result=dict(invariant_tests=tests,steps=128,batch=512,origins_per_partition=4096,block_size=BLOCK,confidence_z=Z,runs=rows)
    print(json.dumps(result,indent=2))
