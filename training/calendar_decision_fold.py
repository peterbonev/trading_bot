"""Join externally pinned offline supervision to frozen consultant features."""
import json
import math
import numpy as np
from calendar_decision_features import Features, digest, need
from fit_calendar_decision import Fold, validate


def pin(x):
    return type(x) is str and len(x)==64 and all(c in '0123456789abcdef' for c in x)


def assemble(features, raw, *, trusted_sha256, cost_sha256, expert_fit_end, fixture=False):
    """Only exact feature identities join. Receipt authenticity is external.

    Window bounds are UTC minutes, inclusive start and exclusive end. This
    adapter preserves the existing trainer's strictly increasing origin ABI.
    No training or replay takes place here.
    """
    features=tuple(features)
    need(type(raw) is bytes and pin(trusted_sha256) and digest(raw)==trusted_sha256 and
         pin(cost_sha256) and type(fixture) is bool,'label manifest pin')
    m=json.loads(raw);kind=m['kind'];rows=m['rows'];lo,hi=m['window']
    need(m['schema']=='TBCALENDARDECISIONLABELS01' and kind in ('entry','position') and
         m['status']==('SYNTHETIC_FIXTURE' if fixture else 'REVIEWED_DECISION_LABELS') and
         m['cost_sha256']==cost_sha256 and pin(m['scope']) and pin(m['expert_sha256']) and
         type(expert_fit_end) is int and type(lo) is int and type(hi) is int and
         0<expert_fit_end<lo<hi<2**63 and type(rows) is list and len(rows)==len(features)>0,'label scope/window')
    ids=set();a=[];h=[];s=[];t=[];interval=[];x=[];prior=lo-1
    for f,r in zip(features,rows):
        need(isinstance(f,Features) and (f.kind,f.scope,f.expert_sha256)==(kind,m['scope'],m['expert_sha256']) and
             type(f.origin) is int and lo<=f.dependency_start<=f.origin<hi and prior<f.origin and
             f.now_ms//60000==f.origin,'feature scope/order')
        need(type(r) is dict and set(r)=={'feature_sha256','receipt_sha256','label_end_ms','action','horizon','stop','target'} and
             r['feature_sha256']==f.identity and f.identity not in ids and pin(r['receipt_sha256']),'label identity')
        end=r['label_end_ms']
        need(type(end) is int and f.now_ms<end<hi*60000 and (end+59999)//60000<hi,'label dependency')
        need(type(r['action']) is int and type(r['horizon']) is int and
             all(type(r[k]) in (float,int) and math.isfinite(r[k]) for k in ('stop','target')),'target types')
        a.append(r['action']);h.append(r['horizon']);s.append(r['stop']);t.append(r['target'])
        x.append(f.array());interval.append((f.dependency_start,f.origin,(end+59999)//60000));ids.add(f.identity);prior=f.origin
    out=Fold(m['scope'],m['expert_sha256'],np.stack(x),np.asarray(a,dtype=np.int64),np.asarray(h,dtype=np.int64),
             np.asarray(s,dtype=np.float64),np.asarray(t,dtype=np.float64),np.asarray(interval,dtype=np.int64))
    validate(out,kind)
    for arr in (out.x,out.action,out.horizon,out.stop,out.target,out.intervals):arr.flags.writeable=False
    return out
