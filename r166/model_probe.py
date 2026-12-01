"""Host-side pinned CPU model smoke test, never a forecast accuracy benchmark."""
import argparse
import hashlib
import importlib.metadata
import json
from pathlib import Path
import time

SHA='13773030cc3d61a980542ebca834ebf4dd576ddc530e771119b12394514f59c9'
VERSIONS={'numpy':'2.4.6','onnxruntime':'1.32.0'}


def probe(path):
    p=Path(path);out=dict(kind='R166_MODEL_PROBE1',sha256=None,model_loaded=False,inference_run=False,forecast_qualified=False,execution_enabled=False,admission='HOLD',versions={})
    for pkg,version in VERSIONS.items():
        try:out['versions'][pkg]=importlib.metadata.version(pkg)
        except importlib.metadata.PackageNotFoundError:out['versions'][pkg]=None
    if not p.is_file():return dict(out,reason='MODEL_MISSING')
    with p.open('rb') as f:out['sha256']=hashlib.file_digest(f,'sha256').hexdigest()
    if out['sha256']!=SHA:return dict(out,reason='MODEL_HASH_MISMATCH')
    if out['versions']!=VERSIONS:return dict(out,reason='PINNED_RUNTIME_UNAVAILABLE')
    try:
        import numpy as np
        from r119.switch import LongTimestral
        m=LongTimestral(p);out['model_loaded']=True
        if m.session.get_providers()!=['CPUExecutionProvider']:return dict(out,reason='NON_CPU_PROVIDER')
        # Synthetic sanity contexts only; no accuracy or trading metric.
        x=np.stack((np.linspace(1.09,1.10,256,dtype=np.float32),np.linspace(1.10,1.09,256,dtype=np.float32)))
        t=time.perf_counter();a=m.predict(x,7);b=m.predict(x,7);out['inference_run']=True
        if a.shape!=(2,7,21) or not np.isfinite(a).all() or np.any(a<=0) or np.any(np.diff(a,axis=-1)<-1e-5) or not np.array_equal(a,b):return dict(out,reason='OUTPUT_CONTRACT')
        return dict(out,reason='CPU_SMOKE_PASS',contexts=2,forward_calls=2,elapsed_ms=round((time.perf_counter()-t)*1000,3))
    except Exception as e:return dict(out,reason='MODEL_RUNTIME_HOLD',error_type=type(e).__name__)


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--model',required=True);a=p.parse_args();r=probe(a.model);print(json.dumps(r,sort_keys=True,indent=2));raise SystemExit(0 if r['reason']=='CPU_SMOKE_PASS' else 2)
