/* NN.3C: OHLC research feature ABI only, not TBRATIO2 or TBVENUEBANK01.
 Six blocks of 308: 50 chronological closed bars x six ratios + eight summaries.
 No entry price, future labels, target eligibility, or synthetic quote fields.
 Price and volume ratios are dimensionless. Normalization fits TRAIN only. */
function makeFrames(raw,h4){
 const M=60000,steps=[1,5,15,30,60,240],check=(a,k)=>{
 if(!a.length||a[0][0]%(k*M))throw Error("alignment");
 for(let i=0;i<a.length;i++){const b=a[i];if(b.length!==6||b[0]!==a[0][0]+i*k*M||!b.every(Number.isFinite)||b.slice(1,5).some(x=>x<=0)||b[5]<0||b[3]>Math.min(b[1],b[4])||b[2]<Math.max(b[1],b[4]))throw Error("bar")}
 };check(raw,1);check(h4,240);
 if(h4.length!==50||h4[0][0]+50*240*M!==raw[0][0]||raw[0][0]%(240*M))throw Error("warmup");
 return steps.map(k=>{const out=[];for(let i=0;i+k<=raw.length;i+=k){let h=-Infinity,l=Infinity,v=0;for(let j=i;j<i+k;j++){h=Math.max(h,raw[j][2]);l=Math.min(l,raw[j][3]);v+=raw[j][5]}out.push([raw[i][0],raw[i][1],h,l,raw[i+k-1][4],v])}return k===240?h4.concat(out):out});
}
function feature(frames,origin){
 const M=60000,steps=[1,5,15,30,60,240],x=[],starts=[];
 for(let f=0;f<6;f++){
 const a=frames[f],k=steps[f],end=Math.floor((origin-a[0][0])/(k*M));
 if(!Number.isSafeInteger(origin)||end<50||end>a.length||a[end-1][0]+k*M>origin)throw Error("incomplete closed window");
 const h=a.slice(end-50,end),p=h[49][4],v=h.reduce((s,b)=>s+b[5],0)/50;
 starts.push(h[0][0]);
 for(const b of h){const [,o,hi,lo,c,vol]=b;x.push(10000*Math.log(o/p),10000*Math.log(c/p),10000*(c-o)/p,10000*(hi-Math.max(o,c))/p,10000*(Math.min(o,c)-lo)/p,v?Math.log1p(vol/v):0)}
 const returns=h.slice(1).map((b,i)=>10000*Math.log(b[4]/h[i][4]));
 const avg=returns.reduce((s,z)=>s+z,0)/returns.length;
 x.push(10000*Math.log(p/h[44][4]),10000*Math.log(p/h[29][4]),10000*Math.log(p/h[0][4]),avg,Math.sqrt(returns.reduce((s,z)=>s+(z-avg)**2,0)/returns.length),10000*(Math.max(...h.map(b=>b[2]))-Math.min(...h.map(b=>b[3])))/p,(origin%(k*M))/(k*M),h.filter(b=>b[4]>b[1]).length/50);
 }
 if(x.length!==1848||!x.every(Number.isFinite))throw Error("feature");
 return {x,starts};
}
function normalizer(rows){
 const n=1848,mean=Array(n).fill(0),scale=Array(n).fill(0);if(!rows.length)throw Error("empty train");
 for(const r of rows){if(r.x.length!==n||!r.x.every(Number.isFinite))throw Error("normalizer input");for(let i=0;i<n;i++)mean[i]+=r.x[i]/rows.length}
 for(const r of rows)for(let i=0;i<n;i++)scale[i]+=(r.x[i]-mean[i])**2/rows.length;
 return {mean,scale:scale.map(v=>Math.max(1e-6,Math.sqrt(v)))};
}
function normalize(x,n){if(x.length!==1848||n.mean.length!==1848||n.scale.length!==1848||!x.every(Number.isFinite)||!n.mean.every(Number.isFinite)||!n.scale.every(s=>Number.isFinite(s)&&s>0))throw Error("normalizer");return x.map((v,i)=>Math.max(-8,Math.min(8,(v-n.mean[i])/n.scale[i])))}
if(typeof module!=="undefined")module.exports={makeFrames,feature,normalizer,normalize};
