/* Offline OHLC research feature compiler, NOT native ratio ABI.
   Uses only completed candles before each decision. No entry open, target,
   future price, timestamp, instrument id or market identity as NN features. */
const frames=[1,5,15,30,60,240], M=60000;
const names=['logret1','logret3','logret5','logret10','logret20','logret49','body','upper_wick','lower_wick','range','volatility14','mean_range14','close_vs_ma10','close_vs_ma25','close_vs_ma50','relative_volume14'];
function need(ok,msg){if(!ok)throw Error(msg)}
function aggregate(a,k){
 const out=[];for(let i=0;i+k<=a.length;i+=k){const q=a.slice(i,i+k);out.push([q[0][0],q[0][1],Math.max(...q.map(r=>r[2])),Math.min(...q.map(r=>r[3])),q.at(-1)[4],q.reduce((s,r)=>s+r[5],0)])}return out
}
function validate(a,k){need(a.length>0&&a[0][0]%(k*M)===0,'bar alignment');for(let i=0;i<a.length;i++){const b=a[i];need(b.length===6&&b.every(Number.isFinite)&&b[0]===a[0][0]+i*k*M&&b.slice(1,5).every(x=>x>0)&&b[5]>=0&&b[3]<=Math.min(b[1],b[4])&&b[2]>=Math.max(b[1],b[4]),'bar geometry/continuity')}}
function mean(a){return a.reduce((s,x)=>s+x,0)/a.length}
function features(raw,h4,origins){
 validate(raw,1);validate(h4,240);need(h4.length===50&&h4[0][0]+50*240*M===raw[0][0],'H4 warmup');
 const by=frames.map(k=>k===240?h4.concat(aggregate(raw,k)):aggregate(raw,k));
 return origins.map(origin=>{
  const x=[],starts=[];
  for(let f=0;f<6;f++){
   const h=by[f].filter(b=>b[0]+frames[f]*M<=origin).slice(-50);need(h.length===50,'closed bar coverage');starts.push(h[0][0]);
   const b=h.at(-1), c=b[4],cl=h.map(z=>z[4]), logret=k=>10000*Math.log(c/cl[49-k]);
   const ret=cl.slice(-15).slice(1).map((v,i)=>10000*Math.log(v/cl[35+i]));
   const avg=mean(ret),vol=Math.sqrt(mean(ret.map(v=>(v-avg)**2)));
   const priorVol=mean(h.slice(-15,-1).map(z=>z[5]));
   x.push(...[1,3,5,10,20,49].map(logret),10000*(b[4]-b[1])/c,10000*(b[2]-Math.max(b[1],b[4]))/c,10000*(Math.min(b[1],b[4])-b[3])/c,10000*(b[2]-b[3])/c,vol,mean(h.slice(-14).map(z=>10000*(z[2]-z[3])/z[4])),...[10,25,50].map(k=>10000*Math.log(c/mean(cl.slice(-k)))),Math.log1p(priorVol>0?b[5]/priorVol:0));
  }
  need(x.length===96&&x.every(Number.isFinite),'features finite');
  return {origin_ms:origin,feature_start_ms:Math.min(...starts),feature_window_starts:starts,x};
 });
}
function assemble(raw,h4,labels,tensors){
 const f=features(raw,h4,labels.map(r=>r.origin_ms));need(f.length===tensors.length,'tensor rows');
 return f.map((r,i)=>{
  const l=labels[i], [origin,dict,idx]=tensors[i];need(origin===r.origin_ms&&l.feature_start_ms===r.feature_start_ms&&JSON.stringify(l.feature_window_starts)===JSON.stringify(r.feature_window_starts)&&dict[0]===null&&idx.length===128,'exact origin/dependency');
  const cells=idx.map(j=>{need(Number.isInteger(j)&&j>=0&&j<dict.length,'index');return dict[j]});
  need(cells.filter(c=>c!==null).length===l.eligible&&cells.filter(c=>c?.[3]==='AMBIGUOUS').length===l.ambiguous,'counts');
  return {...r,label_end_ms:l.label_end_ms,action:l.action,eligible:cells.map(c=>c===null?0:1),lower:cells.map(c=>c===null?0:c[0]),upper:cells.map(c=>c===null?0:c[1])};
 });
}
if(typeof module!=='undefined')module.exports={frames,names,features,assemble};
