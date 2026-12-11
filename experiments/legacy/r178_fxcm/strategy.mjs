/** Pure strategy admission. Sol never generates quantity, stops or orders. No live API call in this module. */
import {riskPlan} from './core.mjs';
export const MODEL='gpt-6-sol';
export function candidate(evidence){
 const h4=evidence?.H4,h1=evidence?.H1,m15=evidence?.M15;
 if(![h4,h1,m15].every(x=>x&&x.complete===true&&Number.isFinite(x.at)&&x.at<=evidence.at))return null;
 const direction=h4.regime;
 if(![1,-1].includes(direction)||h1.regime!==direction||m15.regime!==direction)return null;
 if(![h1,m15].every(x=>Number.isFinite(x.macd)&&x.macd*direction>0&&Number.isFinite(x.roc)&&x.roc*direction>0&&Number.isFinite(x.rsi)&&x.rsi>=0&&x.rsi<=100))return null;
 if(!Number.isFinite(h1.bbLower)||!Number.isFinite(h1.bbUpper)||!Number.isFinite(evidence.price)||h1.bbLower>=evidence.price||h1.bbUpper<=evidence.price)return null;
 const tier=direction===1?m15.R_stage:m15.S_stage;
 if(!Number.isInteger(tier)||tier<2||tier>3)return null;
 return {direction,asOf:evidence.at};
}
export function admitSol({candidate:proposed,model,decision,planInput,decisionAt,now,qualified=false}){
 if(!qualified)return {admitted:false,reason:'MODEL_NOT_QUALIFIED'};
 if(!proposed||model!==MODEL||!['APPROVE','REDUCE','REJECT'].includes(decision)||!Number.isFinite(decisionAt)||decisionAt<proposed.asOf||decisionAt>now||now-decisionAt>15000)return {admitted:false,reason:'SOL_DECISION_INVALID'};
 if(decision==='REJECT')return {admitted:false,reason:'SOL_REJECT'};
 return riskPlan({...planInput,direction:proposed.direction,now,riskFraction:decision==='REDUCE'?.00125:.0025});
}
