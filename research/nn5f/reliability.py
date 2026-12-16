"""NN.5F research control; synthetic only; no broker or HF-X authority."""
import json, time
import numpy as np
import torch
from torch import nn

torch.set_num_threads(2)
BLOCK, C, E = 16, 8, 24
COST, Z = .06, 3.2


def corpus(seed, blocks=256):
    rng=np.random.default_rng(seed); n=blocks*BLOCK
    # Regime is an observed continuous feature, constant within each block.
    regime=np.repeat((np.arange(blocks)+rng.random(blocks))/blocks,BLOCK)
    neg=rng.random(n)<.18
    p=rng.uniform(.25,.78,(n,C)); g=rng.uniform(.5,1.4,(n,C)); l=rng.uniform(.5,1.3,(n,C))
    p[neg]=rng.uniform(.02,.12,(neg.sum(),C)); g[neg]=.5; l[neg]=1.4
    # Each channel represents one of six timeframes and four strategy families.
    centers=np.linspace(.25,1,E)
    reliability=np.exp(-((regime[:,None]-centers[None,:])/.12)**2)
    # Good experts are near truth; bad experts are systematically misleading.
    good=reliability[:,None,:]; noise=rng.normal(0,.035,(n,C,E,3))
    true=np.stack([p,g,l],-1)[:,:,None,:]
    bad=np.stack([1-p,1.9-g,1.8-l],-1)[:,:,None,:]
    q=good[...,None]*true+(1-good[...,None])*bad+noise
    q[...,0]=np.clip(q[...,0],.005,.995); q[...,1:]=np.clip(q[...,1:],.1,2)
    # Null control: proposals identical; normalized weights cannot add signal.
    null=regime<.25; q[null]=np.broadcast_to(true[null],q[null].shape)
    # Synthetic oracle veto, derived from the generator negative flag; not an independently qualified HF-X authority.
    admitted=np.broadcast_to(~neg[:,None],(n,C)).copy()
    # Block-correlated magnitudes, with binary outcomes sampled independently given p.
    win=rng.random((n,C))<p
    shock=np.repeat(rng.normal(0,.07,(blocks,1)),BLOCK,axis=0)
    mag=np.maximum(.02,np.where(win,g,l)+shock+rng.normal(0,.12,(n,C)))
    y=np.where(win,mag,-mag)
    return tuple(torch.tensor(a,dtype=torch.float32) for a in (q,regime,win,mag,y)),admitted,neg


class Reliability(nn.Module):
    def __init__(self,width):
        super().__init__(); self.net=nn.Sequential(nn.Linear(1,width),nn.Tanh(),nn.Linear(width,width),nn.Tanh(),nn.Linear(width,E*3))
    def forward(self,q,r):
        w=self.net(r[:,None]).reshape(-1,1,E,3).softmax(dim=2)
        # Pool p and conditional magnitudes with the appropriate event masses.
        wp=w[...,0]*q[...,0]; wn=w[...,0]*(1-q[...,0]); p=wp.sum(2)
        wg=w[...,1]*q[...,0]; wl=w[...,2]*(1-q[...,0])
        g=(wg*q[...,1]).sum(2)/wg.sum(2).clamp_min(1e-8)
        l=(wl*q[...,2]).sum(2)/wl.sum(2).clamp_min(1e-8)
        return torch.stack([p,g,l],-1)


def baseline(q):
    p=q[...,0]; return torch.stack([p.mean(2),(p*q[...,1]).sum(2)/p.sum(2),((1-p)*q[...,2]).sum(2)/(1-p).sum(2)],-1)


class EmpiricalReliability:
    """Fixed kernel regression on historical per-channel errors; no neural weights."""
    def __init__(self,data):
        q,r,w,mag,_=data[0]; p,g,l=q.unbind(-1)
        self.grid=torch.linspace(0,1,65)
        k=torch.exp(-.5*((self.grid[:,None]-r[None,:])/.035).square())
        losses=torch.stack([(p-w[...,None]).square().mean(1),
              ((g-mag[...,None]).square()*w[...,None]).mean(1),
              ((l-mag[...,None]).square()*(1-w[...,None])).mean(1)],-1)
        risk=torch.einsum('gn,nec->gec',k,losses)/k.sum(1)[:,None,None]
        # Fixed inverse temperature, not fitted on test outcomes.
        self.logits=-risk*90
    def __call__(self,q,r):
        pos=r*64; lo=pos.floor().long().clamp(0,63); a=(pos-lo)[:,None,None]
        w=((1-a)*self.logits[lo]+a*self.logits[lo+1]).softmax(1)[:,None,:,:]
        p=w[...,0]*q[...,0]; wg=w[...,1]*q[...,0]; wl=w[...,2]*(1-q[...,0]);
        return torch.stack([p.sum(2),(wg*q[...,1]).sum(2)/wg.sum(2),(wl*q[...,2]).sum(2)/wl.sum(2)],-1)


def utility(q):
    p,g,l=q.unbind(-1); return p*g-(1-p)*l


def robust(q):
    # Worst of a finite, predefined stress scenario set (not a statistical CI).
    p,g,l=q.unbind(-1)
    return torch.stack([utility(q)-COST, (p-.035).clamp(0,1)*(.95*g)-(1-(p-.035).clamp(0,1))*1.05*l-.10]).amin(0)


def fit(data,width,seed):
    torch.manual_seed(seed); gen=torch.Generator().manual_seed(seed+500)
    q,r,win,mag,y=data[0]; m=Reliability(width); opt=torch.optim.Adam(m.parameters(),lr=.009)
    start=time.perf_counter()
    for _ in range(256):
        ix=torch.randint(len(r),(256,),generator=gen); pred=m(q[ix],r[ix]); p,g,l=pred.unbind(-1); w=win[ix]; t=mag[ix]
        loss=nn.functional.binary_cross_entropy(p,w)+((g-t).square()*w+(l-t).square()*(1-w)).mean()
        u=utility(pred); actual=y[ix]; diff=actual[:,:,None]-actual[:,None,:]; ud=u[:,:,None]-u[:,None,:]
        rank=(nn.functional.softplus(-ud*diff.sign()*3)*diff.abs()).mean()
        loss=loss+.25*rank; opt.zero_grad(); loss.backward(); opt.step()
    return m,time.perf_counter()-start


def decide(q,y,mask):
    s=robust(q).numpy(); s=np.where(mask,s,-np.inf); ix=np.arange(len(s)); c=s.argmax(1); active=s[ix,c]>0
    payoff=np.where(active,y[ix,c].numpy()-.10,0.)
    return payoff,active,c


def stats(pay,active,neg):
    return dict(utility=float(pay.mean()),coverage=float(active.mean()),positive=float((pay[active]>0).mean()) if active.any() else None,negative_accepts=int((active&neg).sum()))


def evaluate(m,data,gate=None,reference=baseline):
    (q,r,w,mag,y),mask,neg=data
    with torch.no_grad(): b=reference(q,r) if reference is not baseline else baseline(q); a=m(q,r)
    # Exact null equivalence up to floating point error; snap mathematically identical proposals.
    same=(q==q[:,:,:1,:]).all(dim=(2,3)); a=torch.where(same[...,None],b,a)
    bp,ba,bc=decide(b,y,mask); ap,aa,ac=decide(a,y,mask)
    regimes=np.minimum((r.numpy()*4).astype(int),3); rows=[]; enabled=[]; selected=bp.copy(); active=ba.copy()
    for k in range(4):
        idx=regimes==k; d=(ap[idx]-bp[idx]).reshape(-1,BLOCK).mean(1); lcb=d.mean()-Z*d.std(ddof=1)/np.sqrt(len(d))
        admit=bool(lcb>1e-6 and aa[idx].mean()>=.1 and not (aa[idx]&neg[idx]).any()) if gate is None else gate[k]
        if admit: selected[idx]=ap[idx]; active[idx]=aa[idx]
        enabled.append(admit); rows.append(dict(regime=k,blocks=len(d),delta=float(d.mean()),lcb=float(lcb),admitted=admit,baseline=stats(bp[idx],ba[idx],neg[idx]),candidate=stats(ap[idx],aa[idx],neg[idx])))
    def errors(x):
        p,g,l=x.unbind(-1); return dict(brier=float((p-w).square().mean()),gain_mae=float((g[w.bool()]-mag[w.bool()]).abs().mean()),loss_mae=float((l[~w.bool()]-mag[~w.bool()]).abs().mean()))
    return dict(regimes=rows,baseline=stats(bp,ba,neg),ungated=stats(ap,aa,neg),selected=stats(selected,active,neg),baseline_errors=errors(b),candidate_errors=errors(a)),enabled


def tests():
    x=torch.tensor([[[[.6,1.,1.]]*E]]); m=Reliability(16); r=torch.tensor([.9]); assert torch.allclose(m(x,r),baseline(x),atol=1e-6)
    assert bool((robust(baseline(x))<=utility(baseline(x))-COST+1e-7).all())
    pay,act,_=decide(baseline(x),torch.tensor([[1.]]),np.array([[False]])); assert not act.any() and pay[0]==0
    return 3


if __name__=='__main__':
    tr,va,te=[corpus(s) for s in (101,202,303)]; rows=[]; empirical=EmpiricalReliability(tr)
    ev,eg=evaluate(empirical,va); et,_=evaluate(empirical,te,eg)
    for width in (16,32,64):
        for seed in (17,29):
            model,seconds=fit(tr,width,seed); v,gate=evaluate(model,va); t,_=evaluate(model,te,gate)
            sv,sg=evaluate(model,va,reference=empirical); st,_=evaluate(model,te,sg,reference=empirical)
            rows.append(dict(empirical_validation=sv,empirical_test=st,width=width,parameters=sum(p.numel() for p in model.parameters()),seed=seed,seconds=seconds,validation=v,test=t))
    print(json.dumps(dict(empirical_validation=ev,empirical_test=et,tests=tests(),steps=256,origins_per_partition=4096,channels=E,block_size=BLOCK,runs=rows),indent=2))
