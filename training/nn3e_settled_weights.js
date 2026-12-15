/* NN.3E shadow research weight updates: one virtual position per expert;
 conservative OHLC scenario outcome updates only at exit-bar close.
 No live authority, no real fill or actual profitability claim. */
function adaptive(rows,predictions,eta=.2){
 if(!rows.length||predictions.length<2||predictions.some(a=>a.length!==rows.length)||!Number.isFinite(eta)||eta<=0)throw Error("arguments");
 const N=predictions.length,score=Array(N).fill(0),pending=Array(N).fill(null),settled=Array(N).fill(0),choices=[],weightTrace=[];let next=0;
 function drain(now){
  for(let j=0;j<N;j++){const p=pending[j];if(p&&p.end<=now){score[j]=Math.max(-20,Math.min(20,.98*score[j]+eta*Math.max(-5,Math.min(5,p.gain/10))));settled[j]++;pending[j]=null}}
 }
 for(let i=0;i<rows.length;i++){
  const r=rows[i];if(i&&r.origin<=rows[i-1].origin)throw Error("chronology");drain(r.origin);
  const max=Math.max(...score),w=score.map(s=>Math.exp(s-max)),sum=w.reduce((a,b)=>a+b);for(let j=0;j<N;j++)w[j]/=sum;
  const action=[0,0,0],candidate=Array(129).fill(0);
  for(let j=0;j<N;j++){const k=predictions[j][i];if(!Number.isInteger(k)||k<0||k>128||!r.mask[k])throw Error("candidate");action[k===0?0:k<=64?1:2]+=w[j];candidate[k]+=w[j]}
  let a=0;for(let j=1;j<3;j++)if(action[j]>action[a])a=j;
  let k=0;if(a){let best=-1;for(let j=(a-1)*64+1;j<=a*64;j++)if(r.mask[j]&&candidate[j]>best){best=candidate[j];k=j}}
  if(r.origin<next)k=0;
  if(k){const c=r.cube[k-1];next=r.origin+(c[2]+1)*60000}
  choices.push(k);weightTrace.push(w);
  // Retain at most one shadow proposal per expert. Outcome only updates at exit bar close.
  for(let j=0;j<N;j++){const k=predictions[j][i];if(k&&!pending[j]){const c=r.cube[k-1];pending[j]={end:r.origin+(c[2]+1)*60000,gain:c[0]}}}
 }
 return {choices,settled,weights:weightTrace.at(-1),weightTrace};
}
function selftest(){
 const mask=[true,true,...Array(63).fill(false),true,...Array(63).fill(false)],cube=Array(128).fill(null);cube[0]=[10,10,2,"TIME"];cube[64]=[-10,-10,2,"TIME"];
 const rows=Array.from({length:5},(_,i)=>({origin:60000*(i+1),mask,cube})),p=[Array(5).fill(1),Array(5).fill(65)];
 const a=adaptive(rows,p);if(a.weightTrace[0][0]!==.5||a.weightTrace[2][0]!==.5||!(a.weightTrace[3][0]>.5))throw Error("settlement");
 const r=rows.map((r,i)=>i===4?{...r,cube:r.cube.map(c=>c?[c[0]+100,c[1]+100,c[2],c[3]]:c)}:r);
 const b=adaptive(r,p);if(JSON.stringify(a.weightTrace)!==JSON.stringify(b.weightTrace))throw Error("future");
 return {settlement_delay:true,future_invariance:true};
}
if(typeof module!=="undefined")module.exports={adaptive,selftest};
