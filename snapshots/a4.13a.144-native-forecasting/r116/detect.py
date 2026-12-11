"""Research only: compare predeclared warning rules on identical eligible hourly origins."""
import sys, json, os, datetime as dt, collections as C
from pathlib import Path
import numpy as np
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from r115.diagnostic import load, aggregate, infer, instant, START, END, P
from r97.replay import schedule, indicators
from r88_trend_oracle import TrendTimestralCPU, Controller, Policy
H=dt.timedelta(hours=1); begin=instant(START); end=instant(END); split=dt.datetime(2025,11,1,tzinfo=dt.timezone.utc)
OUT=Path(os.environ.get('R116_OUTPUT_DIR','/tmp/timestral-r116')); OUT.mkdir(parents=True,exist_ok=True)
RULES=('r88_original','r88_single_075','r88_single_050','r88_single_025','r88_single_000','median_final_025','median_final_000','recent_move_025','never_warn')
POLICIES={'r88_original':Policy(),'r88_single_075':Policy(confirmation_updates=1),'r88_single_050':Policy(warning_atr=.5,weakening_atr=.25,confirmation_updates=1),'r88_single_025':Policy(warning_atr=.25,weakening_atr=.125,confirmation_updates=1),'r88_single_000':Policy(warning_atr=0.,weakening_atr=0.,confirmation_updates=1)}
def div(a,b):return a/b if b else None
def metrics(rows,rule,label):
 tp=fp=tn=fn=0
 for r in rows:
  p=r['alerts'][rule]; y=r[label]
  if p and y:tp+=1
  elif p:fp+=1
  elif y:fn+=1
  else:tn+=1
 return dict(n=len(rows),events=tp+fn,alerts=tp+fp,tp=tp,fp=fp,tn=tn,fn=fn,precision=div(tp,tp+fp),recall=div(tp,tp+fn),false_positive_rate=div(fp,fp+tn),f1=div(2*tp,2*tp+fp+fn),balanced_accuracy=(tp/(tp+fn)+tn/(tn+fp))/2 if tp+fn and tn+fp else None)
def auc(rows,label,score):
 a=sorted((score(r),r[label]) for r in rows); n=sum(y for _,y in a); m=len(a)-n
 if not n or not m:return None
 total=0.; neg=0; i=0
 while i<len(a):
  j=i+1
  while j<len(a) and a[j][0]==a[i][0]:j+=1
  pos=sum(y for _,y in a[i:j]); g=j-i-pos; total+=pos*(neg+g/2);neg+=g;i=j
 return total/(n*m)
def results(rows):
 out={}
 for name,subset in [('development',[r for r in rows if r['at']<split.isoformat()]),('holdout',[r for r in rows if r['at']>=split.isoformat()]),('all',rows)]:
  out[name]={lab:{rule:metrics(subset if lab=='adverse_move' else [r for r in subset if r['current_h1_regime']==r['direction']],rule,lab) for rule in RULES} for lab in ('adverse_move','ema_flip')}
 return out
def run(symbol,model):
 b,digest=load(symbol); _,frames=aggregate(b); bars={k:frames[k] for k in ('H1','H4','D1')}
 orig=list(schedule(bars,START-24*3600000,END)); pred,lat=infer(model,frames,orig)
 # H1 indicator map indexed by bar OPEN time; t-H is latest completed bar at t.
 ind=indicators(bars['H1']); close={t:v[3] for t,v in bars['H1'].items()}
 allrows={}; coverage={}; directional={}; detail=[]; auc_results={}
 for mode in ('D1_H4','H1_only'):
  ctl={k:Controller(p) for k,p in POLICIES.items()}; rows=[]; cov=C.Counter()
  for r in orig:
   t=r['at']; h=ind.get(t-H); d=r['direction'] if mode=='D1_H4' else h[2] if h else 0
   p,atr=(h[0],h[1]) if h else (None,None); q=pred['H1'].get(t); g=pred['H4'].get(t)
   warns={k:v.update(t,d,p or 0.,atr or 0.,q,g).state=='REVERSAL_WARNING' for k,v in ctl.items()}
   if not begin<=t<end:continue
   cov['origins']+=1
   if not d or p is None or not atr or atr<=0:cov['no_current_trend_or_atr']+=1;continue
   if q is None:cov['no_model_context']+=1;continue
   # Target: four fully observed future hours, within each evaluation partition.
   boundary=split if t<split else end
   if t+4*H>boundary or any(t+i*H not in close or t+i*H not in ind for i in range(4)):
    cov['missing_future_or_boundary']+=1;continue
   # For matched momentum baseline require immediately previous observed close.
   if t-2*H not in close:cov['missing_previous_hour']+=1;continue
   fut=np.array([close[t+i*H] for i in range(4)])
   adv=d*(fut-p)/atr; forecast=d*(q[:,10]-p)/atr
   # Sustained adverse movement is an operational target, not proof of structural reversal.
   adverse=bool(np.all(adv[-2:]<=-.5))
   # Independent observed EMA regime is opposite at both future H1 closes 3 and 4.
   flip=all(ind[t+i*H][2]==-d for i in (2,3))
   warns.update(median_final_025=bool(forecast[-1]<=-.25),median_final_000=bool(forecast[-1]<0),recent_move_025=bool(d*(p-close[t-2*H])/atr<=-.25),never_warn=False)
   rows.append(dict(at=t.isoformat(),direction=d,current_h1_regime=h[2],adverse_move=adverse,ema_flip=flip,alerts=warns,actual_adverse=adv.tolist(),forecast_adverse=forecast.tolist()))
  coverage[mode]=dict(cov,scored=len(rows));allrows[mode]=results(rows)
  # directional accuracy and persistence baseline on same eligible sample, by horizon
  directional[mode]={}
  for period,subset in [('all',rows),('holdout',[r for r in rows if r['at']>=split.isoformat()])]:
   directional[mode][period]={}
   for i in range(4):
    a=[r for r in subset if r['actual_adverse'][i]!=0]
    directional[mode][period][str(i+1)]=dict(n=len(a),model=div(sum((r['forecast_adverse'][i]>0)==(r['actual_adverse'][i]>0) and r['forecast_adverse'][i]!=0 for r in a),len(a)),trend_persistence=div(sum(r['actual_adverse'][i]>0 for r in a),len(a)))
  auc_results[mode]={}
  for period,subset in [('development',[r for r in rows if r['at']<split.isoformat()]),('holdout',[r for r in rows if r['at']>=split.isoformat()]),('all',rows)]:
   auc_results[mode][period]={}
   for lab in ('adverse_move','ema_flip'):
    ss=subset if lab=='adverse_move' else [r for r in subset if r['current_h1_regime']==r['direction']]
    auc_results[mode][period][lab]={'final_median':auc(ss,lab,lambda r:-r['forecast_adverse'][-1]),'both_final_medians':auc(ss,lab,lambda r:-max(r['forecast_adverse'][-2:]))}
  detail.extend(dict(r,mode=mode) for r in rows)
 print(symbol,coverage,flush=True)
 with (OUT/(symbol+'_origins.json')).open('w') as f:json.dump(detail,f,allow_nan=False)
 return dict(symbol=symbol,archive_sha256=digest,coverage=coverage,metrics=allrows,direction_accuracy=directional,latency=lat,auc=auc_results)
if __name__=='__main__':
 model=TrendTimestralCPU(P+'timestral-5m.onnx')
 output=[]
 for s in ('eurusd','xauusd'):
  output.append(run(s,model))
  (OUT/'results.json').write_text(json.dumps(output,indent=2,allow_nan=False))
