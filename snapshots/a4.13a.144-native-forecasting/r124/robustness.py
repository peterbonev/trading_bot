"""Controlled paired robustness tests, standalone model, no fitting."""
import sys,json,time
from pathlib import Path
import numpy as np
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from r124.stress import OUT,SEED,T,H,N,baseline,summarize,generate
from r119.switch import LongTimestral
from r115.diagnostic import P
def infer(m,x):
 return np.concatenate([m.predict(x[i:i+16],20) for i in range(0,len(x),16)]).astype(float)
def run():
 m=LongTimestral(P+'timestral-5m.onnx');results={};calls=0
 # Same signal/noise realizations, varying noise amplitude.
 rng=np.random.default_rng(SEED+1);eps=rng.standard_normal((N,len(T)))
 d=np.where(np.arange(N)%2==0,1.,-1.)[:,None];amp=rng.uniform(.5,2.,(N,1));phase=rng.uniform(0,2*np.pi,(N,1));period=rng.integers(16,49,(N,1))
 signal={'trend':d*amp*T,'cycle':12*amp*np.sin(2*np.pi*T/period+phase)}
 for family,s in signal.items():
  results[family]={}
  for noise in (0,.25,.5,1,2,4,8,16):
   v=s+eps*amp*noise;full=100*np.exp((v-v[:,255:256])/10000)
   x=full[:,:256];y=full[:,256:];q=infer(m,x);calls+=len(x)
   results[family][str(noise)]=summarize(x,y,q,np.array([baseline(a) for a in x]))
 # Same exact normalized underlying prices at different levels.
 v=np.array([generate('noisy_sine',i)[0] for i in range(N)])
 v=v/v[:,-1,None];qs={};sc={}
 for scale in (.0001,.01,1.15,100,4000,100000,1e8):
  x=v*scale;q=infer(m,x);calls+=len(x);qs[scale]=q/scale
 for scale,q in qs.items():
  diff=np.abs(q[:,:,10]-qs[100][:,:,10])*10000
  sc[str(scale)]=dict(mean_median_difference_bps=float(diff.mean()),max_median_difference_bps=float(diff.max()),mean_width90_bps=float(np.mean(q[:,:,19]-q[:,:,1])*10000))
 # Equal latent trend/noise, only length of observed suffix changes.
 xy=[generate('noisy_up',i) for i in range(N)];x=np.array([a for a,b in xy]);y=np.array([b for a,b in xy])
 history={}
 for k in (128,160,192,224,256):
  z=x.copy();z[:,:256-k]=np.nan;q=infer(m,z);calls+=len(z);history[str(k)]=summarize(z,y,q,np.array([baseline(a) for a in z]))
 # Explicit rejection checks and causality/prefix parity.
 invalid={}
 for name,z in [('127_observed',np.r_[np.full(129,np.nan),np.ones(127)]),('missing_last',np.r_[np.ones(255),np.nan]),('zero',np.r_[np.ones(255),0]),('negative',np.r_[np.ones(255),-1]),('wrong_length',np.ones(255)),('all_missing',np.full(256,np.nan))]:
  try:m.predict(z,5);invalid[name]=False
  except ValueError:invalid[name]=True
 assert all(invalid.values())
 test=x[:16];a=m.predict(test,5);b=m.predict(test,20);calls+=32
 assert np.array_equal(a,b[:,:5,:])
 # Actually call model for two incompatible future labels with identical inputs.
 z=np.array([generate('future_jump_up',i)[0] for i in range(16)]);w=np.array([generate('future_jump_down',i)[0] for i in range(16)])
 assert np.array_equal(z,w)
 assert np.array_equal(m.predict(z,5),m.predict(w,5));calls+=32
 out=dict(contexts=calls,noise=results,scale=sc,history=history,invalid_rejected=invalid,prefix_parity=True,paired_futures_identical_prediction=True)
 (OUT/'robustness.json').write_text(json.dumps(out,indent=2,allow_nan=False))
 print('PASS',calls,flush=True)
if __name__=='__main__':run()
