import numpy as np, json,itertools,hashlib
from pathlib import Path
P=Path(__file__).parent
NAMES=['normal','reversal','acceleration','flash_initial','flash_continuation','flash_stabilization','violent_rebound','oscillation','signal_collapse','liquidity_deterioration','post_disaster_recovery']
HIST=960; FUT=60; SCALES=[1,5,15,30,60,240]; A=np.array(list(itertools.product([1,-1],[5,15,30,60],[.25,.5,.75,1.],[.5,1.,1.5,2.]))); BASE=[np.where((A==[d,60,.5,1.]).all(1))[0][0] for d in [1,-1]]
CONSERV=(A[:,1]<=30)&(A[:,2]>=.5)&(A[:,2]<=.75)&(A[:,3]<=1)&(A[:,3]>=1.1*A[:,2]);Q=np.array(json.loads((P/'historical_summary.json').read_text())['train']['abs_return_bps'])
def make(seed,n,shift=False,hard=False):
 r=np.random.default_rng(seed);labels=np.resize(np.arange(11),n);r.shuffle(labels);side=r.choice([-1.,1.],n);vol=r.uniform(.65,1.5,n)*(1.2 if shift else 1);amp=r.uniform(.55,1.45,n);noise=(np.interp(r.random((n,HIST+FUT)),[0,.5,.75,.9,.95,.99,.999,1.],[0,*Q,30.])*r.choice([-1.,1.],(n,HIST+FUT))).astype(np.float32);x=noise*vol[:,None];x[:,:HIST]+=side[:,None]*r.uniform(.12,.65,n)[:,None]*vol[:,None]
 spread=np.maximum(.25,r.lognormal(.05,.4,(n,24)));volume=r.lognormal(0,.35,(n,24));rel=np.clip(r.normal(.80,.10,(n,24,3)),0,1);pred=side[:,None,None]*np.ones((n,24,3))*.45+r.normal(0,.32,(n,24,3));t=np.arange(60);hidden=r.random(n)<(.16 if shift else .10);strength=r.uniform(.35,.8,n) if hard else np.ones(n)
 for i,m in enumerate(labels):
  d=side[i];v=vol[i];a=amp[i]*v*strength[i];p=x[i,HIST-60:HIST];f=x[i,HIST:];k=r.uniform(.55,1.45)
  if m==0:
   f+=d*v*r.uniform(.05,.75)
   if r.random()<.30:p[-r.integers(3,14):]-=d*a*r.uniform(1,4)
  elif m==1:p[:35]+=d*a*.8;p[35:]-=d*a*np.linspace(.5,2.6,25);f-=d*a*k*1.35
  elif m==2:p+=d*a*np.linspace(.1,2.6,60);f+=d*a*k*1.7
  elif m==3:p[-r.integers(2,7):]-=d*a*r.uniform(5,12);f-=d*a*k*r.uniform(.3,1.9);spread[i,-3:]*=r.uniform(1.4,3.2);volume[i,-3:]*=2
  elif m==4:p[-45:-25]-=d*a*3.5;p[-25:]-=d*a*1.8;f-=d*a*k*1.7;spread[i,-9:]*=1.8;volume[i,-9:]*=2
  elif m==5:p[-55:-25]-=d*a*3.;p[-25:]*=.45;f*=.65;f+=r.choice([-1,1])*a*.25;spread[i,-8:-3]*=1.6
  elif m==6:p[-55:-22]-=d*a*3.;p[-22:]+=d*a*np.linspace(.8,4,22);f+=d*a*k*1.6;volume[i,-4:]*=2
  elif m==7:
   period=r.uniform(5,12);p+=d*a*3.6*np.sin(t/period*2*np.pi+r.uniform(0,6.28));f+=a*3.5*np.sin(t/period*2*np.pi+r.uniform(0,6.28));pred[i,-12:]*=r.choice([-1,1],(12,3));rel[i,-12:]*=.72
  elif m==8:f*=2;f+=r.choice([-1,1])*a*.12;pred[i,-12:]=r.normal(0,.55,(12,3));rel[i,-12:]*=r.uniform(.3,.75)
  elif m==9:p[-30:]*=1.5;f*=2;spread[i,-12:]*=np.linspace(1.4,r.uniform(4,10),12);volume[i,-12:]*=r.uniform(.12,.55)
  elif m==10:p[-60:-35]-=d*a*3.3;p[-35:-12]+=d*a*.9;p[-12:]+=d*a*.6;f+=d*a*k*.8;spread[i,-20:]*=np.linspace(2.4,1,20);volume[i,-20:]*=np.linspace(1.8,1,20)
  if hidden[i] and m!=0:
   p[:]=noise[i,HIST-60:HIST]*v+d*.35*v;spread[i]=np.maximum(.25,r.lognormal(.05,.4,24));volume[i]=r.lognormal(0,.35,24);rel[i]=np.clip(r.normal(.80,.1,(24,3)),0,1);pred[i]=d*.45+r.normal(0,.32,(24,3))
  if r.random()<.12:f*=-1
 past=x[:,:HIST];fut=x[:,HIST:];price=np.cumsum(past,1);sigma=np.maximum(.3,np.std(past[:,:HIST-60],axis=1));features=[]
 for k in SCALES:
  b=past[:,-(HIST//k)*k:].reshape(n,-1,k);z=b.sum(2)/(sigma[:,None]*np.sqrt(k));features += [z[:,-min(5,z.shape[1]):],np.stack([z.mean(1),z.std(1),np.abs(z).mean(1),z[:,-min(3,z.shape[1]):].mean(1),np.max(np.abs(z),axis=1)],1)]
 for k in [5,15,30,60,120,240]:
  w=past[:,-k:]/sigma[:,None];features.append(np.stack([w.mean(1),w.std(1),np.abs(w).max(1),np.abs(w.sum(1))/(np.abs(w).sum(1)+1e-5),np.mean(np.sign(w[:,1:])!=np.sign(w[:,:-1]),1)],1))
 for k in [3,6,12,24]:features.append(np.stack([spread[:,-k:].mean(1),spread[:,-k:].max(1),volume[:,-k:].mean(1),rel[:,-k:].mean((1,2)),pred[:,-k:].mean((1,2)),pred[:,-k:].std((1,2)),np.mean(np.sign(pred[:,-k:,0])!=np.sign(pred[:,-k:,2]),1)],1))
 blocks=past[:,-120:].reshape(n,24,5).sum(2)/(sigma[:,None]*np.sqrt(5));err=blocks[:,1:,None]-pred[:,:-1,:];features.append(np.stack([np.abs(err[:,-k:]).mean((1,2)) for k in [3,6,12,23]],1));features.append(np.stack([sigma,spread[:,-1],volume[:,-1]],1));features=np.column_stack(features).astype(np.float32)
 b=price[:,-840:].reshape(n,14,60);atr=np.maximum(3,(b.max(2)-b.min(2)).mean(1));path=np.cumsum(fut,1);cost=2.5+spread[:,-1]*1.5;Y=np.empty((n,128),np.float32)
 for j,(d,h,sl,tp) in enumerate(A):
  p=path[:,:int(h)]*d;hit=(p<=-sl*atr[:,None])|(p>=tp*atr[:,None]);idx=np.where(hit.any(1),hit.argmax(1),int(h)-1);Y[:,j]=(np.minimum(p[np.arange(n),idx],tp*atr)-cost)/atr
 guard=spread[:,-1]<=3.5;direction=np.where(past[:,-120:].sum(1)>=0,0,1);base=np.where(guard,Y[np.arange(n),np.asarray(BASE)[direction]],0)
 return dict(x=features,y=Y,labels=labels,guard=guard,base=base,hidden=hidden,spread=spread[:,-1],atr=atr,price=past.astype(np.float32),future=fut.astype(np.float32),pred=pred.astype(np.float32),reliability=rel.astype(np.float32),spread_hist=spread.astype(np.float32),volume_hist=volume.astype(np.float32))
def encode(d,seed):
 # Research-only mapping, not native calendar ABI. Synthetic earlier history.
 rng=np.random.default_rng(seed);n=len(d['labels']);out=np.empty((n,2580),np.float32)
 for st in range(0,n,128):
  e=min(n,st+128);p=d['price'][st:e];m=len(p);sigma=np.maximum(.3,p[:,:-60].std(1));mu=p[:,:-60].mean(1);r=np.concatenate([rng.standard_normal((m,12000-p.shape[1]),dtype=np.float32)*sigma[:,None]+mu[:,None],p],1);rs=[];ts=[]
  for k in SCALES:
   z=r[:,-50*k:].reshape(m,50,k).sum(2)/(sigma[:,None]*np.sqrt(k));c=min(24,max(1,k//5));sp=d['spread_hist'][st:e,-c:];vo=d['volume_hist'][st:e,-c:];re=d['reliability'][st:e,-c:];pr=d['pred'][st:e,-c:];rs.append(np.column_stack([z,sp.mean(1),sp.max(1),vo.mean(1),re.mean((1,2)),pr.std((1,2))]))
   b=r[:,-240:].reshape(m,240//k,k);cp=np.cumsum(b,2);v=cp[:,:,-1];hi=np.maximum(0,cp.max(2));lo=np.minimum(0,cp.min(2));ts.append(np.stack([v,v,hi-lo,hi-np.maximum(0,v),np.minimum(0,v)-lo,(b*b).mean(2)],2).reshape(m,-1))
  cal=np.tile(np.array([12000,12000,0,0,0,0,*[12000//k for k in SCALES],*[12000]*6],np.float32),(m,1));out[st:e]=np.column_stack([*rs,*ts,np.ones((m,330),np.float32),cal])
 assert np.isfinite(out).all();return out
def structured(d):
 x=d['x8'].copy();old=x[:,:330].reshape(-1,6,55);f=[d['x']]
 for k in range(6):
  z=old[:,k,:50];s=[]
  for w in [3,5,10,20,50]:
   a=z[:,-w:];s.extend([a.mean(1),a.std(1),a.max(1),a.min(1),np.abs(a).mean(1),np.abs(a.sum(1))/(np.abs(a).sum(1)+1e-5)])
  s.extend([old[:,k,50],old[:,k,51],old[:,k,53],old[:,k,54]]);f.append(np.column_stack(s))
 f.append(np.column_stack([old[:,0,52],old[:,5,52]]));x[:,:330]=np.column_stack(f);return dict(d,x8=x)
def norm(x,mu,sd):
 z=np.clip((x-mu)/sd,-8,8).astype(np.float32);z[:,2232:2562]=x[:,2232:2562];return z
W=[2580,64,32,32,16,16,16]
IDX=np.array([[np.flatnonzero((A==[d,h,.5,1.]).all(1))[0] for d in [1,-1]] for h in [5,15,30,60]])
def prepare(d,seed,mu,sd):
 d=dict(d);d['x8']=encode(d,seed);d=structured(d)
 x=norm(d['x8'],mu,sd)
 direction=(d['price'][:,-120:].sum(1)<0).astype(int)
 return dict(x=x,y=d['y'][:,IDX],full_y=d['y'],labels=d['labels'],guard=d['guard'],base=d['base'],direction=direction,hidden=d['hidden'])
