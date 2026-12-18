from train16 import *
d=make(16661,22,True,True)
a=prepare(d,16662,mu,sd)['x']; altered=dict(d)
altered['future']=np.ones_like(d['future'])*100;altered['y']=-d['y'];altered['base']=-d['base'];altered['labels']=(d['labels']+1)%11
b=prepare(altered,16662,mu,sd)['x'];assert np.array_equal(a,b)
rng=np.random.default_rng(16);o=rng.normal(size=(5,4,4));t=rng.normal(size=(5,4,4));t[:,:,0]=(t[:,:,0]>0);t[:,:,3]=(t[:,:,3]>0);w=rng.uniform(.5,2,5)
l,g=loss_grad(o,t,w);err=0
for i in range(o.size):
 a=o.copy();b=o.copy();a.flat[i]+=1e-5;b.flat[i]-=1e-5
 err=max(err,abs((loss_grad(a,t,w)[0]-loss_grad(b,t,w)[0])/2e-5-g.flat[i]))
assert err<1e-8
print('22 outcome-mutation cases PASS; 80 finite-difference loss derivative checks PASS; max error',err)
