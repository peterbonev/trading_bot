"""R57 causal XAU/USD H1 research replay. No order execution.
Usage: python r57_fibonacci_gate_benchmark.py xauusd_raw_spread_h1.csv
Source: https://github.com/sepaulresearch/market-datasets
"""
import csv,sys,datetime as dt,json,statistics as st,hashlib
from pathlib import Path
RATIOS=(.236,.382,.5,.618,.786)
ARMS=('FIB','FIB_BB','FIB_BB_MACD','FIB_BB_RSI','FIB_BB_MOM','FIB_BB_ALL','FIB_BB_ALL_SLOPE','TURN_MACD','TURN_RSI','TURN_MOM','TURN_ALL')
def run(path):
 raw=Path(path).read_bytes()
 a=[(dt.datetime.fromisoformat(x['time']),*[float(x[k]) for k in ('open','high','low','close')]) for x in csv.DictReader(raw.decode().splitlines())]
 assert all(x[0]<y[0] for x,y in zip(a,a[1:]))
 assert all(0<x[3]<=min(x[1],x[4])<=max(x[1],x[4])<=x[2] for x in a)
 p=[]; out=[]; e12=e26=a[0][4]; sig=0.; atr=None; ag=al=None; tr=[]; gains=[];loss=[]; last_hist=0.
 start=dt.datetime(2026,6,3);end=dt.datetime(2026,10,1)
 eligible=0
 for i in range(1,len(a)-1):
  t,o,h,l,c=a[i];pc=a[i-1][4];delta=c-pc
  e12+=(c-e12)*2/13;e26+=(c-e26)*2/27;mac=e12-e26;sig+=(mac-sig)*.2;hist=mac-sig; slope=hist-last_hist;last_hist=hist
  v=max(h-l,abs(h-pc),abs(l-pc));g=max(delta,0);lossv=max(-delta,0)
  if i<=14:
   tr.append(v);gains.append(g);loss.append(lossv)
   if i==14:atr=st.mean(tr);ag=st.mean(gains);al=st.mean(loss)
  else:atr=(13*atr+v)/14;ag=(13*ag+g)/14;al=(13*al+lossv)/14
  if i>=4:
   j=i-2; neighbors=(a[j-2],a[j-1],a[j+1],a[j+2]);H=all(a[j][2]>x[2] for x in neighbors);L=all(a[j][3]<x[3] for x in neighbors)
   if H!=L:
    kind=1 if H else -1; price=a[j][2] if H else a[j][3]
    if not p or p[-1][1]!=kind:p.append((j,kind,price))
    elif kind*(price-p[-1][2])>0:p[-1]=(j,kind,price)
  if i<100 or not(start<=a[i+1][0]<end) or a[i+1][0]-t!=dt.timedelta(hours=1) or a[i+1][4]==c:continue
  eligible+=1
  if len(p)<2 or atr<=0:continue
  k,d,ext=p[-1];j,_,origin=p[-2];span=d*(ext-origin)
  if not (span>=2*atr and k<i and j<k):continue
  if any(d*(z[3 if d==1 else 2]-origin)<=0 for z in a[k+1:i+1]):continue
  tol=.15*atr; ratio=d*(ext-c)/span
  if not 0<ratio<1:continue
  levels=[(r,ext-d*r*span) for r in RATIOS]
  touched=[(r,q) for r,q in levels if l<=q+tol and h>=q-tol and d*(c-q)>0 and d*(c-pc)>0]
  if not touched:continue
  r,q=min(touched,key=lambda x:(abs(c-x[1]),x[0]))
  if abs(c-q)>.5*atr:continue
  closes=[x[4] for x in a[i-19:i+1]];mid=st.mean(closes);sd=st.pstdev(closes);bb=(c-(mid-2*sd))/(4*sd) if sd else .5
  bbpass=(0<=bb<=.5 if d==1 else .5<=bb<=1)
  rsi=100 if al==0 and ag>0 else 50 if al==0 else 100-100/(1+ag/al)
  mom=(c/a[i-12][4]-1)*10000
  pg=(14*ag-g)/13; pl=(14*al-lossv)/13
  prev_rsi=100 if pl<=0 and pg>0 else 50 if pl<=0 else 100-100/(1+pg/pl)
  prev_mom=(pc/a[i-13][4]-1)*10000
  turn_macd=d*slope>0
  turn_rsi=d*(rsi-prev_rsi)>0 and (30<=rsi<=65 if d==1 else 35<=rsi<=70)
  turn_mom=d*(mom-prev_mom)>0
  m=d*hist>0; rs=(50<rsi<=70 if d==1 else 30<=rsi<50);mo=d*mom>0;sl=d*slope>0
  flags=(True,bbpass,bbpass and m,bbpass and rs,bbpass and mo,bbpass and m and rs and mo,bbpass and m and rs and mo and sl,bbpass and turn_macd,bbpass and turn_rsi,bbpass and turn_mom,bbpass and turn_macd and turn_rsi and turn_mom)
  y=1 if a[i+1][4]>c else -1; gross=d*(a[i+1][4]/a[i+1][1]-1)*10000
  out.append(dict(t=str(a[i+1][0]),day=(a[i+1][0]-start).days,d=d,y=y,level=r,price=q,ratio=ratio,atr=atr,macd_hist=hist,macd_slope=slope,rsi=rsi,rsi_delta=rsi-prev_rsi,momentum_bps=mom,momentum_delta=mom-prev_mom,bb_pct=bb,flags=flags,gross=gross))
 def stat(rows):
  n=len(rows);v=[x['gross']-1 for x in rows];correct=sum(x['d']==x['y'] for x in rows)
  return dict(n=n,correct=correct,acc=correct/n if n else None,long=sum(x['d']==1 for x in rows),long_correct=sum(x['d']==x['y']==1 for x in rows),short=sum(x['d']==-1 for x in rows),short_correct=sum(x['d']==x['y']==-1 for x in rows),net1=st.mean(v) if n else None,net5=st.mean(v)-4 if n else None)
 report=dict(sha=hashlib.sha256(raw).hexdigest(),eligible=eligible,arms={},levels={},research_only=True)
 for z,name in enumerate(ARMS):
  rows=[x for x in out if x['flags'][z]]
  report['arms'][name]={'all':stat(rows),'periods':[stat([x for x in rows if lo<=x['day']<hi]) for lo,hi in ((0,30),(30,60),(60,120))]}
  report['levels'][name]={str(r):stat([x for x in rows if x['level']==r]) for r in RATIOS}
 print(json.dumps(report,separators=(',',':')))
 Path('r57_rows.json').write_text(json.dumps(out))
 return report
if __name__=='__main__':run(sys.argv[1])
