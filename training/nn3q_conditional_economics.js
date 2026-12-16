/* NN.3Q research only; empirical scenario bounds, not calibrated or executable. */
function economicResearch(folds, protection, teacher) {
 const P={highCut:17.17657584273166,margin:1,cost:10,stress:5,k:24,minNeighbors:12,minDays:3,minPerDay:2,minProbability:.85,minCoverage:.1,minTrades:30,epochs:12,pairs:16,lr:.006};
 const day=86400000,D=89,H=12;
 const geo=j=>[j<64?1:-1,(Math.floor(j/16)%4)/3,(Math.floor(j/4)%4)/3,(j%4)/3];
 const eligible=(r,j)=>{const g=geo(j),s=.25+g[2]*.75,t=.5+g[3]*1.5;return (t*r.scale-P.cost)/(s*r.scale+P.cost)>=1.1};
 function build(f){const a=protection.build(f.raw,f.warm),b=teacher.build(f.raw,f.warm[240].slice(-50),true);if(a.origins.length!==b.rows.length)throw Error("origin count");return a.origins.map((r,i)=>{const q=b.rows[i];if(r.origin!==q.origin_ms||r.x.length!==84||!Number.isFinite(r.scale)||r.scale<=0)throw Error("origin");for(let j=0;j<128;j++){const c=q.cube[j];if(Boolean(c)!==eligible(r,j)||c&&(!Number.isFinite(c[0])||!Number.isFinite(c[1])||c[0]>c[1]))throw Error("cube contract");}return {...r,cube:q.cube};});}
 const [A,B]=folds.map(build);if(A.at(-1).settled>=Math.min(...B.map(r=>r.start)))throw Error("purge");
 const train=A.filter(r=>r.scale>=P.highCut),cal=B.filter(r=>r.scale>=P.highCut);
 const x=(r,j)=>[...r.x.map(z=>z/8),Math.min(2,P.cost/r.scale),...geo(j)];
 let seed=3917;const rand=()=>{seed=(Math.imul(seed,1664525)+1013904223)>>>0;return seed/4294967296};
 const w=Array.from({length:H},()=>Array.from({length:D+1},()=>.15*(rand()-.5))),v=Array.from({length:H},()=>.15*(rand()-.5));
 function forward(a){const h=w.map(z=>Math.tanh(z[D]+a.reduce((s,t,i)=>s+t*z[i],0)));return {h,score:h.reduce((s,t,i)=>s+t*v[i],0)};}
 const groups=train.map(r=>({r,pos:r.cube.flatMap((c,j)=>c&&c[0]>P.margin?[j]:[]),neg:r.cube.flatMap((c,j)=>c&&c[1]<-P.margin?[j]:[])})).filter(g=>g.pos.length&&g.neg.length);
 if(!groups.length)throw Error("no ranking pairs");
 let history=[],pairs=0,hardPairs=0;
 for(let epoch=0;epoch<P.epochs;epoch++){let sum=0,n=0;const order=groups.slice();for(let i=order.length-1;i>0;i--){const j=Math.floor(rand()*(i+1));[order[i],order[j]]=[order[j],order[i]];}
  for(const g of order)for(let k=0;k<P.pairs;k++){const a=g.pos[Math.floor(rand()*g.pos.length)],ga=geo(a),hard=g.neg.filter(j=>{const b=geo(j);return ga[0]===b[0]&&ga[1]===b[1]&&Math.abs(ga[2]-b[2])+Math.abs(ga[3]-b[3])<=.334;});const pool=k%2===0&&hard.length?hard:g.neg,b=pool[Math.floor(rand()*pool.length)];hardPairs+=Number(pool===hard);
   const xa=x(g.r,a),xb=x(g.r,b),za=forward(xa),zb=forward(xb),delta=za.score-zb.score,grad=-1/(1+Math.exp(delta));sum+=Math.log1p(Math.exp(-delta));n++;pairs++;
   for(let h=0;h<H;h++){const va=v[h],da=grad*va*(1-za.h[h]**2),db=-grad*va*(1-zb.h[h]**2);for(let i=0;i<D;i++)w[h][i]-=P.lr*(da*xa[i]+db*xb[i]);w[h][D]-=P.lr*(da+db);v[h]-=P.lr*grad*(za.h[h]-zb.h[h]);}
  }history.push(sum/n);
 }
 const mean=a=>a.length?a.reduce((s,z)=>s+z,0)/a.length:null;
 const q=(a,p)=>{if(!a.length)return null;const b=a.slice().sort((x,y)=>x-y);return b[Math.floor(p*(b.length-1))];};
 const bank=Array.from({length:128},(_,j)=>train.flatMap(r=>r.cube[j]?[{r,h:forward(x(r,j)).h,c:r.cube[j]}]:[]));
 function distribution(r,j,z){
  const pool=bank[j].map(a=>({a,d:a.h.reduce((s,t,i)=>s+(t-z.h[i])**2,0)/H})).sort((a,b)=>a.d-b.d||a.a.r.origin-b.a.r.origin);
  const selected=[];for(const {a,d} of pool){if(a.r.settled>=r.origin||selected.some(b=>!(a.r.settled<b.a.r.origin||b.a.r.settled<a.r.origin)))continue;selected.push({a,d});if(selected.length===P.k)break;}
  if(selected.length<P.minNeighbors)return null;
  const ds=new Map(),l=[],u=[];for(const {a} of selected){const k=Math.floor(a.r.origin/day);if(k!==Math.floor(a.r.settled/day))continue;const lo=(a.c[0]+P.cost)*r.scale/a.r.scale-P.cost-P.stress,hi=(a.c[1]+P.cost)*r.scale/a.r.scale-P.cost;l.push(lo);u.push(hi);const g=ds.get(k)||[];g.push([lo,hi]);ds.set(k,g);}
  if(l.length<P.minNeighbors)return null;
  const days=[...ds.values()].filter(g=>g.length>=P.minPerDay);const pLow=mean(l.map(t=>Number(t>P.margin))),pHigh=mean(u.map(t=>Number(t>P.margin)));
  const positive=l.filter(t=>t>0),negative=u.filter(t=>t<0).map(t=>-t),lossPossible=l.filter(t=>t<0).map(t=>-t);
  const worst=days.length>=P.minDays?Math.min(...days.map(g=>mean(g.map(t=>t[0])))):null,best=days.length>=P.minDays?Math.max(...days.map(g=>mean(g.map(t=>t[1])))):null,dayP=days.length>=P.minDays?Math.min(...days.map(g=>mean(g.map(t=>Number(t[0]>P.margin))))):null;
  return {n:l.length,days:days.length,pLow,pHigh,positiveMean:mean(positive),negativeMean:mean(negative),possibleLossMean:mean(lossPossible),q10:q(l,.1),q50:q(l,.5),q90:q(u,.9),lowerMean:mean(l),upperMean:mean(u),worst,best,dayP,distance:selected.at(-1).d};
 }
 const stats={origins:cal.length,rankedOrigins:0,topPositive:0,topStressPositive:0,oraclePositive:0,oracleStressPositive:0,baselineTopPositive:0,distributionCandidates:0,positiveEvidence:0,negativeEvidence:0,uncertain:0,insufficient:0,gateCandidates:0,brier:0,brierN:0,lowerMagnitudeCount:0,negativeMagnitudeCount:0,quantileCoverage:0,quantileN:0,negativeFalsePositive:0,negativeStressFalsePositive:0,negativeAmbiguous:0,negativeKnownLoss:0};
 let replay={trades:0,wins:0,netBps:0,stressBps:0,drawdownBps:0},last=-Infinity,peak=0;const selectedRows=[],foldReplay=[{trades:0,wins:0,stressBps:0},{trades:0,wins:0,stressBps:0}];
 for(const r of cal){const candidates=[];stats.oraclePositive+=Number(r.cube.some(c=>c&&c[0]>P.margin));stats.oracleStressPositive+=Number(r.cube.some(c=>c&&c[0]-P.stress>P.margin));
  for(let j=0;j<128;j++){if(!eligible(r,j))continue;const z=forward(x(r,j)),e=distribution(r,j,z),c=r.cube[j];if(!e){stats.insufficient++;continue;}stats.distributionCandidates++;stats.lowerMagnitudeCount+=Number(e.positiveMean!==null);stats.negativeMagnitudeCount+=Number(e.negativeMean!==null);if(c[0]-P.stress>P.margin||c[1]-P.stress<=P.margin){stats.brier+=(e.pLow-Number(c[0]-P.stress>P.margin))**2;stats.brierN++;}stats.quantileN++;stats.quantileCoverage+=Number(c[0]-P.stress>=e.q10&&c[1]<=e.q90);
   const positive=e.worst!==null&&e.worst>P.margin&&e.dayP>=P.minProbability&&e.pLow>=P.minProbability,negative=e.best!==null&&e.best< -P.margin;
   if(negative){stats.negativeFalsePositive+=Number(c[0]>P.margin);stats.negativeStressFalsePositive+=Number(c[0]-P.stress>P.margin);stats.negativeAmbiguous+=Number(c[0]<=P.margin&&c[1]>=-P.margin);stats.negativeKnownLoss+=Number(c[1]<-P.margin);}
   stats.positiveEvidence+=Number(positive);stats.negativeEvidence+=Number(negative);stats.uncertain+=Number(!positive&&!negative);stats.gateCandidates+=Number(positive);
   candidates.push({j,z,e,positive,negative});}
  if(!candidates.length)continue;stats.rankedOrigins++;const rank=candidates.slice().sort((a,b)=>b.z.score-a.z.score||a.j-b.j)[0];stats.topPositive+=Number(r.cube[rank.j][0]>P.margin);stats.topStressPositive+=Number(r.cube[rank.j][0]-P.stress>P.margin);
  const prior=candidates.slice().sort((a,b)=>b.e.lowerMean-a.e.lowerMean||a.j-b.j)[0];stats.baselineTopPositive+=Number(r.cube[prior.j][0]>P.margin);
  const best=candidates.filter(a=>a.positive&&!a.negative).sort((a,b)=>b.e.worst-a.e.worst||b.z.score-a.z.score||a.j-b.j)[0];if(!best||r.origin<=last)continue;const c=r.cube[best.j],win=Number(c[0]-P.stress>P.margin);replay.trades++;replay.wins+=win;replay.netBps+=c[0];replay.stressBps+=c[0]-P.stress;peak=Math.max(peak,replay.stressBps);replay.drawdownBps=Math.max(replay.drawdownBps,peak-replay.stressBps);last=r.settled;selectedRows.push({origin:r.origin,j:best.j,lo:c[0],hi:c[1]});const f=foldReplay[r.origin<B[Math.floor(B.length/2)].origin?0:1];f.trades++;f.wins+=win;f.stressBps+=c[0]-P.stress;
 }
 stats.brier=stats.brierN?stats.brier/stats.brierN:null;stats.quantileCoverage=stats.quantileN?stats.quantileCoverage/stats.quantileN:null;
 replay.accuracy=replay.trades?replay.wins/replay.trades:null;replay.coverage=replay.trades/B.length;replay.gate=replay.trades>=P.minTrades&&replay.accuracy>=P.minProbability&&replay.coverage>=P.minCoverage&&replay.stressBps>0;
 return {policy:P,origins:{train:A.length,calibration:B.length,highTrain:train.length,highCalibration:cal.length},pairwise:{groups:groups.length,pairs,hardPairs,history},stats,replay,foldReplay,selectedRows,weights:{w,v},testLoaded:false,qualified:false,nativeIntegration:false};
}
module.exports={run:economicResearch};
