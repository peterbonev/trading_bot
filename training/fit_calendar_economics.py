"""Fit only the entry policy's two economic heads from frozen-policy outcomes.
Caller must independently certify the exact native proposal and replay receipts.
No market acquisition, trading, or production qualification.
"""
from copy import deepcopy
from dataclasses import dataclass
from hashlib import sha256
import math
import numpy as np
import torch
from torch import nn
from torch.nn import functional as F
from fit_calendar_decision import WIDTHS, need


def pin(s):
    return type(s) is str and len(s)==64 and all(c in '0123456789abcdef' for c in s)


@dataclass(frozen=True)
class Outcomes:
    scope: str
    policy_sha256: str
    cost_sha256: str
    x: np.ndarray
    action: np.ndarray
    net_bps: np.ndarray
    intervals: np.ndarray
    receipt_sha256: tuple


def frozen_features(model, f, policy, end):
    n=len(f.x)
    need(f.scope==policy['scope'] and f.policy_sha256==policy['weights_sha256'] and pin(f.cost_sha256), 'outcome scope')
    need(n>0 and f.x.shape==(n,WIDTHS['entry'][0]) and np.isfinite(f.x).all(),'outcome features')
    need(f.action.shape==f.net_bps.shape==(n,) and np.issubdtype(f.action.dtype,np.integer) and
         ((f.action==1)|(f.action==2)).all() and np.isfinite(f.net_bps).all(),'directional settled outcomes')
    i=f.intervals
    need(i.shape==(n,3) and np.issubdtype(i.dtype,np.integer) and (i[:,0]>end).all() and
         (i[:,0]<=i[:,1]).all() and (i[:,1]<i[:,2]).all() and (np.diff(i[:,1])>0).all(),'outcome chronology')
    need(len(f.receipt_sha256)==n and all(pin(s) for s in f.receipt_sha256) and
         len(set(f.receipt_sha256))==n,'unique replay receipt pins')
    with torch.no_grad():
        x=torch.tensor(f.x,dtype=torch.float64)
        z=model(x)[:,:3]; a=torch.zeros(n,dtype=torch.long)
        a[(z[:,1]>z[:,0])&(z[:,1]>z[:,2])]=1
        a[(z[:,2]>z[:,0])&(z[:,2]>z[:,1])]=2
        need(np.array_equal(a.numpy(),f.action),'outcome action differs from frozen policy')
        for layer in model.layers[:-1]: x=F.relu(layer(x))
    need(bool(torch.isfinite(x).all()),'nonfinite frozen features')
    return x,torch.tensor(f.net_bps,dtype=torch.float64)


def fit_economics(model,policy,train,calibration,*,epochs=200,lr=.01):
    need(policy['kind']=='entry' and policy['economic_qualified'] is False and
         sha256(model.native().tobytes()).hexdigest()==policy['weights_sha256'],'frozen entry policy pin')
    need(type(epochs) is int and 1<=epochs<=100000 and math.isfinite(lr) and lr>0,'fit settings')
    need(train.cost_sha256==calibration.cost_sha256 and not set(train.receipt_sha256).intersection(calibration.receipt_sha256),'cost/receipt overlap')
    need(not torch.count_nonzero(model.layers[-1].weight[9:]).item() and not torch.count_nonzero(model.layers[-1].bias[9:]).item(),'economic heads already populated')
    x,y=frozen_features(model,train,policy,policy['fit_end'])
    vx,vy=frozen_features(model,calibration,policy,int(train.intervals[:,2].max()))
    need(bool((y>0).any() and (y<=0).any()),'both profitable and nonprofitable outcomes required')
    scale=y.square().mean().sqrt().clamp_min(1.)
    # No random initialization or modification of the policy trunk/action heads.
    with torch.random.fork_rng(devices=[]):
        head=nn.Linear(16,2,dtype=torch.float64)
        with torch.no_grad(): head.weight.zero_();head.bias.zero_()
        opt=torch.optim.Adam(head.parameters(),lr=lr);best=None;history=[]
        def objective(xx,yy):
            z=head(xx)
            return F.binary_cross_entropy_with_logits(z[:,0],(yy>0).double())+F.smooth_l1_loss(z[:,1]/scale,yy/scale)
        for epoch in range(1,epochs+1):
            opt.zero_grad();v=objective(x,y);need(bool(torch.isfinite(v)),'economic loss');v.backward()
            torch.nn.utils.clip_grad_norm_(head.parameters(),10.,error_if_nonfinite=True);opt.step()
            with torch.no_grad():score=float(objective(vx,vy))
            need(math.isfinite(score),'economic calibration loss');history.append(score)
            if best is None or score<best[0]:best=(score,epoch,{k:t.detach().clone() for k,t in head.state_dict().items()})
        head.load_state_dict(best[2])
    out=deepcopy(model)
    with torch.no_grad():
        out.layers[-1].weight[9:].copy_(head.weight);out.layers[-1].bias[9:].copy_(head.bias)
        z=head(vx); brier=float((z[:,0].sigmoid()-(vy>0).double()).square().mean())
        mae=float((z[:,1]-vy).abs().mean())
    return out,dict(schema='TBCALENDARECONOMICS01',scope=policy['scope'],policy_sha256=policy['weights_sha256'],
        cost_sha256=train.cost_sha256,fit_end=int(calibration.intervals[:,2].max()),selected_epoch=best[1],
        weights_sha256=sha256(out.native().tobytes()).hexdigest(),history=history,brier=brier,net_bps_mae=mae,
        economic_qualified=False,production_qualified=False)
