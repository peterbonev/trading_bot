from train16 import *
from corpus17 import make_variant

BASE16=P.parent/'DSE16'
def newstream(seed,n,stress=False,hard=False,variant=False):
 raw=(make_variant if variant else make)(seed,n,stress,hard)
 d=prepare(raw,seed+200000,mu,sd)
 d['vol']=np.std(raw['price'][:,:-60],axis=1).astype(np.float32)
 return d
def recovered(s):
 raw=dict(np.load(D/f'{s}.npz'));d=prepare(raw,int.from_bytes(hashlib.sha256(s.encode()).digest()[:4],'little'),mu,sd)
 d['vol']=np.std(raw['price'][:,:-60],axis=1).astype(np.float32)
 return d
def predict_score(m,d):return sigmoid(forward(m,d['x'])[:,:,0]).mean(1)
def valid_score(m,ds,i):
 scores=[predict_score(m,d) for d in ds];rr=[]
 for q in [.985,.99,.995,.999]:
  cut=max(np.quantile(p[d['labels']==0],q) for p,d in zip(scores,ds))
  rs=[float((p[(d['labels']==i)&~d['hidden']]>=cut).mean()) for p,d in zip(scores,ds)]
  rr.append(.65*np.mean(rs)+.35*min(rs))
 return float(np.mean(rr))
def fit17(m,tr,va,i):
 rng=np.random.default_rng(17000+i);y=target(tr,i);pos=np.flatnonzero((tr['labels']==i)&~tr['hidden']);normal=np.flatnonzero(tr['labels']==0);other=np.flatnonzero((tr['labels']!=i)&(tr['labels']!=0));hidden=np.flatnonzero((tr['labels']==i)&tr['hidden'])
 # Training-only strata derive from observed past volatility and direction.
 bins=np.digitize(tr['vol'],np.quantile(tr['vol'][normal],[.25,.5,.75]));group=bins*2+tr['direction'];moments=[np.zeros_like(p) for p in m];var=[np.zeros_like(p) for p in m];step=0;best=None;bestval=-1;hist=[]
 baseline=valid_score(m,va,i);old=copy.deepcopy(m)
 for ep in range(14):
  p=predict_score(m,tr);hbank={};nbank={}
  for k in range(8):
   ix=normal[group[normal]==k]
   assert len(ix)>0
   nbank[k]=ix;hbank[k]=ix[np.argsort(p[ix])[-max(16,len(ix)//3):]]
  # For each positive use a matched normal competitor, preferring current false alarms.
  neg=np.empty(len(pos),int)
  for k in range(8):
   ix=np.flatnonzero(group[pos]==k);base=nbank[k];hard=hbank[k];take=(len(ix)*3)//4
   pairs=np.r_[rng.choice(hard,take,replace=True),rng.choice(base,len(ix)-take,replace=True)];rng.shuffle(pairs);neg[ix]=pairs
  ix=rng.permutation(len(pos))
  for start in range(0,len(ix),96):
   ii=ix[start:start+96];n=len(ii)
   b=np.r_[pos[ii],neg[ii],rng.choice(other,n,replace=False),rng.choice(hidden,max(1,n//5),replace=True)]
   l=forward(m,tr['x'][b],True);o=l[-1].reshape(-1,4,4)
   wt=np.where(tr['labels'][b]==i,1.4+1.6*(tr['base'][b]<0),np.where(tr['labels'][b]==0,2.,1.)).astype(np.float32)
   # Deliberately disguised positives are unobservable; still train utility heads.
   wt[(tr['labels'][b]!=0)&tr['hidden'][b]]=0
   _,g=loss_grad(o,y[b],wt)
   # Pairwise logistic margin on mean applicability logits.
   z=o[:,:,0].mean(1);dz=1.+z[n:2*n]-z[:n];rg=(.85*sigmoid(dz)/n/4).astype(np.float32)
   g[:n,::4]-=rg[:,None];g[n:2*n,::4]+=rg[:,None]
   step+=1
   for j in reversed(range(6)):
    p=m[j];gp=np.vstack([l[j].T@g,g.sum(0)]);back=g@p[:-1].T if j else None;moments[j]=.9*moments[j]+.1*gp;var[j]=.999*var[j]+.001*gp*gp;p-=.0003*(moments[j]/(1-.9**step)/(np.sqrt(var[j]/(1-.999**step))+1e-8)+.002*p)
    if j:g=back*(l[j]>0)
  score=valid_score(m,va,i);hist.append(score)
  if score>bestval:bestval=score;best=copy.deepcopy(m);bestep=ep+1
 return (best if bestval>baseline else old),best,dict(epochs=14,steps=step,observable_positive=len(pos),hidden_positive=len(hidden),normal_negative=len(normal),incumbent_validation=baseline,challenger_validation=bestval,validation_history=hist,best_epoch=bestep,selected='challenger' if bestval>baseline else 'incumbent')
def main():
 t=time.time();tr=merge([recovered('hard_train'),recovered('mining_train')]+[newstream(seed,4400,shift,hard,var) for seed,shift,hard,var in [(17001,False,False,False),(17002,True,True,False),(17003,False,True,True),(17004,True,True,True),(17005,True,False,True)]])
 va=[newstream(17011,4400),newstream(17012,4400,True,True),newstream(17013,4400,True,True,True)]
 print('training',len(tr['labels']),'validation',sum(len(d['labels']) for d in va),flush=True);fitinfo={}
 for i,name in enumerate(NAMES[1:],1):
  old=load_model(BASE16/'weights'/f'{name}.f64');m,best,info=fit17(old,tr,va,i);save_model(m,P/'weights'/f'{name}.f64');save_model(best,P/'challenger'/f'{name}.f64');fitinfo[name]=info
  (P/'training_results.json').write_text(json.dumps(dict(train=len(tr['labels']),validation=sum(len(d['labels']) for d in va),fit=fitinfo,seconds=time.time()-t),indent=2));print(name,info['selected'],info['incumbent_validation'],info['challenger_validation'],info['best_epoch'],flush=True)
if __name__=='__main__':main()
