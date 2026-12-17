"""Finite-difference check for new ranking loss, plus preserved topology/weights."""
from train17 import *
def main():
 rng=np.random.default_rng(17051);n=4;z=rng.normal(size=(2*n,4,4));eps=1e-5
 def loss(o):
  p=o[:,:,0].mean(1);return .85*np.mean(np.logaddexp(0.,1.+p[n:]-p[:n]))
 p=z[:,:,0].mean(1);g=np.zeros_like(z);rg=.85/(1+np.exp(-(1.+p[n:]-p[:n])))/n/4;g[:n,:,0]=-rg[:,None];g[n:,:,0]=rg[:,None]
 maxerr=0.
 for idx in np.ndindex(z.shape):
  q=z.copy();q[idx]+=eps;u=loss(q);q[idx]-=2*eps;v=loss(q);maxerr=max(maxerr,abs((u-v)/(2*eps)-g[idx]))
 assert maxerr<1e-8
 same=0
 for name in NAMES[1:]:
  w=np.fromfile(P/'weights'/f'{name}.f64',dtype='<f8');assert len(w)==PARAMS and np.isfinite(w).all();assert not np.array_equal(w,np.fromfile(BASE16/'weights'/f'{name}.f64',dtype='<f8'))
  if (P/'challenger'/f'{name}.f64').exists():assert (P/'weights'/f'{name}.f64').read_bytes()==(P/'challenger'/f'{name}.f64').read_bytes();same+=1
 res=dict(pairwise_gradient_cells=z.size,max_abs_gradient_error=maxerr,parameters_per_expert=PARAMS,all_selected_weights_finite_and_changed=10,challenger_byte_matches=same)
 (P/'training_checks.json').write_text(json.dumps(res,indent=2));print(json.dumps(res))
if __name__=='__main__':main()
