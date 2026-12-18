"""CPU binary64 offline trainer. Development weights only; no live activation."""
from dataclasses import dataclass
import math
import struct
import numpy as np
import torch
from torch import nn
from torch.nn import functional as F
from causal_corpus import fit_normalizer, normalize, require, floats, words, _reference, _outcome, REF_BYTES, OUT_BYTES
from joint_argmax import HORIZONS

EXPERT = (2562,64,32,32,16,16,16)
CONSULTANT = (2822,64,32,32,16,16,11)
ADAPTIVE = (2844,64,32,16,3)


def tensor(a):
    return torch.as_tensor(np.asarray(a).copy(),dtype=torch.float64)


class Net(nn.Module):
    def __init__(self,widths):
        super().__init__()
        self.layers=nn.ModuleList(nn.Linear(a,b,dtype=torch.float64) for a,b in zip(widths,widths[1:]))
    def hidden(self,x):
        for l in self.layers[:-1]:x=F.relu(l(x))
        return x
    def forward(self,x):return self.layers[-1](self.hidden(x))
    def native(self):
        return np.concatenate([torch.cat((l.weight,l.bias[:,None]),1).detach().numpy().ravel() for l in self.layers])


def transform(z,method):
    """Same transforms as native math_experts.c, before origin availability masking."""
    v=z.reshape(-1,4,4)
    if method==0:return torch.cat((v[:,:,:3].softmax(-1),v[:,:,3:]),-1)
    if method==1:return torch.cat((v[:,:,:3],v[:,:,3:].sigmoid()),-1)
    if method==2:return torch.cat((v[:,:,:3].softmax(-1),F.softplus(v[:,:,3:])),-1)
    if method==3:return torch.cat((v[:,:,:3].sigmoid(),v[:,:,3:]),-1)
    if method==4:return v.softmax(-1)
    if method in (5,6):return torch.cat((v[:,:,:3].softmax(-1),v[:,:,3:].sigmoid()),-1)
    if method==7:
        a,b=F.softplus(v[:,:,:1]),F.softplus(v[:,:,1:2]);p=v[:,:,2:3].sigmoid()
        return torch.cat((a,b,p*a-(1-p)*b,v[:,:,3:].sigmoid()),-1)
    raise ValueError('method')


def expert_loss(z,y,mask,method,scale):
    z=z.reshape(-1,4,4); y=y.reshape_as(z); mask=mask.reshape_as(z); pred=transform(z,method)
    # Each categorical group is trained as one simplex; partial masks invalid.
    group=4 if method==4 else 3 if method in (0,2,5,6) else 0
    parts=[]
    if group:
        m=mask[:,:,:group]
        require(bool((m==m[:,:,:1]).all()),'partial simplex mask')
        active=m[:,:,0]
        if active.any():
            target=y[:,:,:group][active]
            require(bool((target>=0).all() and torch.allclose(target.sum(-1),torch.ones_like(target[:,0]))),'simplex target')
            parts.append(-(target*F.log_softmax(z[:,:,:group][active],-1)).sum(-1).mean())
    binary={1:(3,),3:(0,1,2),7:(3,)}.get(method,())
    for i in range(group,4):
        m=mask[:,:,i]
        if not m.any():continue
        t=y[:,:,i][m]
        if i in binary:
            require(bool(((t>=0)&(t<=1)).all()),'binary target')
            parts.append(F.binary_cross_entropy_with_logits(z[:,:,i][m],t))
        else:
            err=((pred[:,:,i]-y[:,:,i])/scale.reshape(4,4)[:,i])[m]
            parts.append(err.square().mean())
    return torch.stack(parts).mean() if parts else z.sum()*0


def check_rows(rows,fold):
    require(len(rows)>0,'empty fold')
    ids=set()
    for r in rows:
        c=r['capture']; require(r['fold']==fold and c.id not in ids and 0<r['info_start_ms']<=c.now<=r['target_end_ms'],'fold/duplicate/interval')
        ids.add(c.id)
    return max(r['target_end_ms'] for r in rows),min(r['info_start_ms'] for r in rows)


def optimize(params,loss,epochs,lr):
    require(type(epochs) is int and epochs>0 and math.isfinite(lr) and lr>0,'optimizer settings')
    opt=torch.optim.Adam(params,lr=lr); hist=[]
    for i in range(epochs+1):
        opt.zero_grad(); v=loss();require(bool(torch.isfinite(v)),'nonfinite loss');hist.append(float(v.detach()))
        if i<epochs:v.backward();torch.nn.utils.clip_grad_norm_([p for g in opt.param_groups for p in g['params']],10.,error_if_nonfinite=True);opt.step()
    return hist


@dataclass
class Bank:
    mean: np.ndarray
    scale: np.ndarray
    models: list
    fit_end: int
    generation: int
    required: tuple
    history: list
    ids: frozenset


def fit_bank(rows,*,generation,epochs=20,lr=.003):
    end,_=check_rows(rows,0);require(type(generation) is int and generation>0,'generation')
    mean,scale=fit_normalizer([r['capture'].ratios for r in rows]);x=tensor([normalize(r['capture'].ratios,mean,scale) for r in rows])
    # Fit cutoff conservatively includes all target observations, in UTC minutes.
    models=[];hist=[];a=tensor([r['arima'].forecast_bps for r in rows]);ascl=a.abs().mean(0).clamp_min(1.)
    for i in range(8):
        y=tensor([r['expert_y'][i] for r in rows]);m=torch.as_tensor(np.stack([r['expert_mask'][i] for r in rows]),dtype=torch.bool)
        require(y.shape==m.shape==(len(rows),16) and bool(torch.isfinite(y).all()) and bool(m.any()),'expert labels')
        s=torch.sqrt((y.square()*m).sum(0)/m.sum(0).clamp_min(1)).clamp_min(1.)
        net=Net(EXPERT);aux=nn.Linear(16,4,dtype=torch.float64) if i==0 else None
        def loss():
            h=net.hidden(x);v=expert_loss(net.layers[-1](h),y,m,i,s)
            if aux is not None:v=v+.1*((aux(h)-a)/ascl).square().mean()
            return v
        hist.append(optimize(list(net.parameters())+(list(aux.parameters()) if aux is not None else []),loss,epochs,lr));models.append(net.eval())
    # Only age required by this research baseline. All actual masks retained.
    return Bank(mean,scale,models,(end+59999)//60000,generation,(1,)*6,hist,frozenset(r['capture'].id for r in rows))


def context(c):
    w=c.words;bid,ask,_,distance,fee,slip=floats(w[26:32]);scale=(bid+(ask-bid)*.5)*c.ratios.values[4,2]
    require(c.ratios.valid[4,2] and math.isfinite(scale) and scale>0,'execution scale')
    return np.array([(ask-bid)/scale,(fee+slip)/10000,distance/scale,min(1.,(int(w[24])-c.now)/3600000)])


def bank_input(bank,c):
    require(bank.fit_end<c.ratios.origin,'expert fit cutoff')
    x=normalize(c.ratios,bank.mean,bank.scale);m=np.ones((8,16),bool)
    m[3]=np.tile(c.ratios.valid[4,[16,17,20,16]],4)
    with torch.no_grad():v=np.stack([transform(net(tensor(x)[None,:]),i).numpy().ravel() for i,net in enumerate(bank.models)])
    v=np.where(m,v,0.);return np.concatenate((x,v.ravel(),m.ravel().astype(float),context(c))),v,m


def joint_label(r):
    j=r['joint'];c=r['capture']
    if not j.action:return 0,0,0.,0.
    idx=j.index;require(idx is not None and j.eligible[idx] and j.gains[idx]>0,'argmax label')
    bid,ask=floats(c.words[26:28]);entry=ask if j.action==1 else bid;scale=(bid+(ask-bid)*.5)*c.ratios.values[4,2]
    return j.action,idx[1],abs(entry-j.stop[idx])/scale,abs(j.target[idx]-entry)/scale


@dataclass
class Consultant:
    model: Net
    fit_end: int
    history: list
    ids: frozenset


def fit_consultant(bank,rows,*,epochs=20,lr=.003):
    end,start=check_rows(rows,1);require(start>bank.fit_end*60000 and not bank.ids.intersection(r['capture'].id for r in rows),'stacked training overlap')
    x=tensor([bank_input(bank,r['capture'])[0] for r in rows]);labels=np.array([joint_label(r) for r in rows]);a=torch.tensor(labels[:,0],dtype=torch.long);h=torch.tensor(labels[:,1],dtype=torch.long);g=tensor(labels[:,2:]);active=a!=0
    net=Net(CONSULTANT)
    def loss():
        z=net(x);v=F.cross_entropy(z[:,:3],a)
        if active.any():v=v+F.cross_entropy(z[active,3:7],h[active])+(F.softplus(z[active,7:9])-g[active]).square().mean()
        return v
    hist=optimize(net.parameters(),loss,epochs,lr)
    # Hindsight argmax cannot supervise calibrated economic predictions. Disable
    # both heads until a later independently attributed frozen-policy fit.
    with torch.no_grad():net.layers[-1].weight[9:].zero_();net.layers[-1].bias[9:].zero_()
    return Consultant(net.eval(),(end+59999)//60000,hist,frozenset(r['capture'].id for r in rows))


def adaptive_row(bank,c,ref,out):
    """Historical same-pass trace, NOT recomputed predictions; labels separate."""
    w=c.words;require(w[42]==2 and w[41] and w[195] in (1,2),'no completed directional proposal')
    x=normalize(c.ratios,bank.mean,bank.scale);require(bank.fit_end<c.ratios.origin,'adaptive normalization cutoff')
    v=floats(w[51:179]);m=np.array([(int(k)>>i)&1 for k in w[43:51] for i in range(16)])
    # Five HF-X features, raw logits, six proposal features; no identifiers,
    # teacher or future outcomes in input. Historical generation audit external.
    hf=[float(w[14]==1),float(w[14]==2),floats(w[21:22])[0],math.log1p(int(w[18])),floats(w[22:23])[0]]
    pv=floats(w[198:206]);extra=[float(w[195]==1),float(w[195]==2),float(w[196])/60,pv[3],pv[4],pv[5]]
    x=np.concatenate((x,v,m,context(c),floats(w[179:190]),hf,extra));require(x.shape==(ADAPTIVE[0],) and np.isfinite(x).all(),'adaptive inputs')
    y=np.zeros(3);mask=np.zeros(3,bool);end=c.now
    if ref is not None:
        _reference(ref,c);r=words(ref,b'TBADREF1',REF_BYTES)
        if r[7]:y[0]=float(r[7]==2);mask[0]=True
    if out is not None:
        _outcome(out,c);o=words(out,b'TBADOUT1',OUT_BYTES);end=max(end,int(o[4]))
        if o[16] and o[18] and not o[19] and floats(o[10:11])[0]==pv[0]:
            y[1]=float(o[17]);y[2]=floats(o[20:21])[0];mask[1:]=True
    return x,y,mask,end


def fit_adaptive(bank,consultant,rows,*,epochs=20,lr=.003):
    _,start=check_rows(rows,2);require(start>consultant.fit_end*60000 and not (bank.ids|consultant.ids).intersection(r['capture'].id for r in rows),'adaptive training overlap')
    a=[adaptive_row(bank,r['capture'],r.get('reference'),r.get('outcome')) for r in rows]
    require(all(v[3]<=r['target_end_ms'] for v,r in zip(a,rows)),'outcome outside fold interval')
    x=tensor([v[0] for v in a]);y=tensor([v[1] for v in a]);m=torch.as_tensor(np.stack([v[2] for v in a]),dtype=torch.bool);require(bool(m.any()),'no adaptive labels')
    s=y[:,2][m[:,2]].square().mean().sqrt().clamp_min(1.) if m[:,2].any() else 1.
    net=Net(ADAPTIVE)
    def loss():
        z=net(x);parts=[]
        for i in (0,1):
            if m[:,i].any():parts.append(F.binary_cross_entropy_with_logits(z[:,i][m[:,i]],y[:,i][m[:,i]]))
        if m[:,2].any():parts.append(((z[:,2]-y[:,2])[m[:,2]]/s).square().mean())
        return torch.stack(parts).mean()
    return net,optimize(net.parameters(),loss,epochs,lr),m.sum(0).numpy()


def export_dev(path,bank,consultant):
    """Training fixture only. Distinct magic, no signature or production loader."""
    require(consultant.fit_end>=bank.fit_end and len(bank.models)==8,'export metadata')
    require(not torch.count_nonzero(consultant.model.layers[-1].weight[9:]).item() and not torch.count_nonzero(consultant.model.layers[-1].bias[9:]).item(),'unqualified economic heads must stay disabled')
    arrays=[bank.mean,bank.scale,*[m.native() for m in bank.models],consultant.model.native()]
    require([len(a) for a in arrays]==[2232,2232]+[168240]*8+[184795] and all(np.isfinite(a).all() for a in arrays),'export weights')
    with open(path,'xb') as f:
        f.write(struct.pack('<8s4Q6Q',b'TBDEVME1',bank.generation,bank.fit_end,consultant.fit_end,0,*bank.required))
        for a in arrays:f.write(np.asarray(a,dtype='<f8').tobytes())
