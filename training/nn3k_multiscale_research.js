/* NN.3K research-only proximity ablation. Fixed ex-ante engineering variants; not calibrated or approved. Uses OHLC eligibility mask only. */
function study(train,cal,threshold){
 const configs=[{name:"fixed",radius:.35,axis:1,kind:0},{name:"weighted",radius:.65,axis:2,kind:1},{name:"structural",radius:1,axis:3,kind:2}];
 const signs=(v)=>v>.05?1:v<-.05?-1:0;
 function close(a,b,p){
  let s=0,w=0,max=0,agree=0;
  for(let f=0;f<6;f++){let sum=0;for(let k=0;k<5;k++){const i=f*5+k,d=Math.abs(a[i]-b[i]);sum+=d*d;max=Math.max(max,d)}const weight=p.kind?[1,1,2,2,4,4][f]:1;s+=weight*sum;w+=5*weight;
   if(signs(a[f*5+1])===signs(b[f*5+1])&&signs(a[f*5+4])===signs(b[f*5+4]))agree++;
  }
  const dv=Math.abs(a[30]-b[30]);s+=dv*dv;w++;max=Math.max(max,dv);
  return Math.sqrt(s/w)<=p.radius&&max<=p.axis&&(p.kind!==2||agree>=4);
 }
 function evidence(near,j,blockMs=86400000){
  const blocks=new Map();let last=-1;
  for(const a of near){const c=a.cube[j],key=Math.floor(a.origin/blockMs);if(!c||a.origin<=last||Math.floor(a.settled/blockMs)!==key)continue;
   const b=blocks.get(key)||[0,0,0,0];b[0]++;b[1]+=c[0];b[2]+=c[1];b[3]+=Number(c[0]>0);blocks.set(key,b);last=a.settled}
  const good=[...blocks.values()].filter(b=>b[0]>=2);if(good.length<3)return {state:1,blocks:good.length};
  const lower=Math.min(...good.map(b=>b[1]/b[0])),upper=Math.max(...good.map(b=>b[2]/b[0])),win=Math.min(...good.map(b=>b[3]/b[0]));
  return {state:upper< -1?2:lower>1&&win>=.85?3:1,blocks:good.length,lower,upper,win};
 }
 function run(rows,bank,p,online){
  let a={high:0,eligible:0,unresolved:0,negative:0,positive:0,withSupport:0,maxBlocks:0,nnOrigins:0,avoidedOrigins:0,selected:0,trades:0,wins:0,netBps:0,upperBps:0,negativeCorrect:0,positiveCorrect:0,overlapBlocked:0};let last=-1;
  for(const r of rows){if(r.vol<threshold){if(online)bank.push(r);continue}a.high++;
   const near=bank.filter(x=>x.vol>=threshold&&x.settled<r.origin&&close(x.x,r.x,p));let jbest=-1,best=0,unknown=0,eligible=0;
   for(let j=0;j<128;j++){const c=r.cube[j];if(!c)continue;eligible++;a.eligible++;const e=evidence(near,j);a.maxBlocks=Math.max(a.maxBlocks,e.blocks);a.withSupport+=Number(e.blocks>=3);if(e.state===1){a.unresolved++;unknown++}else if(e.state===2){a.negative++;a.negativeCorrect+=Number(c[1]<=0)}else{a.positive++;a.positiveCorrect+=Number(c[0]>0);if(e.lower>best){best=e.lower;jbest=j}}}
   if(jbest>=0){a.selected++;if(r.origin>last){const c=r.cube[jbest];a.trades++;a.wins+=Number(c[0]>0);a.netBps+=c[0];a.upperBps+=c[1];last=r.settled}else a.overlapBlocked++}
   if(jbest<0&&unknown)a.nnOrigins++;else if(eligible)a.avoidedOrigins++;
   if(online)bank.push(r);
  }return a;
 }
 return configs.map(p=>({p,train:run(train,[],p,true),calibration:run(cal,train.slice(),p,false)}))
}
if(typeof module!=='undefined')module.exports={study};
