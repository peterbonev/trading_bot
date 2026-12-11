"""Controlled change-point age and noisy reversal recognition."""
import sys,json
from pathlib import Path
import numpy as np
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from r124.stress import T,N,SEED,OUT,baseline,summarize
from r124.robustness import infer
from r119.switch import LongTimestral
from r115.diagnostic import P
def run():
 rng=np.random.default_rng(SEED+2);amp=rng.uniform(.5,2,(N,1));d=np.where(np.arange(N)%2==0,1.,-1.)[:,None];eps=rng.standard_normal((N,len(T)))
 m=LongTimestral(P+'timestral-5m.onnx');results={};calls=0
 for noise in (0,1,4):
  results[str(noise)]={}
  for age in (0,1,2,3,5,10,20):
   s=amp*d*(-T+2*np.maximum(T+age,0))+noise*amp*eps
   full=100*np.exp((s-s[:,255:256])/10000);x=full[:,:256];y=full[:,256:]
   q=infer(m,x);calls+=len(x);r=summarize(x,y,q,np.array([baseline(a) for a in x]))
   p=x[:,-1];actual=np.sign(y[:,4]-p);pred=np.sign(q[:,4,10]-p);r['expected_new_trend_direction']=float(np.mean(pred==d[:,0]));r['actual_new_direction_rate']=float(np.mean(actual==d[:,0]));results[str(noise)][str(age)]=r
 (OUT/'reversal.json').write_text(json.dumps(dict(contexts=calls,noise_age=results),indent=2,allow_nan=False))
 print('PASS',calls,flush=True)
if __name__=='__main__':run()
