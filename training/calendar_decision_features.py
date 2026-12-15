"""Offline ABI2 expert-to-consultant features. No acquisition or order authority."""
from dataclasses import dataclass, asdict
from hashlib import sha256
import json
import math
import struct
import numpy as np
from calendar_corpus import decode
from calendar_experts import prepare, NUMERIC, INPUT

WIDTHS = (2580,64,32,32,16,16,16)
WEIGHTS = 169392
HEADER = struct.Struct('<8s12Q')


def need(ok, message):
    if not ok: raise ValueError(message)


def digest(raw): return sha256(raw).hexdigest()


def canonical(obj): return json.dumps(obj,sort_keys=True,separators=(',',':'),allow_nan=False).encode()


@dataclass(frozen=True)
class Bank:
    scope: str
    expert_sha256: str
    generation: int
    fit_end: int
    required: tuple
    mean: np.ndarray
    scale: np.ndarray
    weights: np.ndarray


def load_bank(raw, manifest, *, scope, manifest_sha256):
    """Manifest digest must come from an independent review, not the bank itself."""
    need(type(raw) is bytes and type(manifest) is bytes and digest(manifest)==manifest_sha256,'manifest pin')
    m=json.loads(manifest)
    need(m['schema']=='TBCALENDAREXPERTBANK01' and m['status']=='EXPERT_CALIBRATION_SELECTED' and
         m['scope_sha256']==scope==digest(canonical(m['scope'])) and m['expert_bank_sha256']==digest(raw) and
         m['production_qualified'] is False,'expert bank scope')
    need(len(raw)==HEADER.size+8*(2*NUMERIC+8*WEIGHTS),'bank length')
    magic,g,train_end,fit_end,n,w,k,*required=HEADER.unpack_from(raw)
    s=m['scope']
    need(magic==b'TBDEVME2' and (n,w,k)==(NUMERIC,INPUT,WEIGHTS) and
         (g,train_end,fit_end)==(s['generation'],s['train_end'],s['calibration_end']) and
         g>0 and 0<train_end<fit_end and all(r&1 and r>>55==0 for r in required),'bank ABI/cutoff')
    v=np.frombuffer(raw,dtype='<f8',offset=HEADER.size)
    mean,scale=v[:n],v[n:2*n]
    need(np.isfinite(v).all() and (scale>0).all() and mean[2234]==0 and scale[2234]==1,'bank finite/normalizer')
    return Bank(scope,digest(raw),g,fit_end,tuple(required),mean,scale,v[2*n:].reshape(8,k))


def sigmoid(x): return np.exp(-np.logaddexp(0.,-x))


def simplex(x):
    v=np.exp(x-x.max(axis=1,keepdims=True));return v/v.sum(axis=1,keepdims=True)


def predict(weights,x,method,h1_mask):
    off=0
    for i,(a,b) in enumerate(zip(WIDTHS,WIDTHS[1:])):
        w=weights[off:off+(a+1)*b].reshape(b,a+1);off+=(a+1)*b
        x=w[:,:a]@x+w[:,a]
        need(np.isfinite(x).all(),'expert dense overflow')
        if i<5:x=np.maximum(x,0.)
    v=x.reshape(4,4).copy();mask=np.ones((4,4),dtype=bool)
    if method in (0,2,5,6):
        v[:,:3]=simplex(v[:,:3])
        if method==2:v[:,3]=np.logaddexp(0.,v[:,3])
        if method in (5,6):v[:,3]=sigmoid(v[:,3])
    elif method==1:v[:,3]=sigmoid(v[:,3])
    elif method==3:
        v[:,:3]=sigmoid(v[:,:3]);mask[:]=[(h1_mask>>j)&1 for j in (16,17,20,16)];v[~mask]=0.
    elif method==4:v=simplex(v)
    elif method==7:
        v[:,:2]=np.logaddexp(0.,v[:,:2]);p=sigmoid(v[:,2]);v[:,2]=p*v[:,0]-(1-p)*v[:,1];v[:,3]=sigmoid(v[:,3])
    else:raise ValueError('expert method')
    need(np.isfinite(v).all(),'expert transform overflow')
    return v.ravel(),mask.ravel()


@dataclass(frozen=True)
class Market:
    symbol: str
    now_ms: int
    quote_ms: int
    bid: float
    ask: float
    tick: float
    min_distance: float
    fee_bps: float
    slip_bps: float
    max_quote_age_ms: int
    max_spread_ratio: float


@dataclass(frozen=True)
class Position:
    position_id: int
    revision: int
    dependency_start: int
    side: int
    opened_ms: int
    deadline_ms: int
    asof_ms: int
    entry: float
    sl: float
    tp: float
    lower: float
    upper: float
    band_origin: int
    max_state_age_ms: int
    protected_ack: bool
    halted: bool


@dataclass(frozen=True)
class Features:
    kind: str
    scope: str
    expert_sha256: str
    packet_sha256: str
    symbol: str
    state_sha256: str
    dependency_start: int
    origin: int
    now_ms: int
    values: bytes

    @property
    def identity(self):
        return digest(canonical([self.kind,self.scope,self.expert_sha256,self.packet_sha256,
                                 self.symbol,self.state_sha256,self.dependency_start,self.origin,self.now_ms,digest(self.values)]))

    def array(self): return np.frombuffer(self.values,dtype='<f8')


def build(bank,wire,market,*,scope,session_end_ms=None,position=None):
    """Current-state inputs only. Deterministic guard failures are not NN labels."""
    need(scope==bank.scope,'market-maker mismatch')
    p=decode(wire);q=market
    need(type(q.symbol) is str and 0<len(q.symbol)<=32 and q.symbol.isascii() and q.symbol.isalnum(),'instrument identity')
    need(bank.fit_end<p.calendar[1]<p.origin,'expert selection/feature overlap')
    need(all(type(t) is int and 0<t<2**64 for t in (q.now_ms,q.quote_ms,q.max_quote_age_ms)) and
         q.quote_ms<=q.now_ms and q.now_ms-q.quote_ms<=q.max_quote_age_ms and
         q.quote_ms//60000==q.now_ms//60000==p.origin,'quote chronology')
    need(all(math.isfinite(v) and v>0 for v in (q.bid,q.ask,q.tick,q.max_spread_ratio)) and q.ask>=q.bid and
         all(math.isfinite(v) and v>=0 for v in (q.min_distance,q.fee_bps,q.slip_bps)),'market geometry')
    spread=q.ask-q.bid;scale=(q.bid+spread*.5)*p.ratios[4*55+2];cost=(q.fee_bps+q.slip_bps)/10000
    need(p.masks[4]&4 and math.isfinite(scale) and scale>0 and spread/scale<=q.max_spread_ratio,'ATR/spread')
    if position is None:
        need(type(session_end_ms) is int and q.now_ms<session_end_ms<2**64,'entry session')
        context=(spread/scale,cost,q.min_distance/scale,min(1.,(session_end_ms-q.now_ms)/3600000))
        kind='entry';dep=p.calendar[1]
    else:
        z=position;d=z.side
        need(session_end_ms is None and type(d) is int and d in (-1,1) and z.protected_ack is True and z.halted is False,'position guard')
        need(all(type(t) is int and 0<t<2**64 for t in (z.position_id,z.revision,z.dependency_start,z.opened_ms,z.deadline_ms,z.asof_ms,z.max_state_age_ms)) and
             bank.fit_end<z.dependency_start<=z.opened_ms//60000 and z.opened_ms<=z.asof_ms<=q.now_ms<z.deadline_ms and
             q.now_ms-z.asof_ms<=z.max_state_age_ms and z.band_origin==p.origin,'position chronology')
        need(all(math.isfinite(v) and v>0 for v in (z.entry,z.sl,z.tp,z.lower,z.upper)) and z.lower<z.upper,'position geometry')
        x=q.bid if d==1 else q.ask
        need(d*(x-z.sl)>0 and d*(z.tp-x)>0 and (x>z.lower if d==1 else x<z.upper),'mandatory close guard')
        context=(d,d*(x-z.entry)/scale,d*(x-z.sl)/scale,d*(z.tp-x)/scale,spread/scale,
                 min(1.,(z.deadline_ms-q.now_ms)/3600000),min(1.,(q.now_ms-z.opened_ms)/3600000),
                 cost,q.min_distance/scale,(x-z.lower)/scale,(z.upper-x)/scale,q.tick/scale)
        kind='position';dep=min(p.calendar[1],z.dependency_start)
    x=np.asarray(prepare(wire,bank.mean,bank.scale,bank.required,bank.fit_end),dtype=np.float64)
    pairs=[predict(w,x,i,p.masks[4]) for i,w in enumerate(bank.weights)]
    v=np.concatenate((x,np.concatenate([a for a,b in pairs]),np.concatenate([b for a,b in pairs]),context))
    need(v.shape==((2840 if kind=='entry' else 2848),) and np.isfinite(v).all(),'consultant ABI')
    state=digest(canonical([asdict(q),session_end_ms,asdict(position) if position else None]))
    return Features(kind,scope,bank.expert_sha256,digest(wire),q.symbol,state,dep,p.origin,q.now_ms,v.astype('<f8').tobytes())
