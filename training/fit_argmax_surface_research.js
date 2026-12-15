/* Deterministic CPU research-only surface NN. No market access, no native export. */
const D=96,H=32,K=128,O=259, SCOPE='binance_usdm:XAUUSDT:ohlc_research';
function need(ok,msg){if(!ok)throw Error(msg)}
function join(features,tensors){
 need(features.length===tensors.length&&features.length>0,'row counts');
 return features.map((f,i)=>{
  const [origin,dict,idx]=tensors[i];need(origin===f.origin_ms&&idx.length===K&&dict[0]===null&&f.x.length===D&&f.x.every(Number.isFinite)&&f.feature_start_ms<f.origin_ms&&f.label_end_ms>f.origin_ms&&(!i||features[i-1].origin_ms<origin),'row identity');
  need(f.action===null||[0,1,2].includes(f.action),'action');
  const cells=idx.map(j=>{need(Number.isInteger(j)&&j>=0&&j<dict.length,'index');const c=dict[j];need(c===null||(Number.isFinite(c[0])&&Number.isFinite(c[1])&&c[0]<=c[1]),'cell');return c});
  return {...f,cells}
 })
}
function rng(seed){let s=seed>>>0;return ()=>{s^=s<<13;s^=s>>>17;s^=s<<5;return (s>>>0)/4294967296}}
function norm(train){
 const mean=Array(D).fill(0),scale=Array(D).fill(0);let n=0,s=0;
 for(const r of train){for(let j=0;j<D;j++)mean[j]+=r.x[j]/train.length;for(const c of r.cells)if(c){s+=((c[0]+c[1])*.5)**2;n++}}
 need(n>0,'no targets');
 for(const r of train)for(let j=0;j<D;j++)scale[j]+=(r.x[j]-mean[j])**2/train.length;
 return {mean,scale:scale.map(x=>Math.max(Math.sqrt(x),1e-8)),gain_scale:Math.max(Math.sqrt(s/n),1)}
}
const sigmoid=x=>x>=0?1/(1+Math.exp(-x)):Math.exp(x)/(1+Math.exp(x));
function softplus(x){return Math.max(x,0)+Math.log1p(Math.exp(-Math.abs(x)))}
function standard(x,n){return x.map((v,j)=>Math.max(-8,Math.min(8,(v-n.mean[j])/n.scale[j])))}
function forward(w,x){
 const h=new Float64Array(H),z=new Float64Array(O),off=H*(D+1);
 for(let j=0;j<H;j++){let p=j*(D+1),v=w[p+D];for(let i=0;i<D;i++)v+=w[p+i]*x[i];h[j]=Math.tanh(v)}
 for(let j=0;j<O;j++){let p=off+j*(H+1),v=w[p+H];for(let i=0;i<H;i++)v+=w[p+i]*h[i];z[j]=v}
 return {h,z}
}
function terms(z,r,n,grad){
 let g=0,e=0,a=0,active=r.cells.filter(c=>c!==null).length;
 for(let j=0;j<K;j++){
  const c=r.cells[j],y=c?1:0,v=z[K+j];
  e+=(softplus(v)-y*v)/K;
  if(grad)grad[K+j]=.5*(sigmoid(v)-y)/K;
  if(c){const lo=c[0]/n.gain_scale,hi=c[1]/n.gain_scale,p=z[j],err=p<lo?p-lo:p>hi?p-hi:0;g+=.5*err*err/active;if(grad)grad[j]=err/active}
 }
 if(r.action!==null){const m=Math.max(...z.slice(256)),ps=Array.from(z.slice(256),v=>Math.exp(v-m)),sum=ps.reduce((s,v)=>s+v,0);a=Math.log(sum)+m-z[256+r.action];if(grad)for(let j=0;j<3;j++)grad[256+j]=.25*(ps[j]/sum-(j===r.action?1:0))}
 return g+.5*e+.25*a
}
function score(w,rows,n){return rows.reduce((s,r)=>s+terms(forward(w,r.xx).z,r,n),0)/rows.length}
function ordered(a,b){need(Math.max(...a.map(r=>r.label_end_ms))<Math.min(...b.map(r=>r.feature_start_ms)),'dependency overlap')}
function fit(train,calibration,{seed=419,epochs=48,lr=.002,batch=32}={}){
 ordered(train,calibration);const n=norm(train),tr=train.map(r=>({...r,xx:standard(r.x,n)})),va=calibration.map(r=>({...r,xx:standard(r.x,n)})),random=rng(seed);
 const off=H*(D+1),len=off+O*(H+1),w=new Float64Array(len),m=new Float64Array(len),v=new Float64Array(len);
 for(let j=0;j<H;j++)for(let i=0;i<D;i++)w[j*(D+1)+i]=(random()*2-1)*Math.sqrt(6/(D+H));
 for(let j=0;j<O;j++)for(let i=0;i<H;i++)w[off+j*(H+1)+i]=(random()*2-1)*Math.sqrt(6/(H+O));
 let best=Array.from(w),bestScore=score(w,va,n),bestEpoch=0,step=0,history=[{epoch:0,train:score(w,tr,n),calibration:bestScore}];
 for(let ep=1;ep<=epochs;ep++){
  const order=tr.map((_,i)=>i);for(let i=order.length-1;i>0;i--){const j=Math.floor(random()*(i+1));[order[i],order[j]]=[order[j],order[i]]}
  for(let b=0;b<order.length;b+=batch){
   const grad=new Float64Array(len),size=Math.min(batch,order.length-b);
   for(let ii=b;ii<b+size;ii++){
    const r=tr[order[ii]],{h,z}=forward(w,r.xx),dz=new Float64Array(O),dh=new Float64Array(H);terms(z,r,n,dz);
    for(let j=0;j<O;j++){const p=off+j*(H+1),a=dz[j];grad[p+H]+=a;for(let i=0;i<H;i++){grad[p+i]+=a*h[i];dh[i]+=a*w[p+i]}}
    for(let j=0;j<H;j++){const p=j*(D+1),a=dh[j]*(1-h[j]*h[j]);grad[p+D]+=a;for(let i=0;i<D;i++)grad[p+i]+=a*r.xx[i]}
   }
   step++;const b1=1-.9**step,b2=1-.999**step;for(let i=0;i<len;i++){const g=grad[i]/size;m[i]=.9*m[i]+.1*g;v[i]=.999*v[i]+.001*g*g;w[i]-=lr*(m[i]/b1)/(Math.sqrt(v[i]/b2)+1e-8)}
  }
  const s=score(w,va,n);need(Number.isFinite(s),'training divergence');history.push({epoch:ep,train:score(w,tr,n),calibration:s});if(s<bestScore){bestScore=s;bestEpoch=ep;best=Array.from(w)}
 }
 const counts=Array(K).fill(0),sums=Array(K).fill(0);
 for(const r of train)for(let j=0;j<K;j++)if(r.cells[j]){counts[j]++;sums[j]+=(r.cells[j][0]+r.cells[j][1])*.5}
 const base={gain:sums.map((v,j)=>counts[j]?v/counts[j]:0),elig:counts.map(v=>v/train.length)};
 return {schema:'TBARGMAXOHLC_SURFACE_NN01',scope:SCOPE,architecture:[D,H,O],activation:'tanh',layout:'hidden then output row-major weight+bias',weights:best,normalizer:n,baseline:base,selected_epoch:bestEpoch,history,seed,epochs,lr,batch,train_rows:train.length,calibration_rows:calibration.length,fit_end_ms:Math.max(...calibration.map(r=>r.label_end_ms)),native_parity:false,production_qualified:false}
}
function predictions(model,rows,baseline=false){
 return rows.map(r=>{
  if(baseline)return {g:model.baseline.gain,e:model.baseline.elig,a:null};
  const z=forward(model.weights,standard(r.x,model.normalizer)).z;
  return {g:Array.from(z.slice(0,K),v=>v*model.normalizer.gain_scale),e:Array.from(z.slice(K,2*K),sigmoid),a:Array.from(z.slice(256)).reduce((best,v,i,a)=>v>a[best]?i:best,0)}
 })
}
function evaluate(model,rows,threshold=0,baseline=false){
 const ps=predictions(model,rows,baseline);let correct=0,actionCorrect=0,actionCount=0,labeled=0,accepted=0,eligible=0,invalid=0,positive=0,matched=0,sum=0,upper=0,mae=0,n=0,maskCorrect=0;
 for(let i=0;i<rows.length;i++){
  const r=rows[i],p=ps[i];let win=-1,best=threshold;
  for(let j=0;j<K;j++){
   const c=r.cells[j];maskCorrect+=Number((p.e[j]>=.5)===Boolean(c));
   if(c){mae+=Math.max(c[0]-p.g[j],p.g[j]-c[1],0);n++}
   if(p.e[j]>=.5&&p.g[j]>best){best=p.g[j];win=j}
  }
  const a=win<0?0:win<64?1:2;
  if(r.action!==null){labeled++;correct+=Number(a===r.action);if(p.a!==null){actionCount++;actionCorrect+=Number(p.a===r.action)}}
  if(win>=0){accepted++;matched+=Number(a===r.action);const c=r.cells[win];if(!c){invalid++;continue}eligible++;sum+=c[0];upper+=c[1];positive+=Number(c[0]>0)}
 }
 return {rows:rows.length,labeled,threshold,action_accuracy:correct/labeled,aux_action_accuracy:actionCount?actionCorrect/actionCount:null,accepted,coverage:accepted/rows.length,accepted_direction_match:accepted?matched/accepted:null,eligible,invalid,positive,positive_rate:eligible?positive/eligible:null,mean_lower_bps:eligible?sum/eligible:null,mean_upper_bps:eligible?upper/eligible:null,total_candidate_lower_bps:sum,eligible_return_interval_mae_bps:mae/n,eligibility_accuracy:maskCorrect/(rows.length*K)}
}
function chooseThreshold(model,cal){
 const options=[0,2,5,10,15,20,30].map(t=>evaluate(model,cal,t));
 const eligible=options.filter(r=>r.eligible>=20&&r.invalid===0&&r.mean_lower_bps>0).sort((a,b)=>b.total_candidate_lower_bps-a.total_candidate_lower_bps||a.threshold-b.threshold);
 return {threshold:eligible.length?eligible[0].threshold:null,options,admitted:eligible.length>0}
}
if(typeof module!=='undefined')module.exports={join,fit,evaluate,chooseThreshold};
