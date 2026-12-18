import os
os.environ['OPENBLAS_NUM_THREADS']='2'
import ctypes as C,json,subprocess
from pathlib import Path
import numpy as np
from corpus import NAMES
P=Path(__file__).parent
subprocess.run(['cc','-std=c11','-O2','-Wall','-Wextra','-Werror','-pedantic','-ffp-contract=off','-shared','-fPIC','symmetric.c','guard.c','dse16.c','-lm','-o','dse16.so'],cwd=P,check=True)
lib=C.CDLL(str(P/'dse16.so'));ptr=np.ctypeslib.ndpointer(np.float64,ndim=1,flags='C_CONTIGUOUS');sz=C.c_size_t
f=lib.dse8_forward;f.argtypes=[ptr,sz,ptr,sz,ptr,sz];f.restype=C.c_int
g=lib.dse16_bank_evaluate;g.argtypes=[ptr,sz,ptr,sz,ptr,sz,C.c_uint,C.c_double];g.restype=C.c_int
ww=[np.fromfile(P/'weights'/f'{name}.f64',dtype='<f8') for name in NAMES[1:]]
bank=np.concatenate(ww);th=np.array(json.loads((P/'results.json').read_text())['locked']['thresholds'],np.float64);floor=float(json.loads((P/'results.json').read_text())['locked']['floor'])
r=dict(models=10,model_observations=0,scalar_outputs=0,bank_decisions=0,max_abs_float32=0.,malformed_models=0)
for path in sorted(P.glob('*parity_*.npz')):
 d=np.load(path);x=d['x'].astype(np.float64);o=d['out'].reshape(-1,10,16)
 if 'side' in d.files:th=np.array(json.loads((P/'comparison.json').read_text())['new_lock']['thresholds']);floor=float(json.loads((P/'comparison.json').read_text())['new_lock']['floor'])
 for j,z in enumerate(x):
  native=[]
  for i,w in enumerate(ww):
   out=np.empty(16);assert f(w,len(w),z,len(z),out,len(out))==1;native.append(out);r['max_abs_float32']=max(r['max_abs_float32'],float(abs(out-o[j,i]).max()));r['model_observations']+=1;r['scalar_outputs']+=16
  # Native end-to-end bank compared to NumPy float32 output, both proposed sides.
  for side in [0,1]:
   p=(1/(1+np.exp(-np.clip(o[j,:,::4].astype(np.float64),-60,60)))).mean(1)
   expected=1 if (p>=th).any() else (3 if np.median(o[j,:,13+side])>=floor else 2)
   assert g(bank,len(bank),z,len(z),th,len(th),side,floor)==expected,(path,j,side)
   r['bank_decisions']+=1
 for i,w in enumerate(ww):
  bad=w.copy();bad[-1]=np.nan;oo=np.ones(16);assert f(bad,len(bad),x[0],len(x[0]),oo,16)==0 and not oo.any();r['malformed_models']+=1
assert r['max_abs_float32']<1e-3
r['status']='PASS';(P/'native_results.json').write_text(json.dumps(r,indent=2));print(r)
