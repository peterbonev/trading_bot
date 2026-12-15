/* Research-only deterministic eligibility at first observed trade.
   This must not be treated as an executable broker quote. Never use future
   outcome cells to select eligible candidates; compare them only for audit. */
const STOPS=[.25,.5,.75,1],TARGETS=[.5,1,1.5,2],COST=10,MIN_RR=1.1,K=128;
function need(ok,msg){if(!ok)throw Error(msg)}
function mask(entry,atr){
 need(Number.isFinite(entry)&&entry>0&&Number.isFinite(atr)&&atr>0,'geometry');
 const cost=entry*COST/10000,a=[];
 for(let d=0;d<2;d++)for(let h=0;h<4;h++)for(let s of STOPS)for(let t of TARGETS)a.push((t*atr-cost)/(s*atr+cost)>=MIN_RR);
 return a;
}
function evaluateGuarded(rows,labels,predictions,threshold){
 need(rows.length===labels.length&&rows.length===predictions.length,'row count');
 let match=0,accepted=0,eligible=0,invalid=0,positive=0,total=0,totalUpper=0,correct=0,labeled=0,checked=0;
 for(let i=0;i<rows.length;i++){
  const r=rows[i],l=labels[i],p=predictions[i];
  need(r.origin_ms===l.origin_ms&&p.g.length===K&&p.g.every(Number.isFinite),'origin/scores');
  const a=mask(l.entry_trade_open,l.atr_h1_sma14);
  let best=threshold,win=-1;
  for(let j=0;j<K;j++){need(a[j]===Boolean(r.cells[j]),'geometry parity');checked++;if(a[j]&&p.g[j]>best){best=p.g[j];win=j}}
  const action=win<0?0:win<64?1:2;
  if(r.action!==null){labeled++;correct+=Number(action===r.action)}
  if(win>=0){accepted++;match+=Number(action===r.action);const c=r.cells[win];if(!c){invalid++;continue}eligible++;positive+=Number(c[0]>0);total+=c[0];totalUpper+=c[1]}
 }
 return {rows:rows.length,threshold,action_accuracy:correct/labeled,accepted,coverage:accepted/rows.length,accepted_direction_match:accepted?match/accepted:null,eligible,invalid,positive,positive_rate:eligible?positive/eligible:null,mean_lower_bps:eligible?total/eligible:null,mean_upper_bps:eligible?totalUpper/eligible:null,total_candidate_lower_bps:total,geometry_cells_checked:checked};
}
if(typeof module!=='undefined')module.exports={mask,evaluateGuarded};
