/* NN.3K: expanded train fold, frozen volatility cut, weighted proximity, 8 epochs. Diagnostic only. */
/* NN.3J research-only, fixed 2/3 train volatility quantile, candidate geometry from OHLC teacher. No broker execution. */
function experiment(train,cal){
 if(train.length!==994||cal.length!==197||train.at(-1).settled>=Math.min(...cal.map(r=>r.start)))throw Error("fold");
 const threshold=17.17657584273166;
 const policy={radius:.65,axis:2,blockMs:86400000,minBlocks:3,minPerBlock:2,margin:1,minWin:.85};
 const dist=(a,b)=>{let s=0,m=0,w=0;for(let i=0;i<a.length;i++){const d=Math.abs(a[i]-b[i]),v=i===30?1:[1,1,2,2,4,4][Math.floor(i/5)];s+=v*d*d;w+=v;m=Math.max(m,d)}return Math.sqrt(s/w)<=policy.radius&&m<=policy.axis};
 function classify(bank,r){
  const near=bank.filter(a=>a.settled<r.origin&&a.vol>=threshold&&dist(a.x,r.x));
  return r.cube.map((c,j)=>{
   if(!c)return 0;let last=0;const blocks=new Map();
   for(const a of near){const d=a.cube[j],key=Math.floor(a.origin/policy.blockMs);if(!d||a.origin<=last||Math.floor(a.settled/policy.blockMs)!==key)continue;
    let b=blocks.get(key)||[0,0,0,0];b[0]++;b[1]+=d[0];b[2]+=d[1];b[3]+=Number(d[0]>0);blocks.set(key,b);last=a.settled}
   const bs=[...blocks.values()].filter(b=>b[0]>=policy.minPerBlock);if(bs.length<policy.minBlocks)return 1;
   const lower=Math.min(...bs.map(b=>b[1]/b[0])),upper=Math.max(...bs.map(b=>b[2]/b[0])),win=Math.min(...bs.map(b=>b[3]/b[0]));return upper< -policy.margin?2:lower>policy.margin&&win>=policy.minWin?3:1;
  });
 }
 function input(r,j){return [...r.x.map(v=>v/5),j<64?1:-1,(Math.floor(j/16)%4)/3,(Math.floor(j/4)%4)/3,(j%4)/3]}
 function assemble(rows,bank,online){
  const counts={origins:rows.length,high:0,unresolved:0,negative:0,positive:0,ineligible:0},samples=[],routed=[];
  for(const r of rows){if(r.vol<threshold){if(online)bank.push(r);continue}counts.high++;const states=classify(bank,r);for(let j=0;j<128;j++){const s=states[j];counts[["ineligible","unresolved","negative","positive"][s]]++;if(s===1)samples.push({origin:r.origin,j,x:input(r,j),y:r.cube[j][0]/50,p:Number(r.cube[j][0]>0)})}routed.push({r,states});if(online)bank.push(r)}
  return {counts,samples,routed};
 }
 const a=assemble(train,[],true),b=assemble(cal,train.slice(),false);if(!a.samples.length||!b.samples.length)throw Error("no unresolved");
 let seed=419;const rand=()=>{seed=(Math.imul(seed,1664525)+1013904223)>>>0;return seed/4294967296};
 const D=35,H=12,net={w:Array.from({length:H},()=>Array.from({length:D+1},()=>.15*(rand()-.5))),v:Array.from({length:2},()=>Array.from({length:H+1},()=>.15*(rand()-.5)))};
 const sigmoid=z=>1/(1+Math.exp(-Math.max(-50,Math.min(50,z))));
 function forward(x){const h=net.w.map(w=>Math.tanh(w[D]+x.reduce((s,v,i)=>s+v*w[i],0)));const o=net.v.map(w=>w[H]+h.reduce((s,v,i)=>s+v*w[i],0));return {h,p:sigmoid(o[0]),y:o[1]}}
 const priors=Array.from({length:128},()=>[0,0,0]);for(const r of a.samples){let p=priors[r.j];p[0]++;p[1]+=r.p;p[2]+=r.y}
 const epochs=8,lr=.003,history=[],order=a.samples.map((_,i)=>i);
 for(let e=0;e<epochs;e++){for(let i=order.length-1;i>0;i--){const j=Math.floor(rand()*(i+1));[order[i],order[j]]=[order[j],order[i]]}
 let loss=0;for(const k of order){const r=a.samples[k],z=forward(r.x),dp=z.p-r.p,dy=Math.max(-4,Math.min(4,z.y-r.y));loss+=(z.p-r.p)**2+(z.y-r.y)**2;
 const dh=z.h.map((h,i)=>(dp*net.v[0][i]+dy*net.v[1][i])*(1-h*h));
 for(let i=0;i<H;i++){net.v[0][i]-=lr*(dp*z.h[i]+.001*net.v[0][i]);net.v[1][i]-=lr*(dy*z.h[i]+.001*net.v[1][i]);for(let j=0;j<D;j++)net.w[i][j]-=lr*(dh[i]*r.x[j]+.001*net.w[i][j]);net.w[i][D]-=lr*dh[i]}net.v[0][H]-=lr*dp;net.v[1][H]-=lr*dy}
 history.push(loss/order.length);
 }
 function prior(j){const [n,p,y]=priors[j];return {p:(p+1)/(n+2),y:n?y/n:0}}
 function metrics(samples,fn){let bs=0,se=0;for(const r of samples){const z=fn(r);bs+=(z.p-r.p)**2;se+=(z.y-r.y)**2}return {n:samples.length,brier:bs/samples.length,rmseBps:50*Math.sqrt(se/samples.length)}}
 function replay(fn){
 let n=0,wins=0,net=0,upper=0,last=0,blocked=0,dir=0,dd=0,peak=0;for(const {r,states} of b.routed){let j=-1,best=0;for(let k=0;k<128;k++)if(states[k]===1){const z=fn({j:k,x:input(r,k)});if(z.p>=.55&&z.y>best){best=z.y;j=k}}
 if(j<0)continue;if(r.origin<=last){blocked++;continue}
 const c=r.cube[j];n++;wins+=Number(c[0]>0);net+=c[0];upper+=c[1];peak=Math.max(peak,net);dd=Math.max(dd,peak-net);dir+=Number(r.action===(j<64?1:2));last=r.settled;
 }return {trades:n,wins,netBps:net,upperBps:upper,drawdownBps:dd,overlapBlocked:blocked,directionMatchesTeacher:dir,coverage:n/cal.length};
 }
 return {threshold,policy,train:a.counts,calibration:b.counts,history,metrics:{prior:metrics(b.samples,r=>prior(r.j)),specialist:metrics(b.samples,r=>forward(r.x))},replay:{prior:replay(r=>prior(r.j)),specialist:replay(r=>forward(r.x))},net,priors,epochs,lr,architecture:[35,12,2],qualified:false,testLoaded:false};
}
if(typeof module!=='undefined')module.exports={experiment};
