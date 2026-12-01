#!/usr/bin/env python3
"""Reconstruct original frozen R172 cohort. Trusted data-preparation process only.
No network, inference or trading. Python standard library.
"""
import argparse, collections, datetime as dt, hashlib, json, math, os, zipfile
from pathlib import Path
M=60000
H=60*M
START=int(dt.datetime(2025,9,3,tzinfo=dt.timezone.utc).timestamp()*1000)
END=int(dt.datetime(2026,1,1,tzinfo=dt.timezone.utc).timestamp()*1000)
ARCHIVES={
 'eurusd':'b7c23d20b9577588a8b13508d58fedbe487e569b7b8b5dd368bd1d2b61115de0',
 'gbpusd':'7b69c334eadd10568168634cff3ca37b06e5fb9057db4da9b590e2ef2034854e',
 'xauusd':'dd0b4dc6983c07fafd89ba83b0c7f514aa16977654eaeb4c9fc8884ed359d98e'}
EXPECTED={
 'blind_inputs.jsonl':'4223f880eabdb624b055370b499c7702d0313142fbc4958f6d2dc74e23db418c',
 'sealed_outcomes.jsonl':'62d538b346459bb9f1cf0c7af6c656cc87a9997283ef4ae8de5a950fadc79ff6'}
COUNTS={'eurusd':(4098,31),'gbpusd':(3912,21),'xauusd':(4644,15)}
def sha(b):return hashlib.sha256(b).hexdigest()
def sign(x):return int(x>0)-int(x<0)
def slope(x):
 m=(len(x)-1)/2
 return sum((i-m)*v for i,v in enumerate(x))
def load(path,s):
 if sha(path.read_bytes())!=ARCHIVES[s]:raise ValueError(s+' archive hash mismatch')
 b={};prev=-1;dup=set();rev=[]
 tz=dt.timezone(dt.timedelta(hours=-5))
 with zipfile.ZipFile(path) as z,z.open(next(n for n in z.namelist() if n.endswith('.csv'))) as f:
  for line in f:
   a=line.decode().strip().split(';')
   t=int(dt.datetime.strptime(a[0],'%Y%m%d %H%M%S').replace(tzinfo=tz).timestamp()*1000)
   v=tuple(map(float,a[1:5]))
   if t%M or not all(math.isfinite(x) for x in v) or not 0<v[2]<=min(v[0],v[3])<=max(v[0],v[3])<=v[1]:raise ValueError('invalid OHLC')
   if t<=prev:rev.append((t,prev))
   if t in b:dup.add(t)
   prev=t;b[t]=v
 bad={t//H*H for t in dup};bad.update(t//H*H for t,_ in rev);bad.update(p//H*H for _,p in rev)
 if len(dup)!=60 or len(bad)!=1:raise ValueError('unexpected timestamp anomaly')
 return {t:v for t,v in sorted(b.items()) if t//H*H not in bad}
def closes(b,frame):
 if frame==1:return {t:v[3] for t,v in b.items()}
 step=frame*M;counts=collections.Counter();last={}
 for t,v in b.items():
  k=t//step*step;counts[k]+=1;last[k]=v[3]
 return {k:v for k,v in last.items() if counts[k]==frame}
def reconstruct(data):
 inputs=[];outcomes=[]
 for s in sorted(ARCHIVES):
  b=load(data/(s+'.zip'),s)
  for frame in (1,5):
   step=frame*M;cl=closes(b,frame);eligible=[]
   for t in range(((START+20*step-1)//(20*step))*(20*step),END-20*step+1,20*step):
    if t//step%20:continue
    p=[cl.get(t-j*step) for j in range(256,0,-1)]
    if None in p or not sign(slope(p[-20:])):continue
    f=[cl.get(t+j*step) for j in range(20)]
    if None in f:continue
    eligible.append(t)
   if len(eligible)!=COUNTS[s][frame==5]:raise ValueError(f'{s} M{frame} eligible count mismatch {len(eligible)}')
   n=min(64,len(eligible));ts=[eligible[(2*i+1)*len(eligible)//(2*n)] for i in range(n)]
   for t in ts:
    p=[cl[t-j*step] for j in range(256,0,-1)];f=[cl[t+j*step] for j in range(20)];d=sign(slope(p[-20:]));price=p[-1]
    for h in range(15,21):
     ev=dict(frame_minutes=frame,horizon=h,past_trend='UP' if d>0 else 'DOWN',close_bps=[round(10000*math.log(x/price),6) for x in p])
     digest=sha(json.dumps(ev,sort_keys=True,separators=(',',':')).encode());cid=sha(f'{s}:{frame}:{t}:{h}'.encode());future=f[:h]
     reversal=sign(slope([price]+future))==-d and all(sign(x-price)==-d for x in future[-3:])
     inputs.append(dict(id=cid,evidence=ev,sha256=digest))
     outcomes.append(dict(id=cid,symbol=s,frame=frame,at=t,horizon=h,direction=sign(future[-1]-price),reversal=reversal,actual_bps=(future[-1]/price-1)*10000))
   print(s,'M'+str(frame),len(eligible),'eligible',n,'selected',flush=True)
 if len(inputs)!=1554 or len(outcomes)!=1554 or len({r['id'] for r in inputs})!=1554:raise ValueError('cohort count or identity mismatch')
 return {'blind_inputs.jsonl':inputs,'sealed_outcomes.jsonl':outcomes}
def main():
 ap=argparse.ArgumentParser(description=__doc__)
 ap.add_argument('--archives',required=True,type=Path,help='directory containing eurusd.zip, gbpusd.zip, xauusd.zip')
 ap.add_argument('--out',required=True,type=Path,help='new output directory')
 a=ap.parse_args()
 if a.out.exists():ap.error('output directory already exists; will not overwrite')
 rows=reconstruct(a.archives)
 files={name:''.join(json.dumps(r,separators=(',',':'))+'\n' for r in rs).encode('utf-8') for name,rs in rows.items()}
 for name,b in files.items():
  digest=sha(b);print(name,digest,flush=True)
  if digest!=EXPECTED[name]:raise SystemExit('COHORT_HASH_HOLD: no output files written')
 a.out.mkdir(mode=0o700,parents=True,exist_ok=False)
 for name,b in files.items():
  fd=os.open(a.out/name,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600)
  with os.fdopen(fd,'wb') as f:f.write(b)
 print('EXACT_COHORT_PASS: both original SHA-256 digests verified; 1554 assessments per task')
if __name__=='__main__':main()
