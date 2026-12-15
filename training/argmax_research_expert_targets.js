/* Eight research-only OHLC expert targets. NOT frozen native target ABI.
   Input: closed candles and subsequent observed bars, no executable quote. */
function expertRows(raw,h4,featureRows){
 const M=60000,frames=[1,5,15,30,60,240],hs=[5,15,30,60],out=[];
 function need(ok,msg){if(!ok)throw Error(msg)}
 function agg(a,k){const v=[];for(let i=0;i+k<=a.length;i+=k){const p=a.slice(i,i+k);v.push([p[0][0],p[0][1],Math.max(...p.map(b=>b[2])),Math.min(...p.map(b=>b[3])),p.at(-1)[4],p.reduce((s,b)=>s+b[5],0)])}return v}
 const by=frames.map(k=>k===240?h4.concat(agg(raw,k)):agg(raw,k));
 const logret=(a,b)=>1e4*Math.log(a/b),sum=a=>a.reduce((s,x)=>s+x,0);
 const start=raw[0][0];
 for(const row of featureRows){
  const i=(row.origin_ms-start)/M;need(Number.isInteger(i)&&i>=61&&i+60<=raw.length,'label coverage');
  const past=raw.slice(i-61,i),future=raw.slice(i,i+60),p=past.at(-1)[4],ret=future.map(b=>logret(b[4],p)),inc=ret.map((x,j)=>x-(j?ret[j-1]:0)),prev=past.slice(1).map((b,j)=>logret(b[4],past[j][4]));
  const hourly=by[4].filter(b=>b[0]+60*M<=row.origin_ms).slice(-15);
  need(hourly.length===15,'H1 coverage');const last=hourly.at(-1),pivot=(last[2]+last[3]+last[4])/3,r1=2*pivot-last[3],s1=2*pivot-last[2];
  const atr=sum(hourly.slice(1).map((b,j)=>Math.max(b[2]-b[3],Math.abs(b[2]-hourly[j][4]),Math.abs(b[3]-hourly[j][4]))))/14;
  need(atr>0,'ATR');const y=Array.from({length:8},()=>[]),mask=Array.from({length:8},()=>[]);
  for(const h of hs){
   const b=future.slice(0,h),r=ret[h-1],hi=Math.max(...b.map(x=>x[2])),lo=Math.min(...b.map(x=>x[3])),op=b[0][1],cl=b.at(-1)[4],before=sum(prev.slice(-h).map(v=>v*v)),after=sum(inc.slice(0,h).map(v=>v*v));
   const one=(j,n)=>Array.from({length:n},(_,i)=>Number(i===j));
   const add=(e,v,m=[1,1,1,1])=>{y[e].push(...v);mask[e].push(...m)};
   add(0,[...one(r>1?0:r< -1?1:2,3),r]);
   const roc=k=>{const a=raw[i+h-1][4],old=raw[i+h-1-k][4];return logret(a,old)-logret(p,raw[i-1-k][4])};
   const mom=[roc(5),roc(15),roc(30)];add(1,[...mom,Number(mom[2]>0)]);
   add(2,[...one(after>before*1.25?0:after<before*.8?1:2,3),Math.sqrt(after)]);
   add(3,[...[pivot,r1,s1].map(q=>Number(b.some(z=>z[3]<=q&&q<=z[2]))),(cl-pivot)/atr]);
   add(4,hi>lo?[Math.max(cl-op,0)/(hi-lo),Math.max(op-cl,0)/(hi-lo),(hi-Math.max(op,cl))/(hi-lo),(Math.min(op,cl)-lo)/(hi-lo)]:[0,0,0,0],hi>lo?[1,1,1,1]:[0,0,0,0]);
   const sign=ret.slice(0,h).map(v=>v>1?1:v< -1?-1:0);let onset=-1;for(let j=2;j<h;j++)if(sign[j]&&sign[j]===sign[j-1]&&sign[j]===sign[j-2]){onset=j;break}
   add(5,[...one(onset<0?2:sign[onset]>0?0:1,3),onset<0?0:(onset+1)/h],[1,1,1,Number(onset>=0)]);
   const endpoint=row.origin_ms+h*M,dirs=by.map((a,f)=>{const end=a.filter(z=>z[0]+frames[f]*M<=endpoint).slice(-6);need(end.length===6,'confluence');return Math.sign(logret(end.at(-1)[4],end[0][4]))});
   const up=dirs.filter(x=>x===1).length,down=dirs.filter(x=>x===-1).length;add(6,[...one(up===6?0:down===6?1:2,3),Math.max(up,down)/6]);
   add(7,[Math.max(0,logret(hi,p)),Math.max(0,logret(p,lo)),r,Number(r>0)]);
  }
  need(y.flat().every(Number.isFinite)&&y.every(v=>v.length===16),'finite targets');
  out.push({origin_ms:row.origin_ms,x:row.x,feature_start_ms:row.feature_start_ms,label_end_ms:row.origin_ms+60*M-1,atr_bps:1e4*atr/p,y,mask});
 }
 return out;
}
if(typeof module!=='undefined')module.exports={expertRows};
