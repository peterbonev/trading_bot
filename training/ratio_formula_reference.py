"""Independent offline TBRATIO2 numerical reference; no NN or trading authority.

All six frames use completed UTC buckets. Recursive state survives scheduled
closures, but resets on a missing scheduled-open minute. No forward filling.
"""
import math
from collections import deque
from itertools import combinations

FRAMES=(1,5,15,30,60,240)
MA=(25,50,100,200)
NAN=float('nan')


def total(values):
    # Sequential binary64 addition, including on Python 3.12+.
    acc=0.
    for value in values:acc+=value
    return acc


def patterns(b):
    def body(x):return abs(x[4]-x[1])
    c=b[-1];o,h,l,v=c[1:];r=h-l
    p=int(r>0 and body(c)<=.1*r)
    if len(b)>=2:
        a=b[-2];p|=2*int(a[4]<a[1] and v>o and o<=a[4] and v>=a[1])
        p|=4*int(a[4]>a[1] and v<o and o>=a[4] and v<=a[1])
    if len(b)>=3:
        a,m=b[-3:-1]
        if body(a)>0 and body(m)<=.3*body(a) and body(c)>=.5*body(a):
            p|=8*int(a[4]<a[1] and v>o and m[4]<=a[4] and v>(a[1]+a[4])/2)
            p|=16*int(a[4]>a[1] and v<o and m[4]>=a[4] and v<(a[1]+a[4])/2)
    if len(b)>=4:
        z=b[-4:]
        p|=128*int(all(x[4]>x[1] for x in z) and all(x[4]<y[4] for x,y in zip(z,z[1:])))
        p|=256*int(all(x[4]<x[1] for x in z) and all(x[4]>y[4] for x,y in zip(z,z[1:])))
    if len(b)>=5:
        a=b[-5]
        if all(x[2]<=a[2] and x[3]>=a[3] for x in b[-4:-1]):
            p|=32*int(a[4]>a[1] and v>o and v>a[2])
            p|=64*int(a[4]<a[1] and v<o and v<a[3])
    return p


class Frame:
    def __init__(self,step):
        self.step=step;self.b=[];self.count=0;self.ema=None
        self.signal=0.;self.macd_n=0;self.w=[[0,0.] for _ in range(6)]
        self.last={};self.bucket=[]
    def wild(self,i,x):
        w=self.w[i]
        if w[0]<14:
            w[0]+=1;w[1]+=x
            if w[0]<14:return NAN
            w[1]/=14
        else:w[1]+=(x-w[1])/14
        return w[1]
    def advance(self,bar):
        prev=self.b[-1] if self.b else None
        self.b=(self.b+[bar])[-200:];b=self.b;n=len(b);self.count+=1
        t,o,h,l,c=bar;old=self.last
        if self.ema is None:self.ema=[c]*3
        else:self.ema=[v+2/(k+1)*(c-v) for v,k in zip(self.ema,(12,26,50))]
        macd=rsi=roc=adx=atr=mean=sd=low=high=NAN;di=regime=0
        if self.count>=26:
            d=self.ema[0]-self.ema[1]
            self.signal=self.signal+.2*(d-self.signal) if self.macd_n else d
            self.macd_n=min(9,self.macd_n+1)
            if self.macd_n==9:macd=d-self.signal
        if n>=13:roc=100*(c/b[-13][4]-1)
        if prev is not None:
            delta=c-prev[4];u=h-prev[2];v=prev[3]-l
            atr=self.wild(0,max(h-l,abs(h-prev[4]),abs(l-prev[4])))
            plus=self.wild(1,u if u>max(v,0) else 0)
            minus=self.wild(2,v if v>max(u,0) else 0)
            g=self.wild(3,max(delta,0));loss=self.wild(4,max(-delta,0))
            if math.isfinite(g):rsi=50 if g==loss==0 else 100 if loss==0 else 100-100/(1+g/loss)
            if math.isfinite(plus):
                di=int(plus>minus)-int(plus<minus)
                adx=self.wild(5,100*abs(plus-minus)/(plus+minus) if plus+minus else 0)
        if self.count>=50:
            regime=1 if self.ema[0]>self.ema[1] and c>self.ema[2] else -1 if self.ema[0]<self.ema[1] and c<self.ema[2] else 0
        if n>=20:
            cc=[x[4] for x in b[-20:]];mean=total(cc)/20;sd=math.sqrt(total((x-mean)*(x-mean) for x in cc)/20)
            low,high=mean-2*sd,mean+2*sd
        momentum=[NAN]*3;cur=(macd,rsi,roc)
        if old and all(math.isfinite(x) for x in (*cur,*old['cur'])):momentum=[x-y for x,y in zip(cur,old['cur'])]
        pivot=None;at=t//(5*self.step)*(5*self.step)
        window=[x for x in b if x[0]<=at][-5:]
        if len(window)==5 and [x[0] for x in window]==list(range(at-4*self.step,at+1,self.step)):
            ph=max(x[2] for x in window);pl=min(x[3] for x in window)
            if ph>pl:
                pp=(ph+pl+window[-1][4])/3;d=ph-pl
                pivot=[pp]+[pp+x*d for x in (.382,.618,1)]+[pp-x*d for x in (.382,.618,1)]
        ma=[total(x[4] for x in b[-k:])/k if n>=k else None for k in MA]
        cross=[]
        for i,j in combinations(range(4),2):
            v=0
            if old and all(x is not None for x in (ma[i],ma[j],old['ma'][i],old['ma'][j])):
                if old['ma'][i]<=old['ma'][j] and ma[i]>ma[j]:v=1
                elif old['ma'][i]>=old['ma'][j] and ma[i]<ma[j]:v=-1
            cross.append(v)
        self.last=dict(cur=cur,atr=atr,adx=adx,di=di,regime=regime,mean=mean,sd=sd,low=low,high=high,
                       momentum=momentum,pivot=pivot,ma=ma,cross=cross,patterns=patterns(b))
    def push(self,bar):
        if self.step==1:self.advance(bar);return
        t=bar[0];end=(t+self.step-1)//self.step*self.step
        if self.bucket and (self.bucket[-1][0]!=t-1 or (self.bucket[-1][0]+self.step-1)//self.step*self.step!=end):self.bucket=[]
        self.bucket.append(bar)
        if t==end:
            x=self.bucket
            if len(x)==self.step and x[0][0]==end-self.step+1:
                self.advance((end,x[0][1],max(z[2] for z in x),min(z[3] for z in x),x[-1][4]))
            self.bucket=[]
    def ratios(self,origin,price):
        a=self.last;t,o,h,l,c=self.b[-1];v=[0.]*55;mask=0
        def put(i,x):
            nonlocal mask
            if math.isfinite(x):v[i]=0. if x==0 else x;mask|=1<<i
        def div(i,x,d):
            if math.isfinite(d) and d>0:put(i,x/d)
        atr=a['atr'];macd,rsi,roc=a['cur']
        put(0,(origin-t)/self.step);div(1,price-c,atr)
        if atr>0:div(2,atr,c)
        if a['sd']>=0 and a['mean']>0:div(3,a['sd'],a['mean']);div(4,c-a['mean'],a['sd'])
        if 0<a['low']<=a['high']:div(5,c-a['low'],atr);div(6,c-a['high'],atr)
        div(7,macd,atr)
        if 0<=rsi<=100:put(8,(rsi-50)/50)
        put(9,roc/100)
        if 0<=a['adx']<=100:put(10,a['adx']/100)
        put(11,a['regime'])
        if math.isfinite(a['adx']):put(12,a['di'])
        div(13,a['momentum'][0],atr);put(14,a['momentum'][1]/100);put(15,a['momentum'][2]/100)
        if a['pivot']:
            for i,p in enumerate(a['pivot']):
                if p>0:div(16+i,c-p,atr)
        for i,p in enumerate(a['ma']):
            if p is not None and p>0:put(23+i,c/p-1)
        for k,(i,j) in enumerate(combinations(range(4),2)):
            x,y=a['ma'][i],a['ma'][j]
            if x is not None and y is not None and x>0 and y>0:
                put(27+k,x/y-1)
                if self.count>MA[j]:put(33+k,a['cross'][k])
        if len(self.b)>=5:
            for i in range(9):put(39+i,(a['patterns']>>i)&1)
        r=h-l;div(48,c-o,r);div(49,h-max(o,c),r);div(50,min(o,c)-l,r);div(51,r,c)
        ret=[]
        for x,y in zip(reversed(self.b[-10:]),reversed(self.b[-11:-1])):
            if x[0]-y[0]!=self.step:break
            ret.append(math.log(x[4]/y[4]))
        if ret:put(52,ret[0])
        if len(ret)>=2:put(53,ret[0]-ret[1])
        if len(ret)==10:div(54,math.sqrt(total(x*x for x in ret[:5])),math.sqrt(total(x*x for x in ret[5:])))
        return mask,tuple(v)


def trailing(bars):
    b=list(bars);out=[]
    for d in FRAMES:
        for i in range(1,241,d):
            x=b[i:i+d];o=math.log(x[0][1]);c=math.log(x[-1][4])
            h=math.log(max(z[2] for z in x));l=math.log(min(z[3] for z in x))
            rv=total(r*r for r in (10000*(math.log(b[k][4])-math.log(b[k-1][4])) for k in range(i,i+d)))
            out.extend((10000*(c-math.log(b[i-1][4])),10000*(c-o),10000*(h-l),
                        10000*(h-max(o,c)),10000*(min(o,c)-l),rv/d))
    return tuple(out)


class Observer:
    def __init__(self,sessions,identity,minimum=50):
        self.open={m+1 for a,b in sessions for m in range(a,b)}
        self.identity=identity;self.minimum=minimum;self.frames=[Frame(d) for d in FRAMES]
        self.ring=deque(maxlen=241);self.last=0;self.dep=0;self.run=0;self.closures=0;self.resets=0
        self.reopened=0;self.closed=0;self.jump=0.;self.close=0.
    def push(self,bar):
        t=bar[0]
        if t not in self.open or t<=self.last:raise ValueError('bar calendar/order')
        if not self.last or t!=self.last+1:
            self.ring.clear();self.run=0
            missing=self.last and any(m in self.open for m in range(self.last+1,t))
            if not self.last or missing:
                if missing:self.resets+=1
                self.frames=[Frame(d) for d in FRAMES];self.dep=t-1;self.reopened=self.closed=0;self.jump=0.
            else:
                self.closures+=1;self.reopened=t;self.closed=t-self.last-1
                self.jump=10000*(math.log(bar[1])-math.log(self.close))
                for f in self.frames:f.bucket=[]
        self.ring.append(bar);self.run+=1;self.last=t;self.close=bar[4]
        for f in self.frames:f.push(bar)
    def packet(self):
        t=self.last
        if len(self.ring)!=241 or any(f.count<self.minimum or f.b[-1][0]!=t//f.step*f.step for f in self.frames):return None
        fields=[f.ratios(t,self.close) for f in self.frames]
        metadata=(self.identity,self.dep,self.run,self.closures,self.resets,self.reopened,self.closed,self.jump,
                  *(f.count for f in self.frames),*(f.b[-1][0]-f.b[-2][0] for f in self.frames))
        return tuple(x[0] for x in fields),tuple(v for x in fields for v in x[1]),trailing(self.ring),metadata

    def trend(self):
        bull=bear=0
        for i in reversed(range(6)):
            f=self.frames[i];a=f.last;macd,rsi,roc=a['cur']
            if not all(math.isfinite(x) for x in (macd,rsi,roc,a['adx'])) or a['adx']<20:continue
            if a['regime']==a['di']==1 and macd>0 and roc>0 and rsi>50:bull|=1<<i
            if a['regime']==a['di']==-1 and macd<0 and roc<0 and rsi<50:bear|=1<<i
        anchor=1 if bull&48==48 else -1 if bear&48==48 else 0
        agree=bull if anchor==1 else bear if anchor==-1 else 0
        depth=0
        while depth<6 and agree&(1<<depth):depth+=1
        return bull,bear,anchor+1,depth


def trend(masks,ratios):
    """Policy from the frozen ratio packet, H4/H1 anchor, M1-up confirmation."""
    bull=bear=0
    for i in reversed(range(6)):
        v=ratios[i*55:(i+1)*55];mask=masks[i]
        required=sum(1<<j for j in (7,8,9,10,11,12))
        if mask&required!=required or v[10]<.2:continue
        if v[11]==v[12]==1 and min(v[7],v[8],v[9])>0:bull|=1<<i
        if v[11]==v[12]==-1 and max(v[7],v[8],v[9])<0:bear|=1<<i
    anchor=1 if bull&48==48 else -1 if bear&48==48 else 0
    agree=bull if anchor==1 else bear if anchor==-1 else 0
    depth=0
    while depth<6 and agree&(1<<depth):depth+=1
    return bull,bear,anchor,depth
