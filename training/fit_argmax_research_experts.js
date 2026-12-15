/* Separate OHLC research experts; not ABI2 expert bank or production inference. */
const D=96,H=12,O=16;
const NAMES=['trend','momentum','volatility','fibonacci','candles','wave','confluence','excursion'];
function need(ok,msg){if(!ok)throw Error(msg)}
function rng(seed){let s=seed>>>0;return ()=>{s^=s<<13;s^=s>>>17;s^=s<<5;return (s>>>0)/4294967296}}
function check(rows){need(rows.length>0,'empty fold');for(let i=0;i<rows.length;i++){const r=rows[i];need(r.x.length===D&&r.x.every(Number.isFinite)&&r.y.length===8&&r.mask.length===8&&r.y.every(v=>v.length===O&&v.every(Number.isFinite))&&r.mask.every(v=>v.length===O&&v.every(x=>x===0||x===1))&&Number.isFinite(r.atr_bps)&&r.atr_bps>0&&r.feature_start_ms<r.origin_ms&&r.origin_ms<r.label_end_ms&&(!i||r.origin_ms>rows[i-1].origin_ms),'row contract')}}
function mean(a){return a.reduce((s,v)=>s+v,0)/a.length}
function normalizer(rows){const meanX=Array.from({length:D},(_,j)=>mean(rows.map(r=>r.x[j]))),scale=meanX.map((m,j)=>Math.max(1e-8,Math.sqrt(mean(rows.map(r=>(r.x[j]-m)**2)))));return {mean:meanX,scale}}
function regimeThresholds(train){const a=train.map(r=>r.atr_bps).sort((a,b)=>a-b);return [a[Math.floor(a.length/3)],a[Math.floor(2*a.length/3)]]}
function regime(r,t){return r.atr_bps<t[0]?0:r.atr_bps<t[1]?1:2}
function standard(x,n){return x.map((v,j)=>Math.max(-8,Math.min(8,(v-n.mean[j])/n.scale[j])))}
function forward(w,x){const h=new Float64Array(H),z=new Float64Array(O),off=H*(D+1);
 for(let j=0;j<H;j++){const p=j*(D+1);let a=w[p+D];for(let i=0;i<D;i++)a+=w[p+i]*x[i];h[j]=Math.tanh(a)}
 for(let j=0;j<O;j++){const p=off+j*(H+1);let a=w[p+H];for(let i=0;i<H;i++)a+=w[p+i]*h[i];z[j]=a}return {h,z}}
function metrics(w,rows,n,e,t,which=null){let s=0,b=0,k=0,correct=0,cnt=0,baseCorrect=0;const categorical=[0,2,5,6].includes(e);
 for(const r of rows){if(which!==null&&regime(r,t)!==which)continue;const z=forward(w,r.xx).z;
  for(let j=0;j<O;j++)if(r.mask[e][j]){const v=(r.y[e][j]-n.mean[j])/n.scale[j];s+=(z[j]-v)**2;b+=v*v;k++}
  if(categorical)for(let h=0;h<4;h++){const j=4*h;if(!r.mask[e][j])continue;let p=0,q=0,a=0;for(let i=1;i<3;i++){if(z[j+i]*n.scale[j+i]+n.mean[j+i]>z[j+p]*n.scale[j+p]+n.mean[j+p])p=i;if(n.mean[j+i]>n.mean[j+q])q=i;if(r.y[e][j+i]>r.y[e][j+a])a=i}correct+=Number(p===a);baseCorrect+=Number(q===a);cnt++}
 }
 return {target_count:k,normalized_mse:k?s/k:null,constant_mse:k?b/k:null,skill:b>0?1-s/b:null,categorical_accuracy:cnt?correct/cnt:null,constant_categorical_accuracy:cnt?baseCorrect/cnt:null};
}
function fitOne(train,cal,e,t,{epochs=24,lr=.002,batch=32,seed=701}={}){
 const norm={mean:[],scale:[]};for(let j=0;j<O;j++){const a=train.filter(r=>r.mask[e][j]).map(r=>r.y[e][j]);need(a.length>0,'missing target');const m=mean(a);norm.mean.push(m);norm.scale.push(Math.max(Math.sqrt(mean(a.map(v=>(v-m)**2))),1e-6))}
 const random=rng(seed+e*7919),off=H*(D+1),len=off+O*(H+1),w=new Float64Array(len),m=new Float64Array(len),v=new Float64Array(len);
 for(let j=0;j<H;j++)for(let i=0;i<D;i++)w[j*(D+1)+i]=(random()*2-1)*Math.sqrt(6/(D+H));
 for(let j=0;j<O;j++)for(let i=0;i<H;i++)w[off+j*(H+1)+i]=(random()*2-1)*Math.sqrt(6/(H+O));
 let best=Array.from(w),bestLoss=metrics(w,cal,norm,e,t).normalized_mse,bestEpoch=0,step=0;const history=[bestLoss];
 for(let ep=1;ep<=epochs;ep++){
  const order=train.map((_,i)=>i);for(let i=order.length-1;i>0;i--){const j=Math.floor(random()*(i+1));[order[i],order[j]]=[order[j],order[i]]}
  for(let b=0;b<order.length;b+=batch){const g=new Float64Array(len),size=Math.min(batch,order.length-b);
   for(let ii=b;ii<b+size;ii++){const r=train[order[ii]],{h,z}=forward(w,r.xx),dh=new Float64Array(H),n=r.mask[e].reduce((s,x)=>s+x,0);if(!n)continue;
    for(let j=0;j<O;j++)if(r.mask[e][j]){const p=off+j*(H+1),a=(z[j]-(r.y[e][j]-norm.mean[j])/norm.scale[j])/n;g[p+H]+=a;for(let i=0;i<H;i++){g[p+i]+=a*h[i];dh[i]+=a*w[p+i]}}
    for(let j=0;j<H;j++){const p=j*(D+1),a=dh[j]*(1-h[j]*h[j]);g[p+D]+=a;for(let i=0;i<D;i++)g[p+i]+=a*r.xx[i]}
   }
   step++;const b1=1-.9**step,b2=1-.999**step;for(let i=0;i<len;i++){const a=g[i]/size;m[i]=.9*m[i]+.1*a;v[i]=.999*v[i]+.001*a*a;w[i]-=lr*(m[i]/b1)/(Math.sqrt(v[i]/b2)+1e-8)}
  }
  const loss=metrics(w,cal,norm,e,t).normalized_mse;need(Number.isFinite(loss),'loss');history.push(loss);if(loss<bestLoss){bestLoss=loss;bestEpoch=ep;best=Array.from(w)}
 }
 const training=metrics(best,train,norm,e,t),calibration=metrics(best,cal,norm,e,t),by_regime=[0,1,2].map(r=>metrics(best,cal,norm,e,t,r));
 return {name:NAMES[e],weights:best,target_normalizer:norm,selected_epoch:bestEpoch,history,training,calibration,by_regime,eligible_for_stacking:bestEpoch>0&&calibration.skill>0,production_qualified:false};
}
function campaign(train,cal){
 check(train);check(cal);need(Math.max(...train.map(r=>r.label_end_ms))<Math.min(...cal.map(r=>r.feature_start_ms)),'cross fold dependency');
 const n=normalizer(train),t=regimeThresholds(train),tr=train.map(r=>({...r,xx:standard(r.x,n)})),va=cal.map(r=>({...r,xx:standard(r.x,n)}));
 const counts=a=>[0,1,2].map(i=>a.filter(r=>regime(r,t)===i).length);
 return {schema:'TBRESEARCH_EXPERT_BANK01',scope:'binance_usdm:XAUUSDT:ohlc_research',architecture:[D,H,O],activation:'tanh',layout:'row-major weight+bias',precision:'FP64',seed:701,epochs:24,lr:.002,batch:32,normalizer:n,volatility_thresholds_h1_atr_bps:t,training_counts:counts(tr),calibration_counts:counts(va),train_rows:tr.length,calibration_rows:va.length,fit_end_ms:Math.max(...cal.map(r=>r.label_end_ms)),experts:NAMES.map((_,i)=>fitOne(tr,va,i,t)),native_parity:false,production_qualified:false,test_evaluated:false};
}
if(typeof module!=='undefined')module.exports={campaign};
