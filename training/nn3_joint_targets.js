/* NN.3B: joint supervision, research only. Never feed targets/masks into features.
 Mask is teacher-side for research loss; live feasibility must be causal and separately certified.
 No executable bank admission or model fitting. */
function targets(row, packed) {
 const require=(ok,msg)=>{if(!ok)throw Error(msg+" @ "+row.origin_ms)};
 require(Number.isSafeInteger(row.origin_ms)&&row.feature_start_ms<row.origin_ms&&row.label_end_ms===row.origin_ms+3599999,"dependency");
 require(Array.isArray(packed)&&packed.length===3&&packed[0]===row.origin_ms,"tensor identity");
 const [,dict,indices]=packed;
 require(Array.isArray(dict)&&dict[0]===null&&Array.isArray(indices)&&indices.length===128,"tensor shape");
 const mask=[],lower=[],upper=[];let best=0,winner=-1,maxAmb=-Infinity,eligible=0,ambiguous=0;
 const reasons=["TIME","STOP_OPEN","TARGET_OPEN","STOP_TOUCH","TARGET_TOUCH","AMBIGUOUS"];
 for(let i=0;i<128;i++){
  const k=indices[i];require(Number.isInteger(k)&&k>=0&&k<dict.length,"dictionary index");
  const v=dict[k];mask.push(k!==0);lower.push(k===0?null:v?.[0]);upper.push(k===0?null:v?.[1]);
  if(k===0)continue;
  require(Array.isArray(v)&&v.length===4&&Number.isFinite(v[0])&&Number.isFinite(v[1])&&v[0]<=v[1]&&Number.isInteger(v[2])&&v[2]>=0&&v[2]<[5,15,30,60][Math.floor(i/16)%4]&&reasons.includes(v[3]),"cell");
  eligible++;
  if(v[3]==="AMBIGUOUS"){ambiguous++;maxAmb=Math.max(maxAmb,v[1]);require(v[0]<v[1],"ambiguous interval")}
  else {require(v[0]===v[1],"nonambiguous interval");if(v[0]>best){best=v[0];winner=i}}
 }
 require(row.eligible===eligible&&row.ambiguous===ambiguous&&row.best_ambiguous_upper_bps===(Number.isFinite(maxAmb)?maxAmb:null),"summary conservation");
 let status,action=null,label=null,joint=null;
 if(!eligible){status="STRUCTURAL_HOLD";action=0}
 else if(winner<0&&maxAmb<=0){status="LEARN_HOLD";action=0;joint=0}
 else if(winner>=0&&best>maxAmb){status="LEARN_TRADE";action=1+Math.floor(winner/64);label=[Math.floor(winner/16)%4,Math.floor(winner/4)%4,winner%4,best];joint=winner+1}
 else status="UNRESOLVED";
 require(row.action===action&&JSON.stringify(row.label)===JSON.stringify(label),"teacher mismatch");
 return {origin_ms:row.origin_ms,status,action,joint,mask:[true,...mask],lower,upper};
}
function loss(pred,t){
 if(pred.logits.length!==129||pred.gains.length!==128||![...pred.logits,...pred.gains].every(Number.isFinite))throw Error("nonfinite or invalid predictions");
 let joint=null,interval=null,count=0;
 if(t.joint!==null){const active=pred.logits.filter((_,i)=>t.mask[i]);const max=Math.max(...active);joint=max-pred.logits[t.joint]+Math.log(active.reduce((s,v)=>s+Math.exp(v-max),0))}
 let sum=0;
 for(let i=0;i<128;i++)if(t.mask[i+1]){const d=Math.max(t.lower[i]-pred.gains[i],0,pred.gains[i]-t.upper[i]);sum+=d<=1?.5*d*d:d-.5;count++}
 if(count)interval=sum/count;
 return {joint,interval,eligible:count};
}
function selftest(){
 const a=Array(128).fill(0),d=[null,[2,2,0,"TIME"],[-2,5,0,"AMBIGUOUS"],[-3,-3,0,"STOP_TOUCH"]];
 const row={origin_ms:9000000,feature_start_ms:1,label_end_ms:12599999,eligible:0,ambiguous:0,best_ambiguous_upper_bps:null,action:0,label:null};
 const check=(b)=>{if(!b)throw Error("selftest")};
 let t=targets(row,[row.origin_ms,d,a]);check(t.status==="STRUCTURAL_HOLD"&&t.joint===null);check(loss({logits:Array(129).fill(0),gains:Array(128).fill(0)},t).interval===null);
 a[0]=1;let r={...row,eligible:1,action:1,label:[0,0,0,2]};t=targets(r,[row.origin_ms,d,a]);check(t.joint===1);
 const p={logits:Array(129).fill(0),gains:Array(128).fill(2)};check(Math.abs(loss(p,t).joint-Math.log(2))<1e-12&&loss(p,t).interval===0);p.logits[128]=10000;check(Math.abs(loss(p,t).joint-Math.log(2))<1e-12);
 a[1]=2;t=targets({...row,eligible:2,ambiguous:1,best_ambiguous_upper_bps:5,action:null},[row.origin_ms,d,a]);check(t.status==="UNRESOLVED"&&loss(p,t).joint===null);
 a[0]=3;a[1]=0;t=targets({...row,eligible:1},[row.origin_ms,d,a]);check(t.status==="LEARN_HOLD"&&t.joint===0);
 let fail=false;try{targets({...row,eligible:2},[row.origin_ms,d,a])}catch(e){fail=true}check(fail);
 return 7;
}
if(typeof module!=="undefined"){
 module.exports={targets,loss,selftest};
 if(require.main===module){
 const fs=require("node:fs"),path=require("node:path"),crypto=require("node:crypto");
 const rootDir=process.argv[2];if(!rootDir)throw Error("usage: node training/nn3_joint_targets.js corpus-root");
 function read(p,pin){const b=fs.readFileSync(p);const sha=crypto.createHash("sha1").update("blob "+b.length+"\0").update(b).digest("hex");if(pin&&sha!==pin)throw Error("blob mismatch "+p);return JSON.parse(b)}
 const root=read(path.join(rootDir,"manifest.json"));let last=-Infinity;const reports=[];
 for(const f of root.folds){
 if(f.feature_start_min<=last)throw Error("fold overlap");last=f.end_ms;
 const dir=path.join(rootDir,f.fold),m=read(path.join(dir,"manifest.json"),f.manifest_git_blob);
 const rows=read(path.join(dir,m.labels_file),m.labels_git_blob),packed=m.tensor_files.flatMap(x=>{const p=read(path.join(dir,x.file),x.git_blob);if(p.length!==x.rows)throw Error("part count");return p});
 if(rows.length!==f.rows||packed.length!==rows.length)throw Error("row count");
 const statuses={};let eligible=0,prev=0;
 for(let i=0;i<rows.length;i++){const r=rows[i];if(r.origin_ms<=prev||r.feature_start_ms<f.feature_start_min||r.label_end_ms>=f.end_ms)throw Error("chronology");prev=r.origin_ms;const t=targets(r,packed[i]);statuses[t.status]=(statuses[t.status]||0)+1;eligible+=t.mask.filter(Boolean).length-1;loss({logits:Array(129).fill(0),gains:Array(128).fill(0)},t)}
 if(eligible!==f.eligible)throw Error("eligible total");reports.push({fold:f.fold,rows:rows.length,eligible,statuses});
 }
 console.log(JSON.stringify({selftest:selftest(),folds:reports},null,2));
 }
}
