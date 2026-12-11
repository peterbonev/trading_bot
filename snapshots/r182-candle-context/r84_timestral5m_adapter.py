"""R84: CPU Timestral-5M research adapter for pre-existing Fibonacci signals.

Install numpy and onnxruntime; supply pinned ONNX export locally. No network,
order execution, or risk-budget mutation is performed by this module.
Model: https://huggingface.co/amine40/Timestral-5M-ONNX/tree/83c332168e8ab5d78d11ac74850202a59dcc7d31
Official base model: mistralai/Timestral-5M @ bdd20cfc15a3fea0e4cb5ccef37f8d3ca7aa335f
Reference decoding: https://github.com/amine-athmani/timestral-in-browser
Export uses FP16 weight storage and FP32 computation, not full FP32 parity.
"""
from dataclasses import dataclass
from datetime import datetime, timedelta
from pathlib import Path
import hashlib
import math
import numpy as np

MODEL_SHA256 = '13773030cc3d61a980542ebca834ebf4dd576ddc530e771119b12394514f59c9'
CONTEXT, MIN_OBSERVED = 256, 128
LEVELS = (.01,.05,.10,.15,.20,.25,.30,.35,.40,.45,.50,.55,.60,.65,.70,.75,.80,.85,.90,.95,.99)

def completed_context(closes, decision):
    """closes maps H1 bar OPEN timestamp to close; bar must be complete.
    Caller must supply a consistent UTC clock and omit incomplete/invalid bars.
    Only observations strictly before decision enter this context.
    """
    if decision.minute or decision.second or decision.microsecond:
        raise ValueError('H1 decision timestamp must align to the hour')
    x = np.asarray([closes.get(decision-timedelta(hours=j), np.nan)
                    for j in range(CONTEXT, 0, -1)], dtype=np.float32)
    observed = np.isfinite(x)
    if observed.sum() < MIN_OBSERVED or not observed[-1] or np.any(x[observed] <= 0):
        return None
    return x

class TimestralCPU:
    def __init__(self, path):
        import onnxruntime as ort
        p = Path(path)
        if hashlib.sha256(p.read_bytes()).hexdigest() != MODEL_SHA256:
            raise ValueError('unverified checkpoint')
        opt = ort.SessionOptions()
        opt.intra_op_num_threads = 2
        opt.inter_op_num_threads = 1
        self.session = ort.InferenceSession(str(p), sess_options=opt,
                                            providers=['CPUExecutionProvider'])
    def predict(self, context, horizon=2):
        x = np.array(context, dtype=np.float32)
        if x.ndim == 1: x = x[None, :]
        if x.ndim != 2 or x.shape[1] != CONTEXT or horizon not in (1, 2):
            raise ValueError('expected (batch, 256), H1 horizon 1 or 2')
        n,t = x.shape
        mask = np.isfinite(x)
        if np.any(mask.sum(axis=1)<MIN_OBSERVED) or not mask[:,-1].all() or np.any(x[mask] <= 0):
            raise ValueError('missing or invalid observations')
        fill = np.zeros_like(x)
        for j in range(t):
            fill[:,j] = np.where(mask[:,j], x[:,j], fill[:,j-1] if j else 0)
        v = np.concatenate([fill,-fill]); o = np.concatenate([mask,mask]); nr = len(v)
        q, scale = self.session.run(['quantiles','last_scale'], {
            'x':v, 'obs':o, 'group_ids':np.arange(nr,dtype=np.int64),
            'role_ids':np.zeros(nr,dtype=np.int64),
            'known_future':np.zeros((nr,32),np.float32),
            'known_future_mask':np.zeros((nr,32),bool)})
        lo=np.min(np.where(o,v,np.inf),axis=1)-1e4*scale
        hi=np.max(np.where(o,v,-np.inf),axis=1)+1e4*scale
        q=np.clip(q,lo[:,None,None],hi[:,None,None])
        q=np.maximum(0,(q[:n,:horizon]-q[n:,:horizon,::-1])*.5)
        if not np.isfinite(q).all() or np.any(np.diff(q,axis=-1)<-1e-5):
            raise ValueError('invalid quantile forecast')
        return q

@dataclass(frozen=True)
class ForecastEvidence:
    available: bool
    median_agreement: bool | None = None
    median_above_cost: bool | None = None
    horizon_above_cost: bool | None = None
    central_interval_agreement: bool | None = None
    no_conflict: bool | None = None
    median_move_bps: float | None = None

def evaluate_forecast(direction, entry, planned_horizon, forecast, cost_bps=5):
    if direction not in (-1,1) or not math.isfinite(entry) or entry<=0 or planned_horizon not in (60,120) or not math.isfinite(cost_bps) or cost_bps<0:
        raise ValueError('invalid technical signal')
    if forecast is None: return ForecastEvidence(False)
    f=np.asarray(forecast,dtype=float)
    if f.shape!=(2,21) or not np.isfinite(f).all() or np.any(np.diff(f,axis=-1)<-1e-5):
        raise ValueError('invalid forecast')
    q=f[0]; qend=f[planned_horizon//60-1]; move=direction*(q[10]/entry-1)*10000
    return ForecastEvidence(True, bool(move>0), bool(move>cost_bps),
        bool(direction*(qend[10]/entry-1)*10000>cost_bps),
        bool(q[5]>entry if direction==1 else q[15]<entry),
        bool(q[15]>entry if direction==1 else q[5]<entry), float(move))

def admit_research(technical_valid, evidence, mode='shadow'):
    """Only a research filter. Default never changes technical admission.
    Independently enforce original risk and execution gates downstream.
    """
    if not technical_valid: return False
    if mode=='shadow': return True
    choices={'direction':'median_agreement','cost':'median_above_cost',
             'horizon':'horizon_above_cost','quantile':'central_interval_agreement',
             'no_conflict':'no_conflict'}
    if mode not in choices: raise ValueError('unknown mode')
    return evidence.available and getattr(evidence,choices[mode]) is True

if __name__=='__main__':
    t=datetime(2026,1,1)
    closes={t-timedelta(hours=j): 100+j/100 for j in range(1,257)}
    x=completed_context(closes,t); assert x is not None and x[-1]==np.float32(100.01)
    closes[t]=999999; closes[t+timedelta(hours=1)]=999999
    assert np.array_equal(x,completed_context(closes,t))
    assert completed_context({},t) is None
    f=np.tile(np.linspace(98,102,21),(2,1)); f[:,10:]=np.linspace(100.2,102,11)
    e=evaluate_forecast(1,100,60,f); assert e.available and e.median_agreement and e.median_above_cost and not e.central_interval_agreement and e.no_conflict
    assert admit_research(True,e) and not admit_research(False,e)
    assert admit_research(True,ForecastEvidence(False)) and not admit_research(True,ForecastEvidence(False),'direction')
    assert not admit_research(True,e,'quantile')
    print('R84 adapter contract checks: PASS (no checkpoint loaded in this self-test)')
