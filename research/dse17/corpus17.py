from corpus import *
def make_variant(seed,n,shift=False,hard=False):
 r=np.random.default_rng(seed);labels=np.resize(np.arange(11),n);r.shuffle(labels);side=r.choice([-1.,1.],n);vol=r.uniform(.65,1.5,n)*(1.2 if shift else 1);amp=r.uniform(.55,1.45,n);noise=(np.interp(r.random((n,HIST+FUT)),[0,.5,.75,.9,.95,.99,.999,1.],[0,*Q,30.])*r.choice([-1.,1.],(n,HIST+FUT))).astype(np.float32);x=noise*vol[:,None];x[:,:HIST]+=side[:,None]*r.uniform(.12,.65,n)[:,None]*vol[:,None]
 spread=np.maximum(.25,r.lognormal(.05,.4,(n,24)));volume=r.lognormal(0,.35,(n,24));rel=np.clip(r.normal(.80,.10,(n,24,3)),0,1);pred=side[:,None,None]*np.ones((n,24,3))*.45+r.normal(0,.32,(n,24,3));t=np.arange(60);hidden=r.random(n)<(.16 if shift else .10);strength=r.uniform(.35,.8,n) if hard else np.ones(n)
 for i,m in enumerate(labels):
  d=side[i];v=vol[i];a=amp[i]*v*strength[i];p=x[i,HIST-60:HIST];f=x[i,HIST:];k=r.uniform(.55,1.45)
  if m==0:
   f+=d*v*r.uniform(.05,.75)
   if r.random()<.30:p[-r.integers(3,14):]-=d*a*r.uniform(1,4)
   # Benign transient counterpart to each critical family.
   c=r.integers(0,5)
   if c==0:
    j=int(r.integers(4,17));p[-j:]-=d*a*r.uniform(.8,2.4)
   if c==1:
    j=int(r.integers(8,24));p[-j:]+=d*a*np.linspace(0,r.uniform(.5,2.),j)
   if c==2:
    j=int(r.integers(1,5));rel[i,-j:]*=r.uniform(.45,.85);pred[i,-j:]=r.normal(0,.35,(j,3))
  elif m==1:
   j=int(r.integers(22,44));p[:j]+=d*a*r.uniform(.55,1.05);p[j:]-=d*a*np.linspace(.4,r.uniform(1.9,3.0),60-j);f-=d*a*k*1.35
  elif m==2:
   p+=d*a*(np.linspace(.1,1.,60)**r.uniform(.7,1.6))*r.uniform(2.0,3.0);f+=d*a*k*1.7
  elif m==3:p[-r.integers(2,7):]-=d*a*r.uniform(5,12);f-=d*a*k*r.uniform(.3,1.9);spread[i,-3:]*=r.uniform(1.4,3.2);volume[i,-3:]*=2
  elif m==4:p[-45:-25]-=d*a*3.5;p[-25:]-=d*a*1.8;f-=d*a*k*1.7;spread[i,-9:]*=1.8;volume[i,-9:]*=2
  elif m==5:p[-55:-25]-=d*a*3.;p[-25:]*=.45;f*=.65;f+=r.choice([-1,1])*a*.25;spread[i,-8:-3]*=1.6
  elif m==6:p[-55:-22]-=d*a*3.;p[-22:]+=d*a*np.linspace(.8,4,22);f+=d*a*k*1.6;volume[i,-4:]*=2
  elif m==7:
   period=r.uniform(5,12);p+=d*a*3.6*np.sin(t/period*2*np.pi+r.uniform(0,6.28));f+=a*3.5*np.sin(t/period*2*np.pi+r.uniform(0,6.28));pred[i,-12:]*=r.choice([-1,1],(12,3));rel[i,-12:]*=.72
  elif m==8:
   j=int(r.integers(7,18));f*=2;f+=r.choice([-1,1])*a*.12;pred[i,-j:]=r.normal(0,r.uniform(.4,.7),(j,3));rel[i,-j:]*=r.uniform(.3,.78)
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
