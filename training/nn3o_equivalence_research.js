/* NN.3O research only. Empirical equivalence does not authorize production transfer. */
function run(folds,protection,teacher){
 const P={highCut:17.17657584273166,marginBps:1,stressBps:5,win:.85,radius:.65,axis:2.5,minDays:3,minPerDay:2,equivalenceToleranceBps:1,minPairOrigins:20};
 const M=60000,day=86400000;
 function build(f){let a=protection.build(f.raw,f.warm),b=teacher.build(f.raw,f.warm[240].slice(-50),true);
 if(a.origins.length!==b.rows.length)throw Error("origin count");
 return {rows:a.origins.map((r,i)=>{let q=b.rows[i];if(r.origin!==q.origin_ms)throw Error("origin");return {...r,cube:q.cube.map(c=>c?{lo:(c[0]+10)/r.scale,hi:(c[1]+10)/r.scale}:null)};}),events:a.events};}
 const [A,B]=folds.map(build);if(A.rows.at(-1).settled>=Math.min(...B.rows.map(r=>r.start)))throw Error("purge");
 const geo=j=>[j<64?1:-1,(Math.floor(j/16)%4)/3,(Math.floor(j/4)%4)/3,(j%4)/3];
 function cls(lo,hi,margin){return lo>margin?2:hi< -margin?0:lo>=-margin&&hi<=margin?1:-1;}
 function pairs(bank,at){const out=Array.from({length:128},()=>[]);let tested=0,passed=0;
 for(let j=0;j<128;j++)for(let k=j+1;k<128;k++){const a=geo(j),b=geo(k);if(a[0]!==b[0]||a[1]!==b[1]||Math.abs(a[2]-b[2])+Math.abs(a[3]-b[3])>.334)continue;tested++;
 let last=-Infinity,n=0,days=new Set(),max=0;for(const r of bank){if(r.settled>=at||r.origin<=last)continue;const x=r.cube[j],y=r.cube[k];if(!x||!y)continue;n++;last=r.settled;days.add(Math.floor(r.origin/day));max=Math.max(max,Math.abs(x.lo-y.hi)*r.scale,Math.abs(x.hi-y.lo)*r.scale);}
 if(n>=P.minPairOrigins&&days.size>=P.minDays&&max<=P.equivalenceToleranceBps){out[j].push(k);out[k].push(j);passed++;}
 }return {out,tested,passed};}
 const eq=pairs(A.rows,B.rows[0].origin);
 function distance(a,b){let sum=0;for(let i=0;i<84;i++){const d=a[i]-b[i];if(Math.abs(d)>P.axis)return false;sum+=d*d;}return Math.sqrt(sum/84)<=P.radius;}
 function route(bank,r,edges){const near=bank.filter(s=>s.settled<r.origin&&distance(s.x,r.x));return r.cube.map((c,j)=>{if(!c)return 0;let last=-Infinity,days=new Map();for(const s of near){let d=s.cube[j],transferred=false;if(!d){for(const k of edges[j])if(s.cube[k]){d=s.cube[k];transferred=true;break;}}if(!d||s.origin<=last||Math.floor(s.settled/day)!==Math.floor(s.origin/day))continue;const key=Math.floor(s.origin/day),v=days.get(key)||[0,0,0,0];let lo=d.lo*r.scale-15-(transferred?P.equivalenceToleranceBps:0),hi=d.hi*r.scale-10+(transferred?P.equivalenceToleranceBps:0);v[0]++;v[1]+=lo;v[2]+=hi;v[3]+=Number(lo>P.marginBps);days.set(key,v);last=s.settled;}
 const ds=[...days.values()].filter(v=>v[0]>=P.minPerDay);if(ds.length<P.minDays)return 1;return Math.max(...ds.map(v=>v[2]/v[0]))< -P.marginBps?2:Math.min(...ds.map(v=>v[1]/v[0]))>P.marginBps&&Math.min(...ds.map(v=>v[3]/v[0]))>=P.win?3:1;});}
 // Transfer is diagnostic only: a finite empirical bound is not an out-of-sample guarantee.
 const noEdges=Array.from({length:128},()=>[]);function gather(rows,bank,online){let samples=[],routed=[],counts=[0,0,0,0],labels=[0,0,0,0];for(const r of rows){if(r.scale>=P.highCut){const states=route(bank,r,noEdges);routed.push({r,states});let n=states.filter(x=>x===1).length;for(let j=0;j<128;j++){counts[states[j]]++;if(states[j]!==1)continue;const c=r.cube[j],lo=c.lo*r.scale-10,hi=c.hi*r.scale-10,y=cls(lo,hi,P.marginBps);labels[y<0?3:y]++;if(y>=0)samples.push({origin:r.origin,j,x:[...r.x.map(z=>z/8),Math.min(2,10/r.scale),...geo(j)],y,v:c.lo,scale:r.scale,w:1/n});}}if(online)bank.push(r);}return {samples,routed,counts,labels};}
 const tr=gather(A.rows,[],true),ca=gather(B.rows,A.rows,false);
 function protectionRows(events,bank,online){const samples=[],counts=[0,0,0,0],states=[0,0,0,0];let map=new Map();for(const e of bank){const k=e.kind+":"+e.side;let a=map.get(k)||[];a.push(e);map.set(k,a);}for(const e of events){const key=e.kind+":"+e.side,pool=map.get(key)||[];let last=-Infinity,ds=new Map();for(const q of pool){if(q.settled>=e.at||q.origin<=last||Math.floor(q.settled/day)!==q.day)continue;let d=0,m=0;for(let i=0;i<e.dx.length;i++){let z=Math.abs(e.dx[i]-q.dx[i]);d+=z*z;m=Math.max(m,z);}if(m>1.5||Math.sqrt(d/e.dx.length)>.35)continue;const a=ds.get(q.day)||[0,0,0,0];a[0]++;a[1]+=q.low*e.scale;a[2]+=q.upper*e.scale;a[3]+=Number(q.low*e.scale>1);ds.set(q.day,a);last=q.settled;}
 const v=[...ds.values()].filter(x=>x[0]>=2);let state=v.length<3?1:Math.max(...v.map(x=>x[2]/x[0]))< -1?2:Math.min(...v.map(x=>x[1]/x[0]))>1&&Math.min(...v.map(x=>x[3]/x[0]))>=.85?3:1;states[state]++;
 const y=cls(e.low*e.scale,e.upper*e.scale,1);counts[y<0?3:y]++;if(state===1&&y>=0)samples.push({origin:e.origin,j:e.kind,x:e.dx,y,v:e.low,scale:e.scale,w:1});if(online){pool.push(e);map.set(key,pool);}}
 return {samples,counts,states};}
 const pt=protectionRows(A.events,[],true),pc=protectionRows(B.events,A.events,false);
 function fit(train,cal,D,H,seed){if(!train.length||!cal.length)throw Error("no labels");let rand=()=>{seed=(Math.imul(seed,1664525)+1013904223)>>>0;return seed/4294967296;};
 const net={w:Array.from({length:H},()=>Array.from({length:D+1},()=>.1*(rand()-.5))),v:Array.from({length:4},()=>Array.from({length:H+1},()=>.1*(rand()-.5)))};
 function forward(x){if(x.length!==D)throw Error("dim");const h=net.w.map(w=>Math.tanh(w[D]+x.reduce((s,z,i)=>s+z*w[i],0))),o=net.v.map(w=>w[H]+h.reduce((s,z,i)=>s+z*w[i],0));const max=Math.max(...o.slice(0,3)),p=o.slice(0,3).map(v=>Math.exp(v-max)),sum=p.reduce((a,b)=>a+b,0);return {h,p:p.map(x=>x/sum),v:o[3]};}
 const groups=new Map();for(const s of train){groups.set(s.origin,(groups.get(s.origin)||0)+1);}
 const order=train.map((_,i)=>i),history=[],priors=new Map();
 for(const s of train){let p=priors.get(s.j)||[1,1,1,0,0];p[s.y]++;p[3]+=s.v;p[4]++;priors.set(s.j,p);}
 for(let e=0;e<5;e++){for(let i=order.length-1;i>0;i--){const j=Math.floor(rand()*(i+1));[order[i],order[j]]=[order[j],order[i]];}let loss=0;for(const k of order){const s=train[k],z=forward(s.x),d=z.p.map((p,i)=>p-Number(i===s.y)),err=z.v-s.v;d.push(Math.max(-1,Math.min(1,err)));const lr=.003*Math.min(2,32/groups.get(s.origin));loss+=-Math.log(Math.max(1e-12,z.p[s.y]))+(Math.abs(err)<=1?.5*err*err:Math.abs(err)-.5);const dh=z.h.map((h,i)=>d.reduce((v,g,j)=>v+g*net.v[j][i],0)*(1-h*h));for(let i=0;i<H;i++){for(let j=0;j<4;j++)net.v[j][i]-=lr*d[j]*z.h[i];for(let j=0;j<D;j++)net.w[i][j]-=lr*dh[i]*s.x[j];net.w[i][D]-=lr*dh[i];}for(let j=0;j<4;j++)net.v[j][H]-=lr*d[j];}history.push(loss/order.length);}
 function prior(s){const p=priors.get(s.j)||[1,1,1,0,0],sum=p[0]+p[1]+p[2];return {p:p.slice(0,3).map(x=>x/sum),v:p[4]?p[3]/p[4]:0};}
 function metrics(fn){let bs=0,se=0,correct=0,accepted=0,wins=0,delta=0;for(const s of cal){const z=fn(s);bs+=z.p.reduce((v,p,i)=>v+(p-Number(i===s.y))**2,0);se+=((z.v-s.v)*s.scale)**2;correct+=Number(z.p.indexOf(Math.max(...z.p))===s.y);if(z.p[2]>=P.win&&z.v*s.scale>1){accepted++;wins+=Number(s.y===2);delta+=s.v*s.scale;}}return {n:cal.length,brier:bs/cal.length,rmseBps:Math.sqrt(se/cal.length),accuracy:correct/cal.length,candidateAccepted:accepted,candidateWins:wins,candidateGrossOrDeltaBps:delta};}
 return {net,history,metrics:{prior:metrics(prior),specialist:metrics(s=>forward(s.x))},architecture:[D,H,4],predict:forward};}
 const en=fit(tr.samples,ca.samples,89,12,917),pn=fit(pt.samples,pc.samples,23,8,929);
 let trades=0,wins=0,net=0,stress=0,last=-Infinity;for(const {r,states} of ca.routed){let best=-Infinity,j=-1;for(let k=0;k<128;k++){if(states[k]!==1&&states[k]!==3)continue;const z=en.predict([...r.x.map(v=>v/8),Math.min(2,10/r.scale),...geo(k)]),score=z.v*r.scale-15;if(z.p[2]>=P.win&&score>1&&score>best){best=score;j=k;}}if(j<0||r.origin<=last)continue;const v=r.cube[j].lo*r.scale-10;trades++;wins+=Number(v>1);net+=v;stress+=v-5;last=r.settled;}
 const transferCounts=[0,0,0,0];for(const {r} of ca.routed){const s=route(A.rows,r,eq.out);for(const k of s)transferCounts[k]++;}
 const strip=z=>({net:z.net,history:z.history,metrics:z.metrics,architecture:z.architecture});
 return {policy:P,origins:{train:A.rows.length,calibration:B.rows.length},entry:{trainStates:tr.counts,calibrationStates:ca.counts,trainLabels:tr.labels,calibrationLabels:ca.labels,...strip(en),replay:{trades,wins,accuracy:trades?wins/trades:null,coverage:trades/B.rows.length,netBps:net,stressBps:stress}},protection:{trainLabels:pt.counts,calibrationLabels:pc.counts,trainStates:pt.states,calibrationStates:pc.states,...strip(pn)},equivalence:{tested:eq.tested,passed:eq.passed,edges:eq.out,transferCounts,productionTransfer:false},testLoaded:false,qualified:false};
}
module.exports={run};
