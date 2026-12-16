/* NN.3N offline conditional protection research, not executable. */
function build(raw,warm){
 const M=60000,frames=[1,5,15,30,60,240],mean=a=>a.reduce((s,x)=>s+x,0)/a.length;
 const validate=(a,k)=>{if(!a.length||a[0][0]%(k*M))throw Error("align");for(let i=0;i<a.length;i++){const b=a[i];if(b.length!==6||!b.every(Number.isFinite)||b[0]!==a[0][0]+i*k*M||b[3]<=0||b[3]>Math.min(b[1],b[4])||b[2]<Math.max(b[1],b[4])||b[5]<0)throw Error("bar");}};
 validate(raw,1);
 const all=frames.map(k=>{const a=[];for(let i=0;i+k<=raw.length;i+=k){const q=raw.slice(i,i+k);a.push([q[0][0],q[0][1],Math.max(...q.map(b=>b[2])),Math.min(...q.map(b=>b[3])),q.at(-1)[4],0]);}const w=warm[k]||[];if(w.length){validate(w,k);if(w.at(-1)[0]+k*M!==raw[0][0])throw Error("gap");}return w.concat(a);});
 const origins=[],events=[],cov=frames.map(()=>0),clip=x=>Math.max(-8,Math.min(8,x));
 let eligible=0;
 for(let i=3000;i+60<=raw.length;i+=15){const origin=raw[i][0],entry=raw[i][1],x=[],starts=[];let atrH1=0;
 for(let f=0;f<6;f++){const a=all[f].filter(b=>b[0]+frames[f]*M<=origin).slice(-201);if(a.length!==201)throw Error("201 warmup "+f);cov[f]++;starts.push(a[0][0]);const b=a.at(-1),c=b[4],atr=mean(a.slice(-14).map((z,j)=>{const p=a[a.length-15+j][4];return Math.max(z[2]-z[3],Math.abs(z[2]-p),Math.abs(z[3]-p));}));if(!(atr>0))throw Error("ATR");if(f===4)atrH1=atr;
 let v=0;const hist=a.slice(-50);for(let j=1;j<hist.length;j++){let r=Math.log(hist[j][4]/hist[j-1][4]);v=j===1?r*r:.94*v+.06*r*r;}if(!(v>0))throw Error("EWMA");
 x.push(clip((c-b[1])/atr),clip((b[2]-Math.max(b[1],c))/atr),clip((Math.min(b[1],c)-b[3])/atr));
 for(let k of [1,5,15])x.push(clip(Math.log(c/a.at(-1-k)[4])/Math.sqrt(v*k)));
 for(let n of [25,50,100,200])x.push(clip((c-mean(a.slice(-n).map(z=>z[4])))/atr),clip((c-a.at(-1-n)[4])/(n*atr)));
 }
 const scale=10000*atrH1/entry,cost=10/scale;const r={origin,start:Math.min(...starts),settled:origin+60*M-1,x,scale};origins.push(r);
 for(let side of [1,-1])for(let [hi,horizon] of [5,15,30,60].entries())for(let [si,stop] of [.25,.5,.75,1].entries())for(let [ti,target] of [.5,1,1.5,2].entries()){
 if((target-cost)/(stop+cost)<1.1)continue;eligible++;const signed=p=>side*(p-entry)/atrH1;
 function touch(b,sl,tp){const o=signed(b[1]),a=signed(b[2]),z=signed(b[3]),l=Math.min(a,z),h=Math.max(a,z);if(o<=sl)return [o,o];if(o>=tp)return [tp,tp];if(l<=sl&&h>=tp)return [sl,tp];if(l<=sl)return [sl,sl];if(h>=tp)return [tp,tp];return null;}
 function tail(j,sl,tp){for(;j<horizon;j++){const hit=touch(raw[i+j],sl,tp);if(hit)return hit;}const c=signed(raw[i+horizon-1][4]);return [c,c];}
 for(let j=0;j<horizon-1;j++){const b=raw[i+j];if(touch(b,-stop,target))break;if(j<2)continue;
 const c=signed(b[4]),m=signed(b[4])-signed(raw[i+j-2][4]),prev=signed(raw[i+j-1][4]),kind=c>=.5*target&&m>0?1:c>=.25*target&&m<0&&c<prev?2:0;if(!kind)continue;
 const newSL=Math.max(-stop,c-(kind===1?.5:.25)),newTP=kind===1?target+.5:target;
 if(newSL>=c||newSL>=newTP)continue;
 const fixed=tail(j+1,-stop,target),alt=tail(j+1,newSL,newTP);
 const dx=[c/target,m,j/horizon,(c-prev),stop,target,horizon/60,cost,kind===1?1:-1,...x.slice(0,14).map(v=>v/8)];
 const low=alt[0]-fixed[1],upper=alt[1]-fixed[0],margin=1/scale;
 events.push({origin,at:origin+(j+1)*M,settled:origin+horizon*M-1,day:Math.floor(origin/86400000),key:[kind,side,hi,si,ti].join(":"),kind,side,dx,scale,low,upper,fixed,alt,win:low>margin?1:upper< -margin?0:null});break;
 }
 }
 }
 return {origins,events,cov,eligible};
}

function experiment(A,B){
 if(A.origins.at(-1).settled>=Math.min(...B.origins.map(r=>r.start)))throw Error("purge");
 const P={radius:.35,axis:1.5,minDays:3,minPerDay:2,minWin:.85,marginBps:1,stressBps:5};
 const bank=new Map(),add=e=>{let b=bank.get(e.key)||[];b.push(e);bank.set(e.key,b);};
 function recognize(e){const pool=bank.get(e.key)||[],days=new Map();let last=-Infinity;for(const q of pool){if(q.settled>=e.at||q.origin<=last||Math.floor(q.settled/86400000)!==q.day)continue;let d=0,m=0;for(let k=0;k<e.dx.length;k++){let z=Math.abs(e.dx[k]-q.dx[k]);d+=z*z;m=Math.max(m,z);}if(m>P.axis||Math.sqrt(d/e.dx.length)>P.radius)continue;
 const a=days.get(q.day)||[0,0,0,0];a[0]++;a[1]+=q.low;a[2]+=q.upper;a[3]+=Number(q.low*e.scale>P.marginBps);days.set(q.day,a);last=q.settled;}
 const ds=[...days.values()].filter(x=>x[0]>=P.minPerDay);if(ds.length<P.minDays)return {state:1};const lo=Math.min(...ds.map(x=>x[1]/x[0]*e.scale)),hi=Math.max(...ds.map(x=>x[2]/x[0]*e.scale)),w=Math.min(...ds.map(x=>x[3]/x[0]));return {state:hi< -P.marginBps?2:lo>P.marginBps&&w>=P.minWin?3:1,lo,hi};}
 const tr=[],ca=[],tc=[0,0,0,0],cc=[0,0,0,0];
 for(const e of A.events){const r=recognize(e);tc[r.state]++;tr.push({...e,...r});add(e);}
 for(const e of B.events){const r=recognize(e);cc[r.state]++;ca.push({...e,...r});}
 const train=tr.filter(e=>e.state===1&&e.win!==null),cal=ca.filter(e=>e.state===1&&e.win!==null),D=23,H=8;
 let seed=391;const rand=()=>{seed=(Math.imul(seed,1664525)+1013904223)>>>0;return seed/4294967296;};
 const net={w:Array.from({length:H},()=>Array.from({length:D+1},()=>.1*(rand()-.5))),v:Array.from({length:2},()=>Array.from({length:H+1},()=>.1*(rand()-.5)))};
 function forward(x){if(x.length!==D)throw Error("dim");const h=net.w.map(w=>Math.tanh(w[D]+x.reduce((s,z,i)=>s+z*w[i],0))),o=net.v.map(w=>w[H]+h.reduce((s,z,i)=>s+z*w[i],0));return {h,p:1/(1+Math.exp(-Math.max(-40,Math.min(40,o[0])))),y:o[1]};}
 const history=[],order=train.map((_,i)=>i);
 if(!order.length||!cal.length)throw Error("no labeled misses");
 for(let epoch=0;epoch<8;epoch++){for(let i=order.length-1;i>0;i--){let j=Math.floor(rand()*(i+1));[order[i],order[j]]=[order[j],order[i]];}let loss=0;for(const k of order){const e=train[k],x=e.dx,z=forward(x),dp=z.p-e.win,dy=z.y-e.low,g=Math.max(-1,Math.min(1,dy)),lr=.005;loss+=(dp*dp+dy*dy);const dh=z.h.map((h,i)=>(dp*net.v[0][i]+g*net.v[1][i])*(1-h*h));for(let i=0;i<H;i++){net.v[0][i]-=lr*dp*z.h[i];net.v[1][i]-=lr*g*z.h[i];for(let j=0;j<D;j++)net.w[i][j]-=lr*dh[i]*x[j];net.w[i][D]-=lr*dh[i];}net.v[0][H]-=lr*dp;net.v[1][H]-=lr*g;}history.push(loss/order.length);}
 const prior=train.reduce((s,e)=>[s[0]+e.win,s[1]+e.low],[0,0]).map(x=>x/train.length);
 function metrics(fn){let bs=0,se=0;for(const e of cal){const z=fn(e);bs+=(z.p-e.win)**2;se+=((z.y-e.low)*e.scale)**2;}return {n:cal.length,brier:bs/cal.length,rmseBps:Math.sqrt(se/cal.length)};}
 function replay(mode,rows){let accepted=0,win=0,loss=0,uncertain=0,delta=0,upper=0,origins=new Set();for(const e of rows){const z=forward(e.dx);const yes=mode==="always"||mode==="minimax"&&e.state===3||mode==="hybrid"&&(e.state===3||e.state===1&&z.p>=P.minWin&&z.y*e.scale>P.marginBps);if(!yes)continue;accepted++;origins.add(e.origin);if(e.win===1)win++;else if(e.win===0)loss++;else uncertain++;delta+=e.low*e.scale;upper+=e.upper*e.scale;}return {events:rows.length,accepted,win,loss,uncertain,accuracy:accepted?win/accepted:null,coverage:accepted/rows.length,distinctOrigins:origins.size,pairedLowerDeltaBps:delta,pairedUpperDeltaBps:upper,qualified:false};}
 function summary(rows){return {events:rows.length,extension:rows.filter(e=>e.kind===1).length,reversal:rows.filter(e=>e.kind===2).length,positive:rows.filter(e=>e.win===1).length,negative:rows.filter(e=>e.win===0).length,neutralOrAmbiguous:rows.filter(e=>e.win===null).length};}
 return {policy:P,training:{...summary(tr),states:tc,labeledMisses:train.length},calibration:{...summary(ca),states:cc,labeledMisses:cal.length},metrics:{prior:metrics(()=>({p:prior[0],y:prior[1]})),specialist:metrics(e=>forward(e.dx))},history,replay:Object.fromEntries(["always","minimax","hybrid"].map(m=>[m,replay(m,ca)])),byKind:Object.fromEntries([1,2].map(k=>[k,replay("always",ca.filter(e=>e.kind===k))])),net,architecture:[D,H,2],qualified:false,testLoaded:false};
}
module.exports={build,experiment};
