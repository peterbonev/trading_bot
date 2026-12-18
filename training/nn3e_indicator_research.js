/* NN.3E OHLC research indicators: fixed 50 closed bars per frame.
 SMA 5/10/25/50, window-seeded EMA MACD, simple RSI14, momentum,
 BB20, last-closed-frame Fibonacci pivots, 50-bar retracements,
 2/3/4-candle heuristic features. Not native indicator parity.
 Sequential replay uses one position and exits only after the exit bar closes.
 No executable quote or funding model. */
function indicator(frames,origin){
 const steps=[1,5,15,30,60,240],out=[],votes=[];
 for(let f=0;f<6;f++){
 const a=frames[f],k=steps[f],end=Math.floor((origin-a[0][0])/(k*60000));if(end<50||end>a.length||a[end-1][0]+k*60000>origin)throw Error("closed window");
 const h=a.slice(end-50,end),c=h.map(b=>b[4]),p=c[49],mean=v=>v.reduce((s,x)=>s+x,0)/v.length,rel=x=>10000*(p-x)/p;
 const sma=n=>mean(c.slice(-n)),ema=(v,n)=>{let z=v[0];return v.map(x=>z+=(2/(n+1))*(x-z))},fast=ema(c,12),slow=ema(c,26),mac=fast.map((v,i)=>v-slow[i]),sig=ema(mac,9);
 let u=0,d=0;for(let i=36;i<50;i++){let x=c[i]-c[i-1];u+=Math.max(0,x);d+=Math.max(0,-x)}const rsi=u+d?u/(u+d):.5;
 const mid=sma(20),sd=Math.sqrt(mean(c.slice(-20).map(x=>(x-mid)**2))),last=h[49],prev=h[48],P=(last[2]+last[3]+last[4])/3,R=last[2]-last[3];
 const rng=Math.max(...h.map(b=>b[2]))-Math.min(...h.map(b=>b[3])),lo=Math.min(...h.map(b=>b[3]));
 const b=last[4]-last[1],b1=prev[4]-prev[1],b2=h[47][4]-h[47][1],b3=h[46][4]-h[46][1],s=Math.sign;
 const bodyRatio=x=>10000*(x[4]-x[1])/p,wick=x=>x[2]>x[3]?Math.abs(x[4]-x[1])/(x[2]-x[3]):0;
 const engulf=(b>0&&b1<0&&last[1]<=prev[4]&&last[4]>=prev[1])?1:(b<0&&b1>0&&last[1]>=prev[4]&&last[4]<=prev[1])?-1:0;
 const star=(b2<0&&Math.abs(b1)<Math.abs(b2)*.35&&b>0&&last[4]>(h[47][1]+h[47][4])/2)?1:(b2>0&&Math.abs(b1)<Math.abs(b2)*.35&&b<0&&last[4]<(h[47][1]+h[47][4])/2)?-1:0;
 const three=s(b)===s(b1)&&s(b)===s(b2)?s(b):0,four=three===s(b3)?three:0;
 const v=[rel(sma(5)),rel(sma(10)),rel(sma(25)),rel(sma(50)),10000*mac[49]/p,10000*sig[49]/p,10000*(mac[49]-sig[49])/p,rsi*2-1,rel(c[39]),rel(c[29]),rel(mid),10000*sd/p,sd?(p-mid)/(2*sd):0,rel(P),... [.382,.618,1].flatMap(q=>[rel(P+q*R),rel(P-q*R)]),...[.236,.382,.5,.618,.786].map(q=>rel(lo+q*rng)),...h.slice(-4).map(bodyRatio),...h.slice(-4).map(wick),engulf,star,three,four,10000*(last[2]-Math.max(last[1],last[4]))/p,10000*(Math.min(last[1],last[4])-last[3])/p,10000*rng/p,rel(c[48]),rel(c[44]),(origin%(k*60000))/(k*60000),mean(h.map(x=>Math.sign(x[4]-x[1])))];
 if(v.length!==44||!v.every(Number.isFinite))throw Error("indicator width "+v.length);
 out.push(...v);votes.push(s(v[2])+s(v[3])+s(v[6])+s(v[8]));
 }
 return {x:out,votes};
}
function fitNorm(rows){
 const n=264,mean=Array(n).fill(0),scale=Array(n).fill(0);if(!rows.length)throw Error("empty");
 for(const r of rows){if(r.x.length!==n||!r.x.every(Number.isFinite))throw Error("norm");for(let i=0;i<n;i++)mean[i]+=r.x[i]/rows.length}
 for(const r of rows)for(let i=0;i<n;i++)scale[i]+=(r.x[i]-mean[i])**2/rows.length;
 return {mean,scale:scale.map(x=>Math.max(1e-6,Math.sqrt(x)))};
}
function normalize(x,n){if(x.length!==264||n.mean.length!==264||n.scale.length!==264||!x.every(Number.isFinite)||!n.mean.every(Number.isFinite)||!n.scale.every(s=>Number.isFinite(s)&&s>0))throw Error("norm");return x.map((v,i)=>Math.max(-8,Math.min(8,(v-n.mean[i])/n.scale[i])))}
function baseline(votes,mask){
 const score=votes[4]+votes[5]+votes[2];if(Math.abs(score)<4)return 0;const side=score>0?0:1;
 for(const si of [0,1,2,3])for(const ti of [2,3,1,0]){const k=1+side*64+16+si*4+ti;if(mask[k])return k}return 0;
}
function replay(rows,choices){
 if(rows.length!==choices.length)throw Error("replay length");
 let next=0,n=0,wins=0,net=0,upper=0,blocked=0,invalid=0,correct=0;
 for(let i=0;i<rows.length;i++){const r=rows[i],j=choices[i];if(!j)continue;if(!r.mask[j]){invalid++;continue}if(r.origin<next){blocked++;continue}
 const c=r.cube[j-1];n++;net+=c[0];upper+=c[1];wins+=Number(c[0]>0);correct+=Number((j<=64?1:2)===r.t.action);next=r.origin+(c[2]+1)*60000;
 }return {trades:n,lower_positive:wins,lower_bps:net,upper_bps:upper,overlap_blocked:blocked,invalid,direction_correct:correct};
}
function selftest(){
 const origin=240*60000*1000,frames=[1,5,15,30,60,240].map(k=>Array.from({length:51},(_,i)=>{let p=2000+i*.1;return [origin+(i-50)*k*60000,p,p+1,p-1,p+.1,10]}));
 const q=indicator(frames,origin);if(q.x.length!==264||q.votes.length!==6)throw Error("shape");
 const prefix=frames.map(a=>a.slice(0,50));if(JSON.stringify(q)!==JSON.stringify(indicator(prefix,origin)))throw Error("future");
 const scaled=frames.map(a=>a.map(b=>[b[0],...b.slice(1,5).map(x=>10*x),b[5]]));let err=0;const z=indicator(scaled,origin);for(let i=0;i<264;i++)err=Math.max(err,Math.abs(z.x[i]-q.x[i]));if(err>1e-8)throw Error("scale");
 return {shape:264,prefix:true,scale_error:err};
}
if(typeof module!=="undefined")module.exports={indicator,fitNorm,normalize,baseline,replay,selftest};
