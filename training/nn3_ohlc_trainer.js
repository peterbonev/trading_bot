/* NN.3C offline research FNN; 6 frame branches x 4 tanh units;
 129 joint logits and 128 gain outputs (10 bps units).
 Teacher masks only in objective, never features or prediction.
 Not the existing production ABI or an executable trading model. */
function model(seed=173){
 let s=seed>>>0;const rand=()=>{s=(Math.imul(s,1664525)+1013904223)>>>0;return s/4294967296};
 return {a:Array.from({length:24*309},()=> (rand()*2-1)*Math.sqrt(6/312)),b:Array.from({length:257*25},()=> (rand()*2-1)*Math.sqrt(6/281))};
}
function forward(w,x){
 if(x.length!==1848)throw Error("feature width");
 const h=new Float64Array(24),y=new Float64Array(257);
 for(let j=0;j<24;j++){const a=j*309,o=Math.floor(j/4)*308;let z=w.a[a+308];for(let i=0;i<308;i++)z+=w.a[a+i]*x[o+i];h[j]=Math.tanh(z)}
 for(let j=0;j<257;j++){const a=j*25;let z=w.b[a+24];for(let i=0;i<24;i++)z+=w.b[a+i]*h[i];y[j]=z}
 if(!y.every(Number.isFinite))throw Error("forward overflow");return {h,y};
}
function objective(y,t){
 const g=new Float64Array(257);let ce=0,reg=0,active=0;
 if(t.joint!==null){let max=-Infinity;for(let i=0;i<129;i++)if(t.mask[i])max=Math.max(max,y[i]);let sum=0;for(let i=0;i<129;i++)if(t.mask[i])sum+=(g[i]=Math.exp(y[i]-max));for(let i=0;i<129;i++)g[i]/=sum;g[t.joint]-=1;ce=max-y[t.joint]+Math.log(sum)}
 for(let i=0;i<128;i++)if(t.mask[i+1])active++;
 // Gain outputs in units of 10 bps; Huber outside the teacher interval.
 if(active)for(let i=0;i<128;i++)if(t.mask[i+1]){const v=y[129+i],lo=t.lower[i]/10,hi=t.upper[i]/10,d=v<lo?v-lo:v>hi?v-hi:0;reg+=(Math.abs(d)<=1?.5*d*d:Math.abs(d)-.5)/active;g[129+i]=Math.max(-1,Math.min(1,d))/active}
 return {value:ce+reg,ce,reg,g,active};
}
function step(w,x,t,lr){
 const {h,y}=forward(w,x),l=objective(y,t),dh=new Float64Array(24);
 for(let j=0;j<257;j++){const a=j*25,g=l.g[j];if(!g)continue;for(let i=0;i<24;i++){dh[i]+=w.b[a+i]*g;w.b[a+i]-=lr*g*h[i]}w.b[a+24]-=lr*g}
 for(let j=0;j<24;j++){const a=j*309,o=Math.floor(j/4)*308,g=dh[j]*(1-h[j]*h[j]);for(let i=0;i<308;i++)w.a[a+i]-=lr*g*x[o+i];w.a[a+308]-=lr*g}
 return l.value;
}
function fit(rows,epochs=6){
 if(!rows.length||!Number.isInteger(epochs)||epochs<1||epochs>100)throw Error("fit arguments");
 const w=model(),history=[];let s=1729;
 const order=rows.map((_,i)=>i);
 for(let e=0;e<epochs;e++){for(let i=order.length-1;i>0;i--){s=(Math.imul(s,1664525)+1013904223)>>>0;const j=s%(i+1);[order[i],order[j]]=[order[j],order[i]]}
 let sum=0,count=0;for(const i of order){const r=rows[i];if(!r.t.mask.slice(1).some(Boolean))continue;sum+=step(w,r.x,r.t,.002);count++}if(!count)throw Error("no eligible rows");history.push(sum/count)}
 if(![...w.a,...w.b].every(Number.isFinite))throw Error("weight overflow");return {w,history};
}
function selftest(){
 const w=model(),x=Array.from({length:1848},(_,i)=>Math.sin(i)*.1),t={joint:1,mask:Array(129).fill(false),lower:Array(128).fill(null),upper:Array(128).fill(null)};t.mask[0]=t.mask[1]=true;t.lower[0]=t.upper[0]=12;
 const loss=()=>objective(forward(w,x).y,t).value,initial=loss(),eps=1e-5,checks=[["a",1],["a",308],["b",25],["b",129*25+24]];
 const numeric=checks.map(([k,i])=>{const v=w[k][i];w[k][i]=v+eps;const p=loss();w[k][i]=v-eps;const n=loss();w[k][i]=v;return (p-n)/(2*eps)});
 const old=checks.map(([k,i])=>w[k][i]),lr=1e-4;step(w,x,t,lr);for(let j=0;j<checks.length;j++){const [k,i]=checks[j];if(Math.abs((old[j]-w[k][i])/lr-numeric[j])>1e-6)throw Error("gradient")}
 for(let i=0;i<30;i++)step(w,x,t,.01);if(!(loss()<initial))throw Error("loss descent");
 return {gradient_checks:checks.length,initial,final:loss()};
}
if(typeof module!=="undefined")module.exports={model,forward,objective,step,fit,selftest};
