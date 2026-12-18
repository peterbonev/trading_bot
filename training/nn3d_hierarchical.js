/* NN.3D experimental OHLC-only research. All 6 groups receive all frames.
  264 projected features; 3 action logits + 128 conditional candidate logits + 128 gain outputs.
  Guard requires observed origin trade open and preceding completed H1; no future mask used at prediction.
  Not executable price supervision or a native ABI replacement. */
function guard(frames,origin,entry){
 const M=60000,h=frames[4],end=Math.floor((origin-h[0][0])/(60*M));
 if(!Number.isSafeInteger(origin)||!Number.isFinite(entry)||entry<=0||end<15||end>h.length||h[end-1][0]+60*M>origin)throw Error("guard input");
 let atr=0;for(let i=end-14;i<end;i++){const b=h[i],p=h[i-1][4];atr+=Math.max(b[2]-b[3],Math.abs(b[2]-p),Math.abs(b[3]-p))/14}
 // Match original teacher summation order (sum then divide).
 atr=h.slice(end-14,end).reduce((s,b,j)=>{const p=h[end-15+j][4];return s+Math.max(b[2]-b[3],Math.abs(b[2]-p),Math.abs(b[3]-p))},0)/14;
 if(!(atr>0&&Number.isFinite(atr)))throw Error("ATR");
 const mask=[true],cost=entry*10/10000;
 for(let d=0;d<2;d++)for(let k=0;k<4;k++)for(const s of [.25,.5,.75,1])for(const t of [.5,1,1.5,2])mask.push((t*atr-cost)/(s*atr+cost)>=1.1);
 return {mask,atr,relative_atr:atr/entry};
}
function project(x){
 if(x.length!==1848||!x.every(Number.isFinite))throw Error("feature");
 const out=[];for(let f=0;f<6;f++){const o=f*308;out.push(...x.slice(o+270,o+308));for(let j=0;j<6;j++){let s=0;for(let k=0;k<45;k++)s+=x[o+k*6+j];out.push(s/45)}}return out;
}
function make(w,seed=173){
 if(![4,16,32,64,128].includes(w))throw Error("width");
 let s=seed>>>0;const rand=()=>{s=(Math.imul(s,1664525)+1013904223)>>>0;return s/4294967296};
 const n=264,h=6*w,init=(a,b)=>Array.from({length:b*(a+1)},()=> (rand()*2-1)*Math.sqrt(6/(a+b)));
 return {width:w,a:init(n,h),b:init(h,259)};
}
function predict(m,x){
 const n=264,H=m.width*6;if(x.length!==n)throw Error("width");
 const h=new Float64Array(H),y=new Float64Array(259);
 for(let j=0;j<H;j++){const a=j*(n+1);let z=m.a[a+n];for(let i=0;i<n;i++)z+=m.a[a+i]*x[i];h[j]=Math.tanh(z)}
 for(let j=0;j<259;j++){const a=j*(H+1);let z=m.b[a+H];for(let i=0;i<H;i++)z+=m.b[a+i]*h[i];y[j]=z}
 if(!y.every(Number.isFinite))throw Error("nonfinite");return {h,y};
}
function loss(y,t,weight=1){
 const g=new Float64Array(259);let v=0;
 function ce(ids,k,f){let max=-Infinity;for(const i of ids)max=Math.max(max,y[i]);let sum=0;for(const i of ids)sum+=Math.exp(y[i]-max);for(const i of ids)g[i]+=f*Math.exp(y[i]-max)/sum;g[k]-=f;v+=f*(max-y[k]+Math.log(sum))}
 if(t.joint!==null){ce([0,1,2],t.action,weight);if(t.joint>0){const side=t.action-1,ids=[];for(let j=side*64;j<(side+1)*64;j++)if(t.mask[j+1])ids.push(3+j);ce(ids,2+t.joint,.5*weight)}}
 let n=0;for(let i=0;i<128;i++)n+=Number(t.mask[i+1]);
 if(n)for(let i=0;i<128;i++)if(t.mask[i+1]){const z=y[131+i],lo=t.lower[i]/10,hi=t.upper[i]/10,d=z<lo?z-lo:z>hi?z-hi:0;v+=.5*(Math.abs(d)<=1?.5*d*d:Math.abs(d)-.5)/n;g[131+i]=.5*Math.max(-1,Math.min(1,d))/n}
 return {v,g};
}
function step(m,x,t,weight,lr){
 const n=264,H=m.width*6,{h,y}=predict(m,x),{v,g}=loss(y,t,weight),dh=new Float64Array(H);
 for(let j=0;j<259;j++){const a=j*(H+1),z=g[j];if(!z)continue;for(let i=0;i<H;i++){dh[i]+=m.b[a+i]*z;m.b[a+i]-=lr*z*h[i]}m.b[a+H]-=lr*z}
 for(let j=0;j<H;j++){const a=j*(n+1),z=dh[j]*(1-h[j]*h[j]);for(let i=0;i<n;i++)m.a[a+i]-=lr*z*x[i];m.a[a+n]-=lr*z}return v;
}
function fit(rows,width,epochs=6){
 const active=rows.filter(r=>r.t.joint!==null&&r.t.mask.slice(1).some(Boolean));if(!active.length)throw Error("empty");
 const sorted=active.map(r=>r.vol).sort((a,b)=>a-b),cuts=[sorted[Math.floor(sorted.length/3)],sorted[Math.floor(2*sorted.length/3)]];
 const band=v=>v<cuts[0]?0:v<cuts[1]?1:2,counts=[0,0,0],bands=[0,0,0];
 for(const r of active){counts[r.t.action]++;bands[band(r.vol)]++}
 const weights=active.map(r=>Math.min(3,Math.sqrt(active.length/(3*counts[r.t.action]))*Math.sqrt(active.length/(3*bands[band(r.vol)]))));
 const m=make(width),order=active.map((_,i)=>i),history=[];let s=1729;
 for(let e=0;e<epochs;e++){for(let i=order.length-1;i>0;i--){s=(Math.imul(s,1664525)+1013904223)>>>0;const j=s%(i+1);[order[i],order[j]]=[order[j],order[i]]}let sum=0;for(const i of order){const r=active[i];sum+=step(m,r.x,r.t,weights[i],.001)}history.push(sum/active.length)}
 return {m,history,cuts,counts,bands};
}
function decide(y,mask,threshold=0,minGain=-Infinity){
 if(mask.length!==129||!mask[0])throw Error("mask");
 const max=Math.max(y[0],y[1],y[2]),p=Array.from(y.slice(0,3),v=>Math.exp(v-max));const s=p.reduce((a,b)=>a+b);for(let i=0;i<3;i++)p[i]/=s;
 if(!mask.slice(1).some(Boolean))return {action:0,joint:0,confidence:p[0]};
 let side=p[1]>=p[2]?1:2;if(p[side]<=p[0]||p[side]<threshold)return {action:0,joint:0,confidence:p[0]};
 let best=-1;for(let i=(side-1)*64;i<side*64;i++)if(mask[i+1]&&(best<0||y[3+i]>y[3+best]))best=i;
 if(best<0||y[131+best]*10<minGain)return {action:0,joint:0,confidence:p[0]};
 return {action:side,joint:best+1,confidence:p[side],gain:y[131+best]*10};
}
function selftest(){
 const m=make(4),x=Array.from({length:264},(_,i)=>Math.sin(i)*.1),t={joint:1,action:1,mask:Array(129).fill(false),lower:Array(128).fill(null),upper:Array(128).fill(null)};t.mask[0]=t.mask[1]=true;t.lower[0]=t.upper[0]=12;
 const f=()=>loss(predict(m,x).y,t).v,initial=f(),eps=1e-5,H=24,checks=[["a",1],["a",264],["b",H+1],["b",131*(H+1)+H]],num=checks.map(([k,i])=>{let v=m[k][i];m[k][i]=v+eps;let p=f();m[k][i]=v-eps;let q=f();m[k][i]=v;return(p-q)/(2*eps)}),old=checks.map(([k,i])=>m[k][i]);step(m,x,t,1,1e-4);
 for(let j=0;j<checks.length;j++){let[k,i]=checks[j];if(Math.abs((old[j]-m[k][i])/1e-4-num[j])>1e-6)throw Error("gradient")}
 for(let i=0;i<30;i++)step(m,x,t,1,.01);if(!(f()<initial))throw Error("descent");
 const y=new Float64Array(259);y[1]=10;y[4]=100;if(decide(y,t.mask).joint!==1||decide(y,[true,...Array(128).fill(false)]).joint!==0)throw Error("guard");
 if(project(Array(1848).fill(0)).length!==264)throw Error("projection");
 return {gradient:4,descent: true,guard:2,projection:1};
}
if(typeof module!=="undefined")module.exports={guard,project,make,predict,loss,step,fit,decide,selftest};
