"""R124: standalone Timestral-5M synthetic forecasting stress suite. No trading."""
import os,sys,json,time,hashlib
from pathlib import Path
import numpy as np
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from r119.switch import LongTimestral
from r115.diagnostic import P
OUT=Path(os.environ.get('R124_OUTPUT_DIR','/tmp/timestral-r124'));OUT.mkdir(parents=True,exist_ok=True)
SEED=1242026
N=128
T=np.arange(-255,21,dtype=float);H=np.arange(1,21,dtype=float)
CHECK=(1,2,3,4,5,10,15,20)
GROUPS={
'deterministic':['flat','linear_up','linear_down','exponential_up','exponential_down','accelerating_up','accelerating_down','decelerating_up','decelerating_down','staircase_up','staircase_down','sine_short','sine_long','triangle','sawtooth','two_cycles'],
'noisy':['noisy_up','noisy_down','random_walk','drift_walk_up','drift_walk_down','mean_reversion','range_bound','ar_positive','ar_negative','volatility_cluster','heavy_tail','noisy_sine','noisy_staircase'],
'transitions':['visible_v_bottom','visible_inverted_v','visible_breakout_up','visible_breakout_down','visible_trend_to_flat','visible_volatility_increase','visible_volatility_decrease','visible_mean_shift_up','visible_mean_shift_down','visible_cycle_change','visible_acceleration','visible_deceleration'],
'unannounced':['future_jump_up','future_jump_down','future_v_bottom','future_inverted_v','future_volatility_shock','future_flat','future_continue'],
'data_quality':['missing_random','missing_block','missing_half','outlier_recent','outlier_old','quantized','tiny_moves','large_moves']}
NAMES=[s for a in GROUPS.values() for s in a]
def wave(t,period,phase):return np.sin(2*np.pi*t/period+phase)
def generate(name,i):
 # Independently seeded paths; unannounced group shares EXACT context per replicate.
 pair=name in GROUPS['unannounced']
 rng=np.random.default_rng(np.random.SeedSequence([SEED,999 if pair else NAMES.index(name),i]))
 a=float(rng.uniform(.5,2)); direction=1 if i%2==0 else -1
 phase=float(rng.uniform(0,2*np.pi));period=int(rng.integers(16,49));noise=rng.normal(0,1,len(T));t=T
 # latent log-price in bps, then price=anchor*exp(bps/10000).
 s=np.zeros(len(t));mask=np.ones(256,dtype=bool)
 if name=='flat':pass
 elif name in ('linear_up','linear_down'):s=a*t*(1 if name.endswith('up') else -1)
 elif name.startswith('exponential'):s=(1 if name.endswith('up') else -1)*a*100*np.expm1(t/100)
 elif name.startswith('accelerating'):s=(1 if name.endswith('up') else -1)*a*(t+270)**2/270
 elif name.startswith('decelerating'):s=(1 if name.endswith('up') else -1)*a*100*np.log1p((t+270)/30)
 elif name in ('staircase_up','staircase_down','noisy_staircase'):s=a*6*np.floor((t+phase*2)/6)*(-1 if name.endswith('down') else direction if name.startswith('noisy') else 1);s+=noise*a if name.startswith('noisy') else 0
 elif name in ('sine_short','sine_long','noisy_sine','triangle','sawtooth','two_cycles'):
  if name=='sine_short':period=int(rng.integers(8,17))
  if name=='sine_long':period=int(rng.integers(48,97))
  z=2*np.pi*t/period+phase
  if name=='triangle':s=12*a*2/np.pi*np.arcsin(np.sin(z))
  elif name=='sawtooth':s=12*a*(2*((z/(2*np.pi))%1)-1)
  elif name=='two_cycles':s=a*(10*np.sin(z)+7*wave(t,period*2.7,phase/2))
  else:s=12*a*np.sin(z)+(noise*2*a if name=='noisy_sine' else 0)
 elif name in ('noisy_up','noisy_down'):s=a*t*(1 if name.endswith('up') else -1)+noise*3*a
 elif name in ('random_walk','drift_walk_up','drift_walk_down','heavy_tail','volatility_cluster'):
  e=noise.copy()
  if name=='heavy_tail':e=rng.standard_t(3,len(t))*1.5
  if name=='volatility_cluster':
   v=1.
   for j in range(len(t)):
    e[j]=np.sqrt(v)*noise[j];v=.1+.15*e[j]**2+.8*v
  drift=.6 if name.endswith('up') else -.6 if name.endswith('down') else 0
  s=np.cumsum(a*(e*2+drift))
 elif name in ('mean_reversion','range_bound','ar_positive','ar_negative'):
  coef={'mean_reversion':.92,'range_bound':.75,'ar_positive':.8,'ar_negative':-.8}[name]
  if name.startswith('ar_'):
   r=0.
   for j in range(1,len(t)):r=coef*r+noise[j]*a*2;s[j]=s[j-1]+r
  else:
   for j in range(1,len(t)):
    s[j]=coef*s[j-1]+noise[j]*a*2
    if name=='range_bound':s[j]=np.clip(s[j],-7*a,7*a)
 elif name.startswith('visible_'):
  k=-int(rng.integers(4,17));z=np.maximum(t-k,0)
  if name=='visible_v_bottom':s=a*(-t+2*z)
  elif name=='visible_inverted_v':s=a*(t-2*z)
  elif name=='visible_breakout_up':s=a*(2*wave(t,24,phase)* (t<k)+2*z)
  elif name=='visible_breakout_down':s=a*(2*wave(t,24,phase)*(t<k)-2*z)
  elif name=='visible_trend_to_flat':s=direction*a*(t-z)
  elif name=='visible_volatility_increase':s=np.cumsum(noise*a*np.where(t<k,1,6))
  elif name=='visible_volatility_decrease':s=np.cumsum(noise*a*np.where(t<k,6,1))
  elif name=='visible_mean_shift_up':s=a*(noise+25*(t>=k))
  elif name=='visible_mean_shift_down':s=a*(noise-25*(t>=k))
  elif name=='visible_cycle_change':s=10*a*np.where(t<k,wave(t,48,phase),wave(t-k,12,2*np.pi*k/48+phase))
  elif name=='visible_acceleration':s=direction*a*(t+2*z)
  elif name=='visible_deceleration':s=direction*a*(3*t-2.7*z)
 elif pair:
  # identical observed history across all seven incompatible futures.
  s=direction*a*t+noise*a*.5
  p=s[255];z=t[256:]
  if name=='future_jump_up':s[256:]=p+30*a+noise[256:]*a
  elif name=='future_jump_down':s[256:]=p-30*a+noise[256:]*a
  elif name=='future_v_bottom':s[256:]=p+a*z*(-direction)
  elif name=='future_inverted_v':s[256:]=p-a*z*direction if direction==-1 else p-a*z # opposite trend; distinct profile below
  elif name=='future_volatility_shock':s[256:]=p+np.cumsum(noise[256:]*a*10)
  elif name=='future_flat':s[256:]=p
  elif name=='future_continue':s[256:]=p+direction*a*z
  if name=='future_v_bottom':s[256:]=p+a*(np.abs(z-5)-5)*2
  if name=='future_inverted_v':s[256:]=p-a*(np.abs(z-5)-5)*2
 elif name in GROUPS['data_quality']:
  s=direction*a*t+noise*a
  if name=='missing_random':mask[rng.choice(255,64,replace=False)]=False
  elif name=='missing_block':mask[120:240]=False
  elif name=='missing_half':mask[:128]=False
  elif name=='outlier_recent':s[252]+=direction*80*a
  elif name=='outlier_old':s[100]+=direction*80*a
  elif name=='quantized':s=np.round(s/5)*5
  elif name=='tiny_moves':s*=.0005
  elif name=='large_moves':s*=25
 else:raise ValueError(name)
 anchor=(1.15,100.,4000.,100000.)[i%4]
 # Normalize exactly to base last level (including paired futures).
 full=anchor*np.exp((s-s[255])/10000)
 x=full[:256].copy();x[~mask]=np.nan
 return x,full[256:]
def baseline(x):
 p=x[-1];obs=np.isfinite(x);z=np.log(x/p)*10000
 # OLS local log-price slope, anchored at last observation.
 a=np.arange(256)[-20:];v=z[-20:];good=np.isfinite(v)
 slope=np.polyfit(a[good],v[good],1)[0] if good.sum()>=2 else 0
 linear=p*np.exp(slope*H/10000)
 # Estimate seasonal lag from causal pairwise differences (no future). Forecast repeated lag pattern.
 scores=[]
 for lag in range(4,65):
  u=z[-128:];v=z[-128-lag:-lag];g=np.isfinite(u)&np.isfinite(v)
  if g.sum()>=32:scores.append((float(np.mean(abs(u[g]-v[g]))),lag))
 lag=min(scores)[1] if scores else 20
 cyc=np.array([x[256-lag+(j%lag)] for j in range(20)])
 cyc=np.where(np.isfinite(cyc),cyc,p)
 return np.stack([np.repeat(p,20),linear,cyc])
def safe(a,b):return float(a/b) if b else None
def summarize(x,y,q,base):
 p=x[:,-1]; med=q[:,:,10];err=(med-y)/p[:,None]*10000;be=(base-y[:,None,:])/p[:,None,None]*10000
 actual=np.sign((y-p[:,None])/p[:,None]);pred=np.sign((med-p[:,None])/p[:,None])
 # Treat moves below 1e-5 bps as numerically flat.
 actual[np.abs((y-p[:,None])/p[:,None])*10000<1e-5]=0
 pred[np.abs((med-p[:,None])/p[:,None])*10000<1e-5]=0
 out={}
 for h in CHECK:
  k=h-1;mae=float(np.mean(abs(err[:,k])));bl=np.mean(abs(be[:,:,k]),axis=0);valid=actual[:,k]!=0
  out[str(h)]=dict(mae_bps=mae,rmse_bps=float(np.sqrt(np.mean(err[:,k]**2))),bias_bps=float(np.mean(err[:,k])),baseline_bps=bl.tolist(),skill=safe(bl[0]-mae,bl[0]),direction=safe(np.sum(pred[valid,k]==actual[valid,k]),int(valid.sum())),direction_n=int(valid.sum()),flat_rate=float(np.mean(pred[:,k]==0)),coverage50=float(np.mean((y[:,k]>=q[:,k,5])&(y[:,k]<=q[:,k,15]))),coverage90=float(np.mean((y[:,k]>=q[:,k,1])&(y[:,k]<=q[:,k,19]))),width90_bps=float(np.mean((q[:,k,19]-q[:,k,1])/p*10000)))
 # Whole first-five path metric; no independent-sample claim.
 five=np.mean(np.abs(err[:,:5]));b5=np.mean(np.abs(be[:,:,:5]),axis=(0,2))
 return dict(horizons=out,first5_mae_bps=float(five),first5_baselines_bps=b5.tolist(),first5_skill=safe(b5[0]-five,b5[0]),first5_direction=safe(np.sum((pred[:,:5]==actual[:,:5])&(actual[:,:5]!=0)),np.sum(actual[:,:5]!=0)))
def main():
 model=LongTimestral(P+'timestral-5m.onnx');results={};paired_x=None;paired_q=None;tim=[];contexts=0
 for name in NAMES:
  xy=[generate(name,i) for i in range(N)];x=np.array([a for a,b in xy]);y=np.array([b for a,b in xy]);b=np.array([baseline(a) for a in x])
  if name in GROUPS['unannounced'] and paired_x is not None:
   assert np.array_equal(x,paired_x,equal_nan=True)
   q=paired_q.copy()
  else:
   qs=[]
   for j in range(0,N,16):
    st=time.perf_counter();qs.append(model.predict(x[j:j+16],20));tim.append(time.perf_counter()-st)
   q=np.concatenate(qs).astype(float);contexts+=N
   if name in GROUPS['unannounced']:paired_x=x.copy();paired_q=q.copy()
  r=summarize(x,y,q,b);p=x[0,-1];r['example']=dict(last=float(p),actual_bps=((y[0]/p-1)*10000).tolist(),median_bps=((q[0,:,10]/p-1)*10000).tolist(),lower_bps=((q[0,:,1]/p-1)*10000).tolist(),upper_bps=((q[0,:,19]/p-1)*10000).tolist())
  r['n']=N;results[name]=r;print(name,round(r['first5_mae_bps'],4),r['first5_skill'],flush=True)
  (OUT/'results.json').write_text(json.dumps(dict(seed=SEED,replicates=N,groups=GROUPS,contexts=contexts,scenario_paths=len(results)*N,median_batch_ms=float(np.median(tim)*1000),results=results),indent=2,allow_nan=False))
if __name__=='__main__':main()
