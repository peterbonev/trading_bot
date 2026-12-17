from train17 import *
import ctypes as C, subprocess
from numpy.ctypeslib import ndpointer
fp=ndpointer(dtype=np.float32,flags='C_CONTIGUOUS');dp=ndpointer(dtype=np.float64,flags='C_CONTIGUOUS');sz=C.c_size_t

def main():
 lib=C.CDLL(str(P/'dse17.so'));lib.dse17_normalize.argtypes=[fp,sz,fp,fp,sz,dp,sz];lib.dse17_normalize.restype=C.c_int
 lib.dse8_forward.argtypes=[dp,sz,dp,sz,dp,sz];lib.dse8_forward.restype=C.c_int
 lib.dse17_raw_evaluate.argtypes=[dp,sz,fp,sz,fp,fp,sz,dp,sz,C.c_uint,C.c_double];lib.dse17_raw_evaluate.restype=C.c_int
 w=np.stack([np.fromfile(P/'weights'/f'{name}.f64',dtype='<f8') for name in NAMES[1:]]);models=[load_model(P/'weights'/f'{name}.f64') for name in NAMES[1:]]
 lock=json.loads((P/'policy_lock.json').read_text())['new'];max_err=0.;cells=0;outputs=0;decisions=0;normalizer_cases=0;mutations=0
 mu0=np.ascontiguousarray(mu);sd0=np.ascontiguousarray(sd)
 for j,(stress,hard,variant) in enumerate([(False,False,False),(True,False,False),(True,True,False),(False,False,True),(True,False,True),(True,True,True)]):
  seed=17041+j;raw=(make_variant if variant else make)(seed,32,stress,hard);r=structured(dict(raw,x8=encode(raw,seed+200000)))['x8'];x=norm(r,mu,sd);p=prepare(raw,seed+200000,mu,sd);assert np.array_equal(x,p['x'])
  altered=dict(raw,labels=(raw['labels']+1)%11,future=-raw['future'],y=-raw['y'],base=-raw['base'],hidden=~raw['hidden']);assert np.array_equal(x,prepare(altered,seed+200000,mu,sd)['x']);mutations+=len(x)
  y=np.stack([forward(m,x) for m in models],1).astype(np.float64);side=p['direction']
  for i in range(len(x)):
   a=np.empty(2580,dtype=np.float64);assert lib.dse17_normalize(r[i],2580,mu0,sd0,2580,a,2580);assert np.array_equal(a,x[i]);cells+=len(a);normalizer_cases+=1
   for k in range(10):
    out=np.empty(16,dtype=np.float64);assert lib.dse8_forward(w[k],PARAMS,a,2580,out,16);err=np.max(np.abs(out-y[i,k].ravel()));max_err=max(max_err,float(err));assert np.allclose(out,y[i,k].ravel(),atol=2e-4,rtol=2e-5),(err,k,i);outputs+=16
   for typ in ['safety','economic']:
    policy=lock[typ];t=np.array(policy['thresholds'],np.float64);floor=policy['floor']
    score=sigmoid(y[i,:,:,0]).mean(1);ev=np.median(y[i,:,3,1+side[i]]);reason=1 if (score>=t).any() else 2 if ev<floor else 3
    got=lib.dse17_raw_evaluate(w,w.size,r[i],2580,mu0,sd0,2580,t,10,int(side[i]),floor);assert got==reason,(j,i,got,reason);decisions+=1
  np.savez_compressed(P/f'raw_parity_{seed}.npz',raw=r,x=x,out=y,side=side)
 for f in sorted(P.glob('parity_1703*.npz')):
  d=np.load(f);x=d['x'].astype(np.float64);y=d['out'];side=d['side'];lib.dse16_bank_evaluate.argtypes=[dp,sz,dp,sz,dp,sz,C.c_uint,C.c_double];lib.dse16_bank_evaluate.restype=C.c_int
  for i,row in enumerate(x):
   for k in range(10):
    out=np.empty(16,np.float64);assert lib.dse8_forward(w[k],PARAMS,row,2580,out,16);err=np.max(np.abs(out-y[i,k].ravel()));max_err=max(max_err,float(err));assert np.allclose(out,y[i,k].ravel(),atol=2e-4,rtol=2e-5);outputs+=16
   for typ in ['safety','economic']:
    pol=lock[typ];t=np.array(pol['thresholds'],np.float64);floor=pol['floor'];score=sigmoid(y[i,:,:,0].astype(np.float64)).mean(1);ev=np.median(y[i,:,3,1+side[i]]);reason=1 if (score>=t).any() else 2 if ev<floor else 3
    got=lib.dse16_bank_evaluate(w,w.size,row,2580,t,10,int(side[i]),floor);assert got==reason;decisions+=1
 res=dict(normalizer_cases=normalizer_cases,normalizer_cells_exact=cells,causal_label_future_mutation_cases=mutations,forward_output_comparisons=outputs,policy_decision_comparisons=decisions,max_abs_output_error=max_err,status='PASS',scope='prepared-feature ABI, synthetic only')
 (P/'native_results.json').write_text(json.dumps(res,indent=2));print(json.dumps(res))
if __name__=='__main__':main()
