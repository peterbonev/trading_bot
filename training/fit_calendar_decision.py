"""CPU binary64 calendar decision policy fitting; development artifacts only.
Inputs are frozen expert predictions plus causal execution/position context.
No acquisition, broker, replay execution, production loader or corpus admission.
"""
from dataclasses import dataclass
from hashlib import sha256
import math
import numpy as np
import torch
from torch import nn
from torch.nn import functional as F

WIDTHS = {'entry': (2840,64,32,32,16,16,11), 'position': (2848,64,32,32,16,16,6)}


def need(ok, message):
    if not ok: raise ValueError(message)


@dataclass(frozen=True)
class Fold:
    scope: str
    expert_sha256: str
    x: np.ndarray
    action: np.ndarray
    horizon: np.ndarray
    stop: np.ndarray
    target: np.ndarray
    # UTC minutes: earliest feature dependency, origin, last label dependency.
    intervals: np.ndarray


def validate(f, kind):
    n = len(f.x)
    need(type(f.scope) is str and bool(f.scope) and len(f.expert_sha256)==64 and
         all(c in '0123456789abcdef' for c in f.expert_sha256), 'scope/expert pin')
    need(n>0 and f.x.shape==(n,WIDTHS[kind][0]) and np.isfinite(f.x).all(), 'features')
    need(f.intervals.shape==(n,3) and np.issubdtype(f.intervals.dtype,np.integer) and
         (f.intervals[:,0]>0).all() and (f.intervals[:,0]<=f.intervals[:,1]).all() and
         (f.intervals[:,1]<f.intervals[:,2]).all() and
         (np.diff(f.intervals[:,1])>0).all(), 'dependency intervals/order')
    for a in (f.action,f.horizon):
        need(a.shape==(n,) and np.issubdtype(a.dtype,np.integer), 'categorical labels')
    need(((f.action>=0)&(f.action<(3 if kind=='entry' else 4))).all(), 'action range')
    for a in (f.stop,f.target):
        need(a.shape==(n,) and np.isfinite(a).all() and (a>=0).all(), 'protective labels')
    if kind=='entry':
        active=f.action!=0
        need(((f.horizon[active]>=0)&(f.horizon[active]<4)).all() and
             (f.horizon[~active]==0).all(), 'entry horizon')
        sm=tm=active
    else:
        need((f.horizon==0).all(), 'position horizon must be zero')
        sm=f.action==2; tm=(f.action==1)|(f.action==2)
    need((f.stop[sm]>0).all() and (f.stop[~sm]==0).all() and
         (f.target[tm]>0).all() and (f.target[~tm]==0).all(), 'inactive protection or missing target')
    return n


def ordered(folds, kind, expert_fit_end):
    need(type(expert_fit_end) is int and expert_fit_end>0, 'expert cutoff')
    end=expert_fit_end
    identity=(folds[0].scope,folds[0].expert_sha256)
    for f in folds:
        validate(f,kind)
        need((f.scope,f.expert_sha256)==identity, 'cross-market bank/fold')
        need(int(f.intervals[:,0].min())>end, 'stacked dependency overlap')
        end=int(f.intervals[:,2].max())
    return end


class Net(nn.Module):
    def __init__(self,widths):
        super().__init__(); self.layers=nn.ModuleList(nn.Linear(a,b,dtype=torch.float64) for a,b in zip(widths,widths[1:]))
    def forward(self,x):
        for l in self.layers[:-1]: x=F.relu(l(x))
        return self.layers[-1](x)
    def native(self):
        with torch.no_grad():
            return np.concatenate([torch.cat((l.weight,l.bias[:,None]),1).numpy().ravel() for l in self.layers]).astype('<f8')


def tensors(f):
    return (torch.tensor(f.x,dtype=torch.float64),torch.tensor(f.action,dtype=torch.long),
            torch.tensor(f.horizon,dtype=torch.long),torch.tensor(f.stop,dtype=torch.float64),
            torch.tensor(f.target,dtype=torch.float64))


def loss(model,b,kind):
    x,a,h,s,t=b; z=model(x)
    if kind=='entry':
        v=F.cross_entropy(z[:,:3],a); active=a!=0
        if active.any():
            v=v+F.cross_entropy(z[active,3:7],h[active]); sm=tm=active
        else: return v
        si,ti=7,8
    else:
        v=F.cross_entropy(z[:,:4],a); sm=a==2; tm=(a==1)|(a==2); si,ti=4,5
    if sm.any(): v=v+F.smooth_l1_loss(F.softplus(z[sm,si]),s[sm])
    if tm.any(): v=v+F.smooth_l1_loss(F.softplus(z[tm,ti]),t[tm])
    return v


def fit_policy(kind,train,calibration,*,expert_fit_end,seed,epochs=40,lr=.003):
    """Select on calibration, never optimize on it. No test fold accepted."""
    need(kind in WIDTHS and type(seed) is int and 0<=seed<2**64 and
         type(epochs) is int and 1<=epochs<=100000 and math.isfinite(lr) and lr>0,'fit settings')
    cutoff=ordered((train,calibration),kind,expert_fit_end)
    need(set(train.action)==set(range(3 if kind=='entry' else 4)), 'missing action supervision')
    tr,va=tensors(train),tensors(calibration)
    with torch.random.fork_rng(devices=[]):
        torch.manual_seed(seed); model=Net(WIDTHS[kind]); opt=torch.optim.Adam(model.parameters(),lr=lr)
        history=[];best=None
        for epoch in range(1,epochs+1):
            opt.zero_grad(); v=loss(model,tr,kind); need(bool(torch.isfinite(v)),'training loss');v.backward()
            torch.nn.utils.clip_grad_norm_(model.parameters(),10.,error_if_nonfinite=True);opt.step()
            if kind=='entry':
                # Profit probability and expected net bps are NOT hindsight labels.
                with torch.no_grad():
                    model.layers[-1].weight[9:].zero_();model.layers[-1].bias[9:].zero_()
            with torch.no_grad(): score=float(loss(model,va,kind))
            need(math.isfinite(score),'calibration loss');history.append(score)
            if best is None or score<best[0]: best=(score,epoch,{k:v.detach().clone() for k,v in model.state_dict().items()})
        model.load_state_dict(best[2]); model.eval()
    raw=model.native().tobytes();need(np.isfinite(model.native()).all(),'nonfinite weights')
    return model,dict(kind=kind,scope=train.scope,expert_sha256=train.expert_sha256,
                      fit_end=cutoff,selected_epoch=best[1],calibration_loss=best[0],history=history,
                      weights_sha256=sha256(raw).hexdigest(),economic_qualified=False,
                      production_qualified=False)


def evaluate(model,kind,fold,*,scope,expert_sha256,fit_end):
    validate(fold,kind)
    need((scope,expert_sha256)==(fold.scope,fold.expert_sha256) and
         fold.intervals[:,0].min()>fit_end,'holdout scope/overlap')
    with torch.no_grad():
        b=tensors(fold); z=model(b[0]); n=3 if kind=='entry' else 4
        return dict(action_accuracy=float((z[:,:n].argmax(1)==b[1]).double().mean()),
                    loss=float(loss(model,b,kind)),rows=len(fold.x),economic_qualified=False)
