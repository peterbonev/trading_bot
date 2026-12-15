/* NN.3H research-only component. Predecessor NN.3G 790d7b87. Inputs are train-only, already cost-adjusted OHLC interval scenarios, not realized broker P&L. No production authorization. Block extrema are empirical Minimax, not confidence bounds. Caller must pin chronological sorted raw data, feature normalizer, corpus membership, cost model, thresholds and folds. */
function ewmaGuard(raw,origin,opts){
 const {window,decay,minBps,maxBps}=opts;
 if(!Number.isSafeInteger(origin)||!Number.isInteger(window)||window<2||!Number.isFinite(decay)||decay<=0||decay>1||!Number.isFinite(minBps)||!Number.isFinite(maxBps)||minBps<0||maxBps<minBps)throw Error("vol policy");
 // raw is a chronological M1 series [open milliseconds,open,high,low,close].
 const end=origin-origin%60000;
 let lo=0,hi=raw.length;while(lo<hi){const m=(lo+hi)>>1;if(raw[m][0]<end)lo=m+1;else hi=m}
 const i=lo;if(i<window+1)return {ok:false,reason:"warmup"};
 let sum=0,w=0;for(let j=i-window;j<i;j++){
 const a=raw[j],p=raw[j-1];if(!Number.isSafeInteger(a[0])||a[0]!==end-(i-j)*60000||p[0]!==a[0]-60000||![a[4],p[4]].every(v=>Number.isFinite(v)&&v>0))return {ok:false,reason:"gap_or_price"};
 const r=Math.log(a[4]/p[4]),weight=decay**(i-1-j);sum+=weight*r*r;w+=weight;
 }const bps=10000*Math.sqrt(60*sum/w);
 return {ok:Number.isFinite(bps)&&bps>=minBps&&bps<=maxBps,bps,reason:"volatility"};
}

function proximity(a,b,weights){
 if(!Array.isArray(a)||!Array.isArray(b)||!Array.isArray(weights)||!a.length||a.length!==b.length||a.length!==weights.length)throw Error("shape");
 let sum=0,w=0,max=0;for(let k=0;k<a.length;k++){if(!Number.isFinite(a[k])||!Number.isFinite(b[k])||!Number.isFinite(weights[k])||weights[k]<=0)throw Error("nonfinite");const d=Math.abs(a[k]-b[k]);sum+=weights[k]*d*d;w+=weights[k];max=Math.max(max,d)}
 const rms=Math.sqrt(sum/w);if(!Number.isFinite(rms))throw Error("distance overflow");return {rms,max};
}

function evidence(rows,q,candidate,p){
 if(!Number.isSafeInteger(q.origin)||!q.scope||!q.regime||!q.schema||!Number.isInteger(candidate)||candidate<0||candidate>=128||!Number.isFinite(p.radius)||p.radius<0||!Number.isFinite(p.maxAxis)||p.maxAxis<0||!Number.isSafeInteger(p.blockMs)||p.blockMs<1||!Number.isInteger(p.minBlocks)||p.minBlocks<2||!Number.isInteger(p.minPerBlock)||p.minPerBlock<1||!Number.isFinite(p.margin)||p.margin<0||!Number.isFinite(p.minWin)||p.minWin<.5||p.minWin>1)throw Error("policy");
 // Validate query even when memory is empty.
 proximity(q.x,q.x,p.weights);
 const near=[];for(const r of rows){
 if(r.scope!==q.scope||r.regime!==q.regime||r.schema!==q.schema||r.partition!=="train")continue;
 if(!Number.isSafeInteger(r.origin)||!Number.isSafeInteger(r.settled)||r.origin>=r.settled||r.settled>=q.origin)continue;
 const c=r.cube?.[candidate];if(!c||!Number.isFinite(c[0])||!Number.isFinite(c[1])||c[0]>c[1])continue;
 const d=proximity(r.x,q.x,p.weights);if(d.rms<=p.radius&&d.max<=p.maxAxis)near.push({r,c,d});
 }
 near.sort((a,b)=>a.r.origin-b.r.origin||a.r.settled-b.r.settled||a.c[0]-b.c[0]||a.c[1]-b.c[1]);
 // Duplicate/conflicting origins are excluded, then globally non-overlapping intervals.
 const blocks=new Map();let last=-Infinity,used=0;
 for(let i=0;i<near.length;i++){const {r,c}=near[i];if((i&&near[i-1].r.origin===r.origin)||(i+1<near.length&&near[i+1].r.origin===r.origin)||r.origin<=last)continue;
 const key=Math.floor(r.origin/p.blockMs);if(Math.floor(r.settled/p.blockMs)!==key)continue;
 const a=blocks.get(key)||{n:0,lo:0,hi:0,wins:0};a.n++;a.lo+=c[0];a.hi+=c[1];a.wins+=Number(c[0]>0);blocks.set(key,a);last=r.settled;used++;
 }
 const qualified=[...blocks.values()].filter(b=>b.n>=p.minPerBlock);
 if(qualified.length<p.minBlocks)return {state:"UNRESOLVED",used,blocks:qualified.length};
 const lower=Math.min(...qualified.map(b=>b.lo/b.n)),upper=Math.max(...qualified.map(b=>b.hi/b.n)),win=Math.min(...qualified.map(b=>b.wins/b.n));
 if(![lower,upper,win].every(Number.isFinite))throw Error("evidence overflow");
 return {state:upper< -p.margin?"NEGATIVE":lower>p.margin&&win>=p.minWin?"POSITIVE":"UNRESOLVED",lower,upper,win,used,blocks:qualified.length};
}

function decide(rows,q,raw,mask,p){
 if(!Array.isArray(mask)||mask.length!==129||!mask.every(v=>typeof v==="boolean"))throw Error("mask");
 const vol=ewmaGuard(raw,q.origin,p.vol);const rejected=[],unresolved=[];let selected=0,score=-Infinity;
 if(!vol.ok)return {action:0,route:"HOLD",vol,rejected,unresolved};
 for(let j=0;j<128;j++){if(!mask[j+1])continue;const e=evidence(rows,q,j,p);
 if(e.state==="NEGATIVE")rejected.push(j+1);else if(e.state==="UNRESOLVED")unresolved.push(j+1);else if(e.lower>score){selected=j+1;score=e.lower}}
 return {action:selected,route:selected?"PATTERN_RESEARCH":unresolved.length?"NN_RESEARCH_ONLY":"HOLD",vol,rejected,unresolved,score:selected?score:null};
}

function selftest(){
 let n=0;function check(v){if(!v)throw Error("test "+n);n++}
 const raw=Array.from({length:250},(_,i)=>[i*60000,100,101,99,100*Math.exp(i*.0001)]);
 const q={origin:250*60000,scope:"provider:XAU",regime:"high",schema:"fixture",x:[0,0]};
 const p={weights:[1,1],radius:.2,maxAxis:.25,blockMs:600000,minBlocks:3,minPerBlock:3,margin:1,minWin:.85,vol:{window:60,decay:.94,minBps:0,maxBps:100}};
 const cube=Array(128).fill(null);cube[0]=[5,7];cube[1]=[-7,-5];cube[2]=[-5,5];
 const rows=Array.from({length:12},(_,i)=>({ ...q,partition:"train",origin:Math.floor(i/4)*600000+(i%4)*100000+1000,settled:Math.floor(i/4)*600000+(i%4)*100000+2000,cube}));
 check(evidence(rows,q,0,p).state==="POSITIVE");check(evidence(rows,q,1,p).state==="NEGATIVE");check(evidence(rows,q,2,p).state==="UNRESOLVED");
 for(const change of [{scope:"other"},{regime:"low"},{schema:"other"},{x:[1,0]},{x:[0,.3]}])check(evidence(rows,{...q,...change},0,p).state==="UNRESOLVED");
 check(evidence(rows.map(r=>({...r,partition:"test"})),q,0,p).state==="UNRESOLVED");
 check(evidence(rows.map(r=>({...r,settled:q.origin})),q,0,p).state==="UNRESOLVED");
 check(evidence([...rows,...rows],q,0,p).state==="UNRESOLVED");
 check(evidence(rows.slice(0,8),q,0,p).state==="UNRESOLVED");
 const mixed=rows.map((r,i)=>i<4?{...r,cube:cube.map((c,j)=>j===0?[-9,-8]:c)}:r);
 check(evidence(mixed,q,0,p).state==="UNRESOLVED");
 const v=ewmaGuard(raw,q.origin,p.vol);check(v.ok);check(Math.abs(v.bps-Math.sqrt(60))<1e-8);
 check(ewmaGuard([...raw,[q.origin,1,1,1,1e9]],q.origin,p.vol).bps===v.bps);
 check(!ewmaGuard(raw.slice(0,100),q.origin,p.vol).ok);
 check(!ewmaGuard(raw.filter((_,i)=>i!==220),q.origin,p.vol).ok);
 const mask=Array(129).fill(false);mask[0]=mask[1]=mask[2]=mask[3]=true;
 const d=decide(rows,q,raw,mask,p);check(d.action===1&&d.rejected[0]===2&&d.unresolved[0]===3);
 mask[1]=false;check(decide(rows,q,raw,mask,p).route==="NN_RESEARCH_ONLY");
 mask[3]=false;check(decide(rows,q,raw,mask,p).route==="HOLD");
 check(decide(rows,q,raw,mask,{...p,vol:{...p.vol,minBps:50}}).route==="HOLD");
 for(let i=1;i<=2000;i++){const a=[Math.sin(i),Math.cos(i)],b=[Math.sin(i/2),Math.cos(i/2)],d=proximity(a,b,[1,2]),e=proximity(b,a,[1,2]);check(d.rms===e.rms&&d.max===e.max&&d.rms<=d.max+1e-12&&proximity(a,a,[1,2]).rms===0)}
 return {checks:n,synthetic:true};
}
if(typeof module!=='undefined')module.exports={ewmaGuard,proximity,evidence,decide,selftest};
