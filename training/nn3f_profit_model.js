/* NN.3F research-only multihead candidate model. 128 profit logits, 128 conditional
 mean lower-scenario return estimates (100 bps units), one log1p forward realized
 volatility target. Ambiguous signs excluded from BCE, lower bound used in MSE.
 Per-origin averaged losses. No executable price claim or native ABI replacement. */
function create(width=24,seed=173){
 if(!Number.isInteger(width)||width<1||width>128)throw Error("width");
 let s=seed>>>0;const rand=()=>{s=(Math.imul(s,1664525)+1013904223)>>>0;return s/4294967296};
 const init=(n,m)=>Array.from({length:(n+1)*m},()=> (rand()*2-1)*Math.sqrt(6/(n+m)));
 return {width,a:init(264,width),b:init(width,257)};
}
function predict(m,x){
 const H=m.width;if(x.length!==264||!x.every(Number.isFinite))throw Error("features");
 const h=new Float64Array(H),y=new Float64Array(257);
 for(let j=0;j<H;j++){const a=j*265;let z=m.a[a+264];for(let i=0;i<264;i++)z+=m.a[a+i]*x[i];h[j]=Math.tanh(z)}
 for(let j=0;j<257;j++){const a=j*(H+1);let z=m.b[a+H];for(let i=0;i<H;i++)z+=m.b[a+i]*h[i];y[j]=z}
 if(!y.every(Number.isFinite))throw Error("nonfinite");return {h,y};
}
function sigmoid(x){return x>=0?1/(1+Math.exp(-x)):Math.exp(x)/(1+Math.exp(x))}
function target(cube,vol){
 if(cube.length!==128||!Number.isFinite(vol)||vol<0)throw Error("target");
 const lo=[],p=[];for(const c of cube){if(c===null){lo.push(null);p.push(null);continue}if(!Number.isFinite(c[0])||!Number.isFinite(c[1])||c[0]>c[1])throw Error("bounds");lo.push(c[0]/100);p.push(c[0]>0?1:c[1]<=0?0:null)}
 return {lo,p,vol:Math.log1p(vol)};
}
function objective(y,t,lambda=1){
 const g=new Float64Array(257);let ce=0,mse=0,np=0,ng=0;
 for(let j=0;j<128;j++){np+=Number(t.p[j]!==null);ng+=Number(t.lo[j]!==null)}
 for(let j=0;j<128;j++){
 if(t.p[j]!==null){const z=y[j],p=t.p[j];ce+=(Math.max(z,0)-z*p+Math.log1p(Math.exp(-Math.abs(z))))/np;g[j]=(sigmoid(z)-p)/np}
 if(t.lo[j]!==null){const d=y[128+j]-t.lo[j];mse+=lambda*.5*d*d/ng;g[128+j]=lambda*d/ng}
 }
 const dv=y[256]-t.vol,vl=.1*.5*dv*dv;g[256]=.1*dv;
 return {value:ce+mse+vl,ce,mse,vl,g};
}
function step(m,x,t,lr,lambda){
 const H=m.width,{h,y}=predict(m,x),o=objective(y,t,lambda),dh=new Float64Array(H);
 for(let j=0;j<257;j++){const a=j*(H+1),g=o.g[j];if(!g)continue;for(let i=0;i<H;i++){dh[i]+=m.b[a+i]*g;m.b[a+i]-=lr*g*h[i]}m.b[a+H]-=lr*g}
 for(let j=0;j<H;j++){const a=j*265,g=dh[j]*(1-h[j]*h[j]);for(let i=0;i<264;i++)m.a[a+i]-=lr*g*x[i];m.a[a+264]-=lr*g}
 return o.value;
}
function fit(rows,width=24,epochs=12,lambda=1){
 if(!rows.length||!Number.isInteger(epochs)||epochs<1||epochs>100)throw Error("fit");
 const m=create(width),order=rows.map((_,i)=>i),history=[];let s=1729;
 for(let e=0;e<epochs;e++){for(let i=order.length-1;i>0;i--){s=(Math.imul(s,1664525)+1013904223)>>>0;let j=s%(i+1);[order[i],order[j]]=[order[j],order[i]]}
 let sum=0;for(const i of order)sum+=step(m,rows[i].x,rows[i].target,.005,lambda);history.push(sum/rows.length)}
 if(![...m.a,...m.b].every(Number.isFinite))throw Error("weights");return {m,history};
}
function choose(y,mask,minP=.5,minBps=0){
 if(mask.length!==129||!mask[0]||y.length!==257||!y.every(Number.isFinite))throw Error("decision");
 let best=-1,gain=minBps;for(let j=0;j<128;j++){const p=sigmoid(y[j]),g=100*y[j+128];if(mask[j+1]&&p>=minP&&g>gain){best=j;gain=g}}
 return best+1;
}
function forwardVol(raw,i){
 if(!Number.isInteger(i)||i<0||i+60>raw.length)throw Error("vol horizon");
 let p=raw[i][1],s=0;for(let j=i;j<i+60;j++){const c=raw[j][4],d=Math.log(c/p);s+=d*d;p=c}return 10000*Math.sqrt(s);
}
function selftest(){
 const cube=Array(128).fill(null);cube[0]=[10,10,0,"TIME"];cube[1]=[-5,7,0,"AMBIGUOUS"];cube[2]=[-5,0,0,"TIME"];const t=target(cube,10);
 if(t.p[0]!==1||t.p[1]!==null||t.p[2]!==0||t.lo[1]!==-.05)throw Error("target");
 const m=create(4),x=Array.from({length:264},(_,i)=>Math.sin(i)*.1),f=()=>objective(predict(m,x).y,t).value,initial=f(),eps=1e-5,checks=[["a",1],["a",264],["b",4],["b",128*5+4],["b",256*5+4]],num=checks.map(([k,i])=>{let v=m[k][i];m[k][i]=v+eps;let p=f();m[k][i]=v-eps;let q=f();m[k][i]=v;return(p-q)/(2*eps)}),old=checks.map(([k,i])=>m[k][i]);step(m,x,t,1e-4,1);
 for(let j=0;j<checks.length;j++){let[k,i]=checks[j];if(Math.abs((old[j]-m[k][i])/1e-4-num[j])>1e-6)throw Error("gradient")}
 for(let i=0;i<30;i++)step(m,x,t,.01,1);if(!(f()<initial))throw Error("descent");
 const y=new Float64Array(257);y[0]=2;y[128]=.1;y[129]=1;if(choose(y,[true,true,...Array(127).fill(false)],.5,0)!==1||choose(y,[true,...Array(128).fill(false)])!==0)throw Error("guard");
 return {gradient:checks.length,descent:true,ambiguity:true,guard:true};
}
if(typeof module!=="undefined")module.exports={create,predict,sigmoid,target,objective,step,fit,choose,forwardVol,selftest};
