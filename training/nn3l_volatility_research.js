/* NN.3L: offline diagnostic, no production ABI changes. */
function rawFeatures(bars){
 if(bars.length<201)throw Error("MA200 warmup");
 let tr=[],v=0;const mean=(a)=>a.reduce((s,x)=>s+x,0)/a.length;
 for(let i=0;i<bars.length;i++){const [t,o,h,l,c]=bars[i];if(![t,o,h,l,c].every(Number.isFinite)||l<=0||h<Math.max(o,c)||l>Math.min(o,c)||i&&t<=bars[i-1][0])throw Error("bar");if(i){const p=bars[i-1][4];tr.push(Math.max(h-l,Math.abs(h-p),Math.abs(l-p)));const r=Math.log(c/p);v=i===1?r*r:.94*v+.06*r*r;}}
 const atr=mean(tr.slice(-14)),c=bars.at(-1)[4];if(!(atr>0&&v>0))throw Error("degenerate volatility");
 const closes=bars.map(b=>b[4]),ma=[25,50,100,200].map(n=>mean(closes.slice(-n)));
 return {atr,atrBps:10000*atr/c,ewma:Math.sqrt(v),distance:ma.map(m=>(c-m)/atr),momentum:[1,5,15].map(n=>(c-closes.at(-1-n))/atr),ewmaMomentum:[1,5,15].map(n=>Math.log(c/closes.at(-1-n))/Math.sqrt(v*n)),trend:ma.map((m,i)=>(m-mean(closes.slice(-[25,50,100,200][i]-1,-1)))/atr)};
}

function decode(a){if(a.length!==8||a[3].length!==31||a[7].length!==128||!a[3].every(Number.isFinite)||!Number.isFinite(a[4])||a[4]<=0||a[1]<a[0])throw Error("schema");return {origin:a[0],settled:a[1],start:a[2],x:a[3],vol:a[4],action:a[5],cube:a[7].map(i=>{if(!Number.isInteger(i)||i<0||i>=a[6].length)throw Error("index");const c=a[6][i];if(c&&(!Number.isFinite(c[0])||!Number.isFinite(c[1])||c[0]>c[1]))throw Error("bounds");return c;})};}

function transform(rows){
 let prev=null,v=new Array(30).fill(.04);
 return rows.map(r=>{let delta=new Array(30).fill(0);if(prev&&r.origin-prev.origin===900000){for(let i=0;i<30;i++){const d=r.x[i]-prev.x[i];delta[i]=Math.max(-5,Math.min(5,d/Math.sqrt(Math.max(.0025,v[i]))));v[i]=.94*v[i]+.06*d*d;}}else v.fill(.04);prev=r;return {...r,shape:r.x.slice(0,30),delta};});
}

function experiment(train0,cal0){
 const train=transform(train0.map(decode).sort((a,b)=>a.origin-b.origin)),cal=transform(cal0.map(decode).sort((a,b)=>a.origin-b.origin));
 if(train.length!==994||cal.length!==197||new Set([...train,...cal].map(r=>r.origin)).size!==1191||train.at(-1).settled>=Math.min(...cal.map(r=>r.start)))throw Error("fold");
 const P={threshold:17.17657584273166,radius:.65,axis:2,stressBps:5,minDays:3,minPerDay:2,minWin:.85,marginBps:1,minCoverage:.1,minTrades:30};
 const close=(a,b)=>{let s=0,w=0;for(let i=0;i<30;i++){const d=a.shape[i]-b.shape[i],q=[1,1,2,2,4,4][Math.floor(i/5)];if(Math.abs(d)>P.axis)return false;s+=q*d*d;w+=q;}return Math.sqrt(s/w)<=P.radius;};
 function states(bank,r){const near=bank.filter(a=>a.settled<r.origin&&close(a,r));return Array.from({length:128},(_,j)=>{let last=-Infinity;const days=new Map();for(const a of near){const c=a.cube[j],day=Math.floor(a.origin/86400000),reg=Number(a.vol>=P.threshold);if(!c||a.origin<=last||Math.floor(a.settled/86400000)!==day)continue;const key=day+":"+reg,b=days.get(key)||[0,0,0,0];b[0]++;b[1]+=c[0]-P.stressBps;b[2]+=c[1];b[3]+=Number(c[0]>P.stressBps);days.set(key,b);last=a.settled;}const groups=[...days.entries()].filter(([,b])=>b[0]>=P.minPerDay);const distinct=new Set(groups.map(([k])=>k.split(":")[0])).size;if(distinct<P.minDays)return {state:1,score:0};const lo=Math.min(...groups.map(([,b])=>b[1]/b[0])),hi=Math.max(...groups.map(([,b])=>b[2]/b[0])),win=Math.min(...groups.map(([,b])=>b[3]/b[0]));const cross=new Set(groups.map(([k])=>k.split(":")[1])).size===2;return {state:hi< -P.marginBps?2:lo>P.marginBps&&win>=P.minWin&&cross?3:1,score:lo,cross};});}
 const input=(r,j)=>[...r.shape.map(x=>x/5),...r.delta.map(x=>x/5),Math.log1p(r.vol)/5,j<64?1:-1,(Math.floor(j/16)%4)/3,(Math.floor(j/4)%4)/3,(j%4)/3];
 function collect(rows,bank,online){let samples=[],routed=[],counts={origins:rows.length,high:0,negative:0,positive:0,unresolved:0,missing:0,crossEvidence:0};for(const r of rows){if(r.vol>=P.threshold){counts.high++;const ss=states(bank,r);routed.push({r,ss});for(let j=0;j<128;j++){const c=r.cube[j],s=ss[j];if(!c){counts.missing++;continue;}counts[["","unresolved","negative","positive"][s.state]]++;if(s.cross)counts.crossEvidence++;if(s.state===1)samples.push({r,j,x:input(r,j),y:c[0],p:Number(c[0]>0)});}}if(online)bank.push(r);}return {samples,routed,counts};}
 const a=collect(train,[],true),b=collect(cal,train,false);
 const abs=a.samples.map(s=>Math.abs(s.y)).sort((a,b)=>a-b),scale=Math.max(1,abs[Math.floor(abs.length/2)]);if(!a.samples.length||!b.samples.length)throw Error("sample");
 let seed=419;const rand=()=>{seed=(Math.imul(seed,1664525)+1013904223)>>>0;return seed/4294967296;};
 const D=65,H=12,net={w:Array.from({length:H},()=>Array.from({length:D+1},()=>.15*(rand()-.5))),v:Array.from({length:2},()=>Array.from({length:H+1},()=>.15*(rand()-.5)))};
 function forward(x){if(x.length!==D)throw Error("input");const h=net.w.map(w=>{let s=w[D];for(let j=0;j<D;j++)s+=x[j]*w[j];return Math.tanh(s);});const o=net.v.map(w=>{let s=w[H];for(let i=0;i<H;i++)s+=w[i]*h[i];return s;});return {h,p:1/(1+Math.exp(-Math.max(-50,Math.min(50,o[0])))),y:o[1]};}
 const order=a.samples.map((_,i)=>i),history=[],lr=.002,epochs=5,prior=Array.from({length:128},()=>[0,0,0]);
 for(const s of a.samples){let p=prior[s.j];p[0]++;p[1]+=s.p;p[2]+=s.y;}
 for(let e=0;e<epochs;e++){for(let i=order.length-1;i>0;i--){const j=Math.floor(rand()*(i+1));[order[i],order[j]]=[order[j],order[i]];}let loss=0;for(const k of order){const s=a.samples[k],z=forward(s.x),dp=z.p-s.p,dy=z.y-s.y/scale,g=Math.max(-1,Math.min(1,dy));loss+=-(s.p*Math.log(Math.max(1e-12,z.p))+(1-s.p)*Math.log(Math.max(1e-12,1-z.p)))+(Math.abs(dy)<=1?.5*dy*dy:Math.abs(dy)-.5);const dh=z.h.map((h,i)=>(dp*net.v[0][i]+g*net.v[1][i])*(1-h*h));for(let i=0;i<H;i++){net.v[0][i]-=lr*dp*z.h[i];net.v[1][i]-=lr*g*z.h[i];for(let j=0;j<D;j++)net.w[i][j]-=lr*dh[i]*s.x[j];net.w[i][D]-=lr*dh[i];}net.v[0][H]-=lr*dp;net.v[1][H]-=lr*g;}history.push(loss/order.length);}
 function prediction(s,mode){if(mode==="prior"){const [n,w,y]=prior[s.j];return {p:(w+1)/(n+2),y:n?y/n:0};}const z=forward(s.x);return {p:z.p,y:z.y*scale};}
 function metrics(mode){let bs=0,se=0;for(const s of b.samples){const z=prediction(s,mode);bs+=(z.p-s.p)**2;se+=(z.y-s.y)**2;}return {n:b.samples.length,brier:bs/b.samples.length,rmseBps:Math.sqrt(se/b.samples.length)};}
 function replay(rows,mode,denom){let last=-Infinity,n=0,wins=0,netBps=0,stressBps=0,unscorable=0,blocked=0,proposals=0;for(const {r,ss} of rows){let j=-1,best=0;for(let k=0;k<128;k++){const s=ss[k];if(mode==="minimax"?s.state!==3:s.state!==1)continue;const z=mode==="minimax"?{p:1,y:s.score}:prediction({j:k,x:input(r,k)},mode);if(z.p>=P.minWin&&z.y>best){best=z.y;j=k;}}if(j<0)continue;proposals++;if(r.origin<=last){blocked++;continue;}const c=r.cube[j];last=r.settled;if(!c){unscorable++;continue;}n++;wins+=Number(c[0]>0);netBps+=c[0];stressBps+=c[0]-P.stressBps;}return {origins:denom,proposals,trades:n,wins,accuracy:n?wins/n:null,coverage:n/denom,netBps,stressBps,unscorable,blocked,qualified:false};}
 const replayAll=Object.fromEntries(["prior","specialist","minimax"].map(m=>[m,replay(b.routed,m,cal.length)]));
 const rolling=[0,1].map(i=>{const lo=Math.floor(cal.length*i/2),hi=Math.floor(cal.length*(i+1)/2);return {start:cal[lo].origin,end:cal[hi-1].origin,specialist:replay(b.routed.filter(({r})=>r.origin>=cal[lo].origin&&r.origin<=cal[hi-1].origin),"specialist",hi-lo)};});
 return {policy:P,scale,train:a.counts,calibration:b.counts,history,metrics:{prior:metrics("prior"),specialist:metrics("specialist")},replay:replayAll,rolling,net,prior,architecture:[D,H,2],epochs,qualified:false,testLoaded:false,scope:"binance_usdm:XAUUSDT",limitations:"Packed 31-feature surface; EWMA changes are proxies, not raw-bar return EWMA. OHLC labels, cost stress hypothetical. Fixed bank rolling diagnostics, not independent test. No native HF-X or intratrade SL/TP reset."};
}
module.exports={rawFeatures,decode,transform,experiment};
