/* Frozen expert -> common candidate-return heads -> regime-specific convex gate.
   OHLC research only. No live execution, native weights or bid/ask inference. */
const K=128,D=96,H=12,O=16,E=8,STOPS=[.25,.5,.75,1],TARGETS=[.5,1,1.5,2];
const SCOPE='binance_usdm:XAUUSDT:ohlc_research';
function need(ok,msg){if(!ok)throw Error(msg)}
function mean(a){return a.reduce((s,v)=>s+v,0)/a.length}
function standard(x,n){return x.map((v,j)=>Math.max(-8,Math.min(8,(v-n.mean[j])/n.scale[j])))}
function predictions(bank,x){need(bank.scope===SCOPE&&bank.experts.length===E&&x.length===D&&x.every(Number.isFinite),'bank/input');const xx=standard(x,bank.normalizer);
 return bank.experts.map(e=>{const w=e.weights,h=Array(H),z=Array(O),off=H*(D+1);need(w.length===1372,'weight layout');
 for(let j=0;j<H;j++){const p=j*(D+1);let a=w[p+D];for(let i=0;i<D;i++)a+=w[p+i]*xx[i];h[j]=Math.tanh(a)}
 for(let j=0;j<O;j++){const p=off+j*(H+1);let a=w[p+H];for(let i=0;i<H;i++)a+=w[p+i]*h[i];z[j]=Math.max(-8,Math.min(8,a))}
 need(z.every(Number.isFinite),'expert output');return z;})
}
function eligible(entry,atr){need(entry>0&&atr>0&&Number.isFinite(entry)&&Number.isFinite(atr),'geometry');const a=[],cost=entry*.001;
 for(let d=0;d<2;d++)for(let h=0;h<4;h++)for(const s of STOPS)for(const t of TARGETS)a.push((t*atr-cost)/(s*atr+cost)>=1.1);return a;
}
function assemble(bank,expert,teacher){
 need(expert.length===teacher.length&&expert.length>0,'rows');
 return expert.map((r,i)=>{const t=teacher[i];need(r.origin_ms===t.origin_ms&&r.feature_start_ms===t.feature_start_ms&&r.feature_start_ms>bank.fit_end_ms&&r.label_end_ms===t.label_end_ms&&t.cube.length===K,'causal dependency');
 const mask=eligible(t.entry_trade_open,t.atr_h1_sma14);need(mask.every((v,j)=>v===Boolean(t.cube[j])),'eligibility parity');
 const thresholds=bank.volatility_thresholds_h1_atr_bps,regime=r.atr_bps<thresholds[0]?0:r.atr_bps<thresholds[1]?1:2;
 return {origin_ms:r.origin_ms,feature_start_ms:r.feature_start_ms,label_end_ms:r.label_end_ms,regime,atr_bps:r.atr_bps,expert_z:predictions(bank,r.x),entry_trade_open:t.entry_trade_open,atr_h1_sma14:t.atr_h1_sma14,action:t.action,cube:t.cube};
 });
}
function ordered(a,b){need(a.length>0&&b.length>0&&Math.max(...a.map(r=>r.label_end_ms))<Math.min(...b.map(r=>r.feature_start_ms)),'cross fold dependency')}
function softmax(a){const m=Math.max(...a),p=a.map(v=>Math.exp(v-m)),s=p.reduce((a,b)=>a+b,0);return p.map(v=>v/s)}
// Fit each expert to identical interval-return targets; zero/constant heads
// are included in evaluation. Gates operate only on comparable bps scores.
function fitHeads(rows,epochs=24){
 const gains=rows.flatMap(r=>r.cube.filter(Boolean).map(c=>(c[0]+c[1])/2)),scale=Math.max(1,Math.sqrt(mean(gains.map(v=>v*v))));
 const count=Array(K).fill(0),sum=Array(K).fill(0);
 for(const r of rows)for(let k=0;k<K;k++)if(r.cube[k]){count[k]++;sum[k]+=(r.cube[k][0]+r.cube[k][1])/2}
 const base=sum.map((s,k)=>count[k]?s/count[k]/scale:0);
 const heads=[];
 for(let e=0;e<E;e++){
  const w=new Float64Array(K*17);for(let k=0;k<K;k++)w[k*17+16]=base[k];
  const n=Array(K).fill(0);
  for(let ep=0;ep<epochs;ep++){
   const grad=new Float64Array(w.length);n.fill(0);
   for(const r of rows){const x=r.expert_z[e];for(let k=0;k<K;k++){const c=r.cube[k];if(!c)continue;const off=k*17;let p=w[off+16];for(let j=0;j<16;j++)p+=w[off+j]*x[j];const lo=c[0]/scale,hi=c[1]/scale,err=p<lo?p-lo:p>hi?p-hi:0;n[k]++;for(let j=0;j<16;j++)grad[off+j]+=err*x[j];grad[off+16]+=err}}
   for(let k=0;k<K;k++)if(n[k])for(let j=0;j<17;j++){const p=k*17+j;w[p]-=.035*(grad[p]/n[k]+(j<16?.1*w[p]:0))}
  }
  need(Array.from(w).every(Number.isFinite),'head overflow');heads.push(Array.from(w));
 }
 return {scale,base,counts:count,heads,head_epochs:epochs}
}
function headPredict(model,row){return model.heads.map((w,e)=>Array.from({length:K},(_,k)=>{let p=w[k*17+16];for(let j=0;j<16;j++)p+=w[k*17+j]*row.expert_z[e][j];return p}))}
function fitGate(model,rows){
 const logits=Array.from({length:3},()=>Array(E).fill(0)),pred=rows.map(r=>headPredict(model,r));
 // Positive weights sum to one. Regularize toward equal weights.
 for(let ep=0;ep<80;ep++){
  const grad=Array.from({length:3},()=>Array(E).fill(0)),n=[0,0,0];
  for(let i=0;i<rows.length;i++){const r=rows[i],g=r.regime,w=softmax(logits[g]),p=pred[i];
   for(let k=0;k<K;k++){const c=r.cube[k];if(!c||!model.counts[k])continue;let y=0;for(let e=0;e<E;e++)y+=w[e]*p[e][k];const lo=c[0]/model.scale,hi=c[1]/model.scale,err=y<lo?y-lo:y>hi?y-hi:0;n[g]++;for(let e=0;e<E;e++)grad[g][e]+=err*w[e]*(p[e][k]-y)}
  }
  for(let g=0;g<3;g++)if(n[g])for(let e=0;e<E;e++)logits[g][e]-=.25*(grad[g][e]/n[g]+.01*logits[g][e]);
 }
 return logits.map(softmax);
}
function evaluate(model,rows,mode,threshold=0){
 let eligibleCount=0,accepted=0,invalid=0,positive=0,total=0,err=0,n=0,match=0,labeled=0,correct=0,unsupported=0;
 const strata=[0,1,2].map(()=>({rows:0,accepted:0,positive:0,total_bps:0,eligible_cells:0,abs_interval_error:0}));
 for(const r of rows){const p=headPredict(model,r),w=mode==='equal'?Array(E).fill(1/E):model.gate[r.regime],g=strata[r.regime];g.rows++;
  const mask=eligible(r.entry_trade_open,r.atr_h1_sma14);let win=-1,best=threshold;
  for(let k=0;k<K;k++){need(mask[k]===Boolean(r.cube[k]),'guard audit');if(!mask[k])continue;eligibleCount++;
   if(!model.counts[k]){unsupported++;continue}
   const value=model.scale*(mode==='constant'?model.base[k]:mode.startsWith('expert:')?p[Number(mode.split(':')[1])][k]:w.reduce((s,a,e)=>s+a*p[e][k],0));const c=r.cube[k],distance=Math.max(c[0]-value,value-c[1],0);
   err+=distance;n++;g.eligible_cells++;g.abs_interval_error+=distance;
   if(value>best){best=value;win=k}
  }
  const action=win<0?0:win<64?1:2;
  if(r.action!==null){labeled++;correct+=Number(action===r.action)}
  if(win>=0){accepted++;g.accepted++;match+=Number(action===r.action);const c=r.cube[win];if(!c){invalid++;continue}positive+=Number(c[0]>0);g.positive+=Number(c[0]>0);total+=c[0];g.total_bps+=c[0]}
 }
 return {mode,threshold,rows:rows.length,accepted,coverage:accepted/rows.length,invalid,positive,positive_rate:accepted?positive/accepted:null,mean_scenario_bps:accepted?total/accepted:null,total_scenario_bps:total,action_accuracy:labeled?correct/labeled:null,accepted_action_match:accepted?match/accepted:null,interval_mae_bps:n?err/n:null,eligible_cells:eligibleCount,unsupported_cells:unsupported,by_regime:strata.map(g=>({...g,mean_scenario_bps:g.accepted?g.total_bps/g.accepted:null,interval_mae_bps:g.eligible_cells?g.abs_interval_error/g.eligible_cells:null}))};
}
function campaign(train,cal){
 ordered(train,cal);
 // Split July origins into heads and gate fitting only when their complete
 // 50-H4 dependencies can be disjoint; this sample is too short, so fit
 // both jointly in the training block and reserve September for selection.
 const m=fitHeads(train);m.gate=fitGate(m,train);
 const modes=['constant','equal','adaptive',...Array.from({length:E},(_,i)=>'expert:'+i)];
 const comparisons=modes.map(mode=>evaluate(m,cal,mode));
 const options=[0,2,5,10,15,20,30].map(t=>evaluate(m,cal,'adaptive',t));
 const passed=options.filter(a=>a.accepted>=20&&a.invalid===0&&a.mean_scenario_bps>0&&a.accepted_action_match>=.85).sort((a,b)=>b.total_scenario_bps-a.total_scenario_bps);
 return {schema:'TBRESEARCH_ARGMAX_STACK01',scope:SCOPE,model:m,training_rows:train.length,calibration_rows:cal.length,fit_end_ms:Math.max(...cal.map(r=>r.label_end_ms)),train_metrics:evaluate(m,train,'adaptive'),comparisons,threshold_options:options,admitted:passed.length>0,selected_threshold:passed[0]?.threshold??null,test_evaluated:false,production_qualified:false,native_parity:false};
}
if(typeof module!=='undefined')module.exports={predictions,eligible,assemble,ordered,fitHeads,fitGate,evaluate,campaign};
