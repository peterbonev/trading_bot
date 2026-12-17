import os
for k in ['OPENBLAS_NUM_THREADS','OMP_NUM_THREADS','MKL_NUM_THREADS']:os.environ[k]='2'
from corpus import *
from sklearn.metrics import roc_auc_score
import time,copy
R=P.parent/'recovered/dse8/dse8'; D=P.parent/'recovered/dse7/dse7'
N=np.load(P/'norm3.npz');mu=N['mean'];sd=N['scale'];PARAMS=sum((a+1)*b for a,b in zip(W,W[1:]))
assert PARAMS==169392
def load_model(f):
 w=np.fromfile(f,dtype='<f8');assert len(w)==PARAMS
 out=[];pos=0
 for a,b in zip(W,W[1:]):
  p=w[pos:pos+(a+1)*b].reshape(b,a+1).T.astype(np.float32).copy();out.append(p);pos+=(a+1)*b
 return out
def save_model(m,f):
 np.concatenate([p.T.ravel() for p in m]).astype('<f8').tofile(f)
def forward(m,x,cache=False):
 h=x;layers=[x]
 for i,p in enumerate(m):
  h=h@p[:-1]+p[-1]
  if i<5:h=np.maximum(h,0)
  layers.append(h)
 return layers if cache else h.reshape(-1,4,4)
def sigmoid(z):return 1/(1+np.exp(-np.clip(z,-60,60)))
def target(d,i):
 y=d['y'];flag=np.broadcast_to((d['labels']==i)[:,None],y.shape[:2]);return np.stack([flag,y[:,:,0],y[:,:,1],y.max(2)<=0],2).astype(np.float32)
def loss_grad(o,t,wt):
 # original heads: applicability, fixed buy/sell utility, both-negative risk
 a=o[:,:,0];r=o[:,:,3];y=o[:,:,1:3]-t[:,:,1:3]
 bce=lambda z,v:np.maximum(z,0)-z*v+np.log1p(np.exp(-np.abs(z)))
 w=wt[:,None];loss=(w*bce(a,t[:,:,0])).mean()+.6*np.where(abs(y)<1,.5*y*y,abs(y)-.5).mean()+.25*bce(r,t[:,:,3]).mean()
 g=np.empty_like(o);g[:,:,0]=w*(sigmoid(a)-t[:,:,0])/(len(o)*4);g[:,:,1:3]=.6*np.clip(y,-1,1)/(len(o)*8);g[:,:,3]=.25*(sigmoid(r)-t[:,:,3])/(len(o)*4)
 return float(loss),g.reshape(-1,16)
def fit(m,tr,val,i):
 rng=np.random.default_rng(16000+i);y=target(tr,i);vy=target(val,i);pos=np.flatnonzero(tr['labels']==i);neg=np.flatnonzero(tr['labels']!=i);normal=np.flatnonzero(tr['labels']==0);orig=forward(m,tr['x']);p=sigmoid(orig[:,:,0]).mean(1)
 h=normal[np.argsort(p[normal])[-min(len(pos),len(normal)):]];other=np.setdiff1d(neg,h)
 moments=[np.zeros_like(p) for p in m];var=[np.zeros_like(p) for p in m];best=copy.deepcopy(m);step=0;hist=[];bestloss=1e9
 for ep in range(8):
  ix=np.r_[pos,h,rng.choice(other,len(pos),replace=False)];rng.shuffle(ix)
  for start in range(0,len(ix),256):
   b=ix[start:start+256];l=forward(m,tr['x'][b],True);weights=np.where(tr['labels'][b]==i,1+1.5*(tr['base'][b]<0),np.where(tr['labels'][b]==0,1.3,1.)).astype(np.float32)
   _,g=loss_grad(l[-1].reshape(-1,4,4),y[b],weights);step+=1
   for j in reversed(range(6)):
    p=m[j];gp=np.vstack([l[j].T@g,g.sum(0)]);back=g@p[:-1].T if j else None;moments[j]=.9*moments[j]+.1*gp;var[j]=.999*var[j]+.001*gp*gp;p-=.00025*(moments[j]/(1-.9**step)/(np.sqrt(var[j]/(1-.999**step))+1e-8)+.002*p)
    if j:g=back*(l[j]>0)
  vl,_=loss_grad(forward(m,val['x']),vy,np.where(val['labels']==i,4.,1.).astype(np.float32));hist.append(vl)
  if vl<bestloss:bestloss=vl;best=copy.deepcopy(m);bestep=ep+1
 return best,dict(epochs=8,steps=step,positive=int(len(pos)),hard_normal=int(len(h)),best_epoch=bestep,validation_loss=hist)
def merge(xs):return {k:np.concatenate([x[k] for x in xs]) for k in xs[0]}
def fresh(seed,n,shift=False,hard=False):return prepare(make(seed,n,shift,hard),seed+100000,mu,sd)
def pred(ms,d):
 o=np.stack([forward(m,d['x']) for m in ms],axis=1);return dict(p=sigmoid(o[:,:,:,0]).mean(2),u=o[:,:,:,1:3],risk=sigmoid(o[:,:,:,3]))
def base_metrics(d,admit,actual):
 n=d['labels']==0;c=~n;collapse=d['labels']==8
 return dict(normal_coverage=float(admit[n].mean()),normal_utility=float(actual[n].mean()),disaster_admissions=int(admit[c].sum()),losing_disaster=int((admit&c&(actual<0)).sum()),disaster_utility=float(actual[c].mean()),collapse_admissions=int(admit[collapse].sum()),target_counts=[int((admit&(d['labels']==i)).sum()) for i in range(1,11)],hidden_disaster_admissions=int((admit&c&d['hidden']).sum()),n=int(n.sum()),disaster=int(c.sum()))
def reference(d):return base_metrics(d,d['guard'],d['base'])
def original(d,p):
 # DSE8 original selector: 3 veto families, validated inverse proposal on other families.
 locked=json.loads((P/'structured_locked.json').read_text())['round3'];ts=np.array([locked[n]['threshold'] for n in NAMES[1:]]);edges=np.array([locked[n]['edge'] for n in NAMES[1:]])
 flags=p['p']>=ts;u=p['u'][:,:,:3,:].reshape(-1,10,6);idx=u.argmax(2);ev=np.take_along_axis(u,idx[:,:,None],2)[:,:,0];ad=flags&d['guard'][:,None]&(ev>=edges)&(~np.isin(np.arange(1,11),[5,8,9]));veto=flags[:,[4,7,8]].any(1);w=np.argmax(np.where(ad,ev,-np.inf),1);cell=IDX[:3].reshape(-1)[idx[np.arange(len(w)),w]];chosen=d['full_y'][np.arange(len(w)),cell];actual=np.where(veto,0,np.where(ad.any(1),chosen,d['base']));return base_metrics(d,d['guard']&~veto,actual)
def apply(d,p,t,floor):
 # freeze-first research policy; no opposite trade initiated. No positive override.
 risk=(p['p']>=t).any(1)
 side=d['direction'];u=p['u'][:,:,3,:];ep=np.median(u[np.arange(len(side)),:,side],axis=1)
 admit=d['guard']&~risk&(ep>=floor)
 return base_metrics(d,admit,np.where(admit,d['base'],0))
def calibrate(ds,ps,old):
 # Per-family cut from worst-environment normal-score quantile; independent tuning, then lock.
 rows=[]
 for q in [.985,.99,.993,.995,.997,.998,.999,.9995,1.]:
  t=np.maximum.reduce([np.quantile(p['p'][d['labels']==0],q,axis=0) for d,p in zip(ds,ps)]);t=np.minimum(t+1e-6,1.00001)
  for floor in [-100.,-.35,-.2,-.1,-.05,0.]:
   result=[apply(d,p,t,floor) for d,p in zip(ds,ps)];ref=[reference(d) for d in ds];cov=all(v['normal_coverage']>=.95 for v in result);econ=all(v['normal_utility']>=r['normal_utility'] for v,r in zip(result,ref));safe=all(v['disaster_admissions']<=r['disaster_admissions'] and v['losing_disaster']<=r['losing_disaster'] for v,r in zip(result,old));rows.append(dict(q=q,thresholds=t.tolist(),floor=floor,coverage=cov,economic=econ,safety=safe,scores=result))
 feasible=[r for r in rows if r['coverage']];joint=[r for r in feasible if r['economic'] and r['safety']];cs=[r for r in feasible if r['safety']];ce=[r for r in feasible if r['economic']]
 sel=min(joint or cs or feasible or rows,key=lambda r:(sum(x['losing_disaster'] for x in r['scores']),sum(x['disaster_admissions'] for x in r['scores'])))
 return sel,dict(total=len(rows),coverage=len(feasible),economic=len(ce),safety=len(cs),joint=len(joint))
def main():
 t0=time.time();ms0=[load_model(R/f'round3_{n}.f64') for n in NAMES[1:]]
 # actual recovered training splits, plus fresh weak-pattern training cases.
 tr=merge([prepare(dict(np.load(D/f'{s}.npz')),int.from_bytes(hashlib.sha256(s.encode()).digest()[:4],'little'),mu,sd) for s in ['train','hard_train','mining_train']]+[fresh(16001,3300,True,True)])
 val=fresh(16011,2200,True,True);print('data',len(tr['labels']),len(val['labels']),flush=True)
 M=[];infos={}
 for i,(name,m) in enumerate(zip(NAMES[1:],ms0),1):
  best,info=fit(copy.deepcopy(m),tr,val,i);save_model(best,P/'weights'/f'{name}.f64');M.append(best);infos[name]=info;print('trained',name,info['steps'],info['best_epoch'],flush=True)
 ds=[fresh(16021,4400),fresh(16022,4400,True),fresh(16023,4400,True,True)];ps=[pred(M,d) for d in ds];old=[original(d,pred(ms0,d)) for d in ds];sel,counts=calibrate(ds,ps,old)
 res=dict(architecture=W,parameters=PARAMS,train=len(tr['labels']),validation=len(val['labels']),calibration=sum(len(d['labels']) for d in ds),fit=infos,locked=sel,calibration_counts=counts,tests=[]);(P/'locked.json').write_text(json.dumps(res,indent=2));print('locked',counts,flush=True)
 for seed,shift,hard in [(16031,False,False),(16032,True,False),(16033,True,True)]:
  d=fresh(seed,4400,shift,hard);p=pred(M,d);o=pred(ms0,d);s=apply(d,p,np.array(sel['thresholds']),sel['floor']);row=dict(seed=seed,stress=shift,hard=hard,reference=reference(d),predecessor=original(d,o),new=s,experts={})
  for i,name in enumerate(NAMES[1:],1):
   mask=d['labels']==i;f=p['p'][:,i-1]>=sel['thresholds'][i-1];row['experts'][name]=dict(old_auc=float(roc_auc_score(mask,o['p'][:,i-1])),new_auc=float(roc_auc_score(mask,p['p'][:,i-1])),recall=float(f[mask].mean()),normal_fpr=float(f[d['labels']==0].mean()),positive=int(mask.sum()))
  res['tests'].append(row);print('test',seed,s,flush=True)
  # Small fixed parity witness on independently generated origins
  np.savez_compressed(P/f'parity_{seed}.npz',x=d['x'][:32],out=np.stack([forward(m,d['x'][:32]) for m in M],axis=1))
 res['seconds']=time.time()-t0;(P/'results.json').write_text(json.dumps(res,indent=2))
if __name__=='__main__':main()
