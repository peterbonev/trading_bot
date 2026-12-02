/** Offline comparison on frozen synthetic candidates. Does not qualify real model or trading. */
import {createHash} from 'node:crypto';
import {SYMBOLS} from '../r178_fxcm/core.mjs';
import {quote,H,paths,portfolio} from './replay.mjs';
const check=(x,m)=>{if(!x)throw Error(m);};
const hash=x=>createHash('sha256').update(JSON.stringify(x)).digest('hex');
export function wilson(k,n){if(n===0)return 0;const z=1.959963984540054,p=k/n;return Math.max(0,(p+z*z/(2*n)-z*Math.sqrt(p*(1-p)/n+z*z/(4*n*n)))/(1+z*z/n));}
export function pairedMetrics(manifest,outcomes,base,gated){
 check(outcomes.manifestId===manifest.id&&base.manifestId===manifest.id&&gated.manifestId===manifest.id,'BINDING');
 const map=new Map(outcomes.rows.map(r=>[r.id,r.quotes]));check(map.size===manifest.candidates.length&&outcomes.rows.length===map.size,'OUTCOME_COVERAGE');
 const ids=new Set(manifest.candidates.map(c=>c.id)),entered=new Set(gated.logs.filter(x=>x.type==='ENTRY').map(x=>x.id));for(const id of entered)check(ids.has(id),'ENTRY_BINDING');
 const rows=manifest.candidates.map(c=>{const qs=map.get(c.id);check(qs?.length&&qs[0].seq===c.seq&&qs[0].at===c.at&&qs.at(-1).at===c.at+H,'HORIZON_BINDING');const q=quote(c.symbol,qs.at(-1)),p=c.plan,unitNet=p.direction*((p.direction===1?q.bid:q.ask)-p.entry)*p.usdPerPriceUnit-p.feeUsd/p.qty;return {id:c.id,symbol:c.symbol,correct:unitNet>0,entered:entered.has(c.id)};});
 const summarize=rs=>{const n=rs.length,entered=rs.filter(r=>r.entered),k=entered.filter(r=>r.correct).length;return {candidates:n,baselineDirectionalAccuracy:n?rs.filter(r=>r.correct).length/n:0,entered:entered.length,entryCoverage:n?entered.length/n:0,enteredDirectionalAccuracy:entered.length?k/entered.length:0,wilsonLower95:wilson(k,entered.length)};};
 const total=summarize(rows),bySymbol=Object.fromEntries(SYMBOLS.map(s=>[s,summarize(rows.filter(r=>r.symbol===s))]));
 const baseNet=base.realizedNetAfterReservedInference,gatedNet=gated.realizedNetAfterReservedInference;const blockers=['SYNTHETIC_ONLY','UNQUALIFIED_MODEL_AND_EXECUTION'];
 if(total.wilsonLower95<.85)blockers.push('WILSON');if(gatedNet<=0)blockers.push('NET');if(gatedNet<=baseNet)blockers.push('INCREMENTAL_NET');
 for(const s of SYMBOLS){const x=bySymbol[s];if(x.entered<30)blockers.push(s+':SAMPLE');if(x.entryCoverage<.5)blockers.push(s+':COVERAGE');if(x.enteredDirectionalAccuracy<.85)blockers.push(s+':ACCURACY');}
 if(base.openPositions.length||gated.openPositions.length)blockers.push('UNRESOLVED_POSITIONS');
 return {manifestId:manifest.id,decisionSha256:gated.decisionSha256,status:'HOLD',total,bySymbol,baselineRealizedNet:baseNet,gatedRealizedNet:gatedNet,incrementalRealizedNet:gatedNet-baseNet,blockers,qualified:false,ordersAuthorized:false};
}
// Caller supplies a factory returning fresh streams for every pass. Freeze the
// decision bytes before revealing the outcome or any execution result.
export function compare(manifest,streamFactory,decisionBundle,options={}){
 const decisions=structuredClone(decisionBundle),decisionSha256=hash(decisions);
 const gated=portfolio(manifest,streamFactory(),decisions,options),base=portfolio(manifest,streamFactory(),null,{...options,baseline:true}),outcomes=paths(manifest,streamFactory());
 check(gated.decisionSha256===decisionSha256&&gated.arm==='MOCK_GATED','DECISION_SEAL');
 return {decisionSha256,metrics:pairedMetrics(manifest,outcomes,base,gated),base,gated};
}
