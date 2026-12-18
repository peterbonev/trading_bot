"""Independently admitted venue-specific calendar ABI-2 expert training.

No market acquisition or live activation. Only the eight mathematical experts
and their train-only normalizer are fitted. This is intentionally NOT a full
TBVENUEBANK01: entry, position, aggregator and routing objectives need their
own native causal labels and reviewed stacked-training integration.
"""
import argparse
from dataclasses import asdict
import hashlib
import json
import math
from pathlib import Path
import struct
import numpy as np
import torch
from torch import nn
from calendar_corpus import decode, WIRE_BYTES
from calendar_experts import NUMERIC, INPUT, BASE_NUMERIC, _prepare_packet
from calendar_expert_labels import OBJECTIVE
import calendar_expert_labels
from fit_method_bank import Net, expert_loss, tensor
from venue_training import Scope, seed_for, pin
from venue_admission import verify, read, file_digest

WIDTHS=(INPUT,64,32,32,16,16,16)
WEIGHTS=169392
REQUIRED=(1,)*6
ARCHITECTURE=dict(schema='TBCALENDAREXPERTARCH01',abi=2,numeric=NUMERIC,input=INPUT,
                  widths=list(WIDTHS),experts=8,weights_per_expert=WEIGHTS)


def need(ok,message):
    if not ok:raise ValueError(message)


def raw_numeric(p):
    _,dep,run,_,_,reopened,closed,jump=p.calendar[:8]
    cal=(p.origin-dep,run,int(bool(reopened)),p.origin-reopened if reopened else 0,
         closed,jump)+p.calendar[8:]
    bits=tuple((m>>i)&1 for m in p.masks for i in range(55))
    valid=bits+(1,)*1902+tuple(int(bool(reopened)) if 3<=i<=5 else 1 for i in range(18))
    return np.asarray(p.ratios+p.trailing+cal,dtype=np.float64),np.asarray(valid,dtype=bool)


def fit_normalizer(packets):
    need(bool(packets),'no training packets')
    raw,mask=map(np.stack,zip(*(raw_numeric(p) for p in packets)))
    count=mask.sum(0)
    mean=(np.where(mask,raw,0.).sum(0)/np.maximum(count,1))
    scale=np.sqrt(np.where(mask,(raw-mean)**2,0.).sum(0)/np.maximum(count,1))
    scale=np.where(scale<1e-12,1.,scale)
    mean[BASE_NUMERIC+2]=0.;scale[BASE_NUMERIC+2]=1.
    need(mean.shape==scale.shape==(NUMERIC,) and np.isfinite(mean).all() and
         np.isfinite(scale).all() and (scale>0).all(),'finite train normalizer')
    return mean,scale


def decode_targets(target):
    need(type(target) is dict and set(target)=={'expert_y','expert_mask','arima_forecast_bps'},'expert target schema')
    mask=np.asarray(target['expert_mask'])
    y=np.asarray(target['expert_y'],dtype=np.float64)
    ar=np.asarray(target['arima_forecast_bps'],dtype=np.float64)
    need(y.shape==mask.shape==(8,16) and mask.dtype==np.bool_ and ar.shape==(4,) and
         np.isfinite(y).all() and np.isfinite(ar).all() and (y[~mask]==0).all(),'expert target shape/mask')
    return y,mask,ar


def datasets(rows,scope,split):
    need(rows and split in ('train','calibration'),'expert dataset roster')
    packets=[];targets=[]
    for ds in rows:
        need(file_digest(ds.features)==ds.features_sha256 and file_digest(ds.labels)==ds.labels_sha256,
             'admitted dataset changed')
        label=json.loads(ds.labels.read_bytes())
        need(label['schema']=='TBLABELS01' and label['split']==split and
             label['symbol']==ds.symbol and label['objective_sha256']==scope.objective_sha256 and
             label['cost_sha256']==scope.cost_sha256 and label['features_sha256']==ds.features_sha256,
             'expert label scope')
        previous=0
        with ds.features.open('rb') as f:
            for x in label['rows']:
                wire=f.read(WIRE_BYTES);p=decode(wire)
                need(hashlib.sha256(wire).hexdigest()==x['packet_sha256'] and
                     previous<p.origin==x['decision'] and x['label_end']==p.origin+60 and
                     (x['label_end']<=scope.train_end if split=='train' else
                      scope.train_end<=p.calendar[1]<p.origin<x['label_end']<=scope.calibration_end),
                     'expert chronology/feature binding')
                packets.append(p);targets.append(decode_targets(x['target']));previous=p.origin
            need(not f.read(1),'extra expert feature bytes')
        need(file_digest(ds.features)==ds.features_sha256 and file_digest(ds.labels)==ds.labels_sha256,
             'dataset changed during read')
    need(packets,'empty expert dataset')
    return packets,tuple(map(np.stack,zip(*targets)))


def prepared(packets,mean,scale):
    return tensor([_prepare_packet(p,mean,scale,REQUIRED) for p in packets])


def pack_bank(scope,mean,scale,models):
    arrays=[mean,scale,*[m.native() for m in models]]
    need([len(a) for a in arrays]==[NUMERIC,NUMERIC]+[WEIGHTS]*8 and
         all(np.isfinite(a).all() for a in arrays),'expert ABI2 weight layout')
    header=struct.pack('<8s6Q6Q',b'TBDEVME2',scope.generation,scope.train_end,
         scope.calibration_end,NUMERIC,INPUT,WEIGHTS,*REQUIRED)
    return header+b''.join(np.asarray(a,dtype='<f8').tobytes() for a in arrays)


def admit_all(scopes,root,admissions,master_seed,cycles,lr):
    scopes=tuple(scopes);root=Path(root)
    need(type(cycles) is int and 1<=cycles<=100000 and math.isfinite(lr) and lr>0,'fit settings')
    need(scopes and all(isinstance(s,Scope) for s in scopes) and
         set(admissions)=={s.identity for s in scopes} and
         len({s.architecture_sha256 for s in scopes})==1,'expert campaign scope')
    for key in ('key','source_id','corpus_set_sha256','train_sha256','calibration_sha256'):
        need(len({getattr(s,key) for s in scopes})==len(scopes),'duplicate market-maker scope')
    seeds=[seed_for(s,master_seed) for s in scopes]
    need(len(set(seeds))==len(seeds),'seed collision')
    approved={};entities=set();upstreams=set();streams=set()
    for s,seed in zip(scopes,seeds):
        path,expected=admissions[s.identity];path=Path(path).resolve()
        a=verify(s,path,expected)
        raw=path.read_bytes();need(hashlib.sha256(raw).hexdigest()==expected,'approval changed')
        manifest=json.loads(raw)
        need(read(path.parent,manifest['architecture'],json_file=True)==ARCHITECTURE and
             read(path.parent,manifest['objective'],json_file=True)==OBJECTIVE and
             manifest['identity']['label_generator_sha256']==file_digest(Path(calendar_expert_labels.__file__)),
             'reviewed calendar expert objective/generator required')
        need(a.entity_id not in entities and a.upstream_id not in upstreams and not streams.intersection(a.streams),
             'non-independent market-maker')
        entities.add(a.entity_id);upstreams.add(a.upstream_id);streams.update(a.streams)
        target=root.joinpath(*s.key,str(s.generation))
        need(not target.exists(),'expert generation exists')
        # Validate all admitted train/calibration label schemas before any fitting.
        for split,ds in (('train',a.train),('calibration',a.calibration)):
            _,(_,m,_)=datasets(ds,s,split)
            need(m.any(axis=(0,2)).all(),'missing expert supervision')
        approved[s.identity]=(a,target,seed)
    return approved


def _fit_one(scope,admission,target,seed,cycles,lr):
    tr,(y,m,ar)=datasets(admission.train,scope,'train')
    va,(vy,vm,va_ar)=datasets(admission.calibration,scope,'calibration')
    need(max(p.origin for p in tr)<min(p.origin for p in va),'chronological training')
    mean,scale=fit_normalizer(tr);x=prepared(tr,mean,scale);vx=prepared(va,mean,scale)
    y,vy,ar,va_ar=map(tensor,(y,vy,ar,va_ar))
    m,vm=torch.as_tensor(m,dtype=torch.bool),torch.as_tensor(vm,dtype=torch.bool)
    with torch.random.fork_rng(devices=[]):
        torch.manual_seed(seed)
        models=[Net(WIDTHS) for _ in range(8)]
        aux=nn.Linear(16,4,dtype=torch.float64)
        opts=[torch.optim.Adam(list(net.parameters())+(list(aux.parameters()) if i==0 else []),lr=lr)
              for i,net in enumerate(models)]
        scales=[torch.sqrt((y[:,i].square()*m[:,i]).sum(0)/m[:,i].sum(0).clamp_min(1)).clamp_min(1.)
                for i in range(8)]
        ascl=ar.abs().mean(0).clamp_min(1.)
        def loss(i,xx,yy,mm,aa):
            net=models[i];h=net.hidden(xx)
            v=expert_loss(net.layers[-1](h),yy[:,i],mm[:,i],i,scales[i])
            if i==0:v=v+.1*((aux(h)-aa)/ascl).square().mean()
            need(bool(torch.isfinite(v)),'nonfinite expert loss')
            return v
        best=None;trace=[]
        for cycle in range(1,cycles+1):
            for i,opt in enumerate(opts):
                opt.zero_grad();v=loss(i,x,y,m,ar);v.backward()
                torch.nn.utils.clip_grad_norm_([p for g in opt.param_groups for p in g['params']],10.,error_if_nonfinite=True)
                opt.step()
            with torch.no_grad():scores=[float(loss(i,vx,vy,vm,va_ar)) for i in range(8)]
            score=math.fsum(scores)/8
            trace.append(dict(cycle=cycle,calibration_loss=score,expert_losses=scores))
            if best is None or score<best[0]:best=(score,cycle,pack_bank(scope,mean,scale,models))
        need(best is not None,'no expert checkpoint')
    target.mkdir(parents=True,exist_ok=False)
    payload=best[2]
    with (target/'experts.dev').open('xb') as f:f.write(payload)
    report=dict(schema='TBCALENDAREXPERTBANK01',scope=asdict(scope),scope_sha256=scope.identity,
        approval_sha256=admission.approval_sha256,seed=seed,selected_cycle=best[1],
        calibration_loss=best[0],cycle_trace=trace,train_packets=len(tr),calibration_packets=len(va),
        expert_bank_sha256=hashlib.sha256(payload).hexdigest(),status='EXPERT_CALIBRATION_SELECTED',
        complete_venue_bank=False,economic_qualified=False,test_qualified=False,production_qualified=False)
    with (target/'manifest.json').open('xb') as f:json.dump(report,f,sort_keys=True,separators=(',',':'),allow_nan=False)
    return report


def campaign(scopes,root,admissions,*,cycles,master_seed,lr=.003,execute=False):
    """Default is preflight only. All providers admitted before any fitting."""
    need(type(execute) is bool,'explicit execution flag')
    scopes=tuple(scopes);approved=admit_all(scopes,root,admissions,master_seed,cycles,lr)
    if not execute:
        return [dict(scope_sha256=s.identity,venue=s.venue,seed=approved[s.identity][2],
                     status='EXPERT_PREFLIGHT_PASS',training_started=False,production_qualified=False) for s in scopes]
    torch.set_num_threads(1);torch.use_deterministic_algorithms(True)
    out=[]
    for s in scopes:
        a,target,seed=approved[s.identity]
        need(verify(s,*admissions[s.identity])==a,'admission changed before fitting')
        out.append(_fit_one(s,a,target,seed,cycles,lr))
    return out


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--plan',type=Path,required=True);p.add_argument('--output',type=Path,required=True)
    p.add_argument('--execute',action='store_true')
    a=p.parse_args();plan=json.loads(a.plan.read_bytes())
    need(plan['schema']=='TBCALENDAREXPERTCAMPAIGN01','campaign plan')
    scopes=[Scope(**x['scope']) for x in plan['venues']]
    admissions={s.identity:(a.plan.parent/x['approval'],x['trusted_sha256'])
                for s,x in zip(scopes,plan['venues'])}
    result=campaign(scopes,a.output,admissions,cycles=plan['cycles'],
        master_seed=plan['master_seed'],lr=plan.get('lr',.003),execute=a.execute)
    print(json.dumps(result,sort_keys=True,allow_nan=False))
    return 2


if __name__=='__main__':raise SystemExit(main())
