/** R180 experimental confluence policy, not the complete historical swing strategy. */
import {candidate} from '../r178_fxcm/strategy.mjs';
import {M,FRAMES} from './indicators.mjs';
const finite=x=>typeof x==='number'&&Number.isFinite(x);
const positive=x=>finite(x)&&x>0;
const fail=reason=>({admitted:false,reason});
export function technicalCandidate(e){
 if(!e||!Number.isSafeInteger(e.at)||e.at%(15*M)!==0)return fail('M15_CLOSE_REQUIRED');
 for(const [f,n] of Object.entries(FRAMES)){
  const x=e[f];
  if(!x||!x.complete||x.at!==Math.floor(e.at/(n*M))*n*M||x.count<50||!x.pivot)return fail('WARMUP_OR_GAP_'+f);
 }
 const p=candidate(e);if(!p)return fail('BASE_CONFLUENCE');
 const d=p.direction,tier=d===1?'R_stage':'S_stage';
 // R1 early evidence on H4/H1; M15 R2 confirmation; R3 is not a reversal proof.
 if(e.H4[tier]<1||e.H1[tier]<1||e.M15[tier]<2)return fail('FIBONACCI_CONFLUENCE');
 for(const f of ['H1','M15','M5']){
  const x=e[f];if(![x.macd,x.roc,x.rsi,x.adx].every(finite)||x.macd*d<=0||x.roc*d<=0||x.di!==d||x.adx<20||!x.momentum||x.momentum[0]*d<=0)return fail('MOMENTUM_'+f);
 }
 const m=e.M1;
 if(![m.bbLower,m.bbUpper].every(finite)||m.close<=m.bbLower||m.close>=m.bbUpper)return fail('M1_BAND_PROTECTION');
 return {admitted:true,direction:d,asOf:e.at,tiers:[e.H4[tier],e.H1[tier],e.M15[tier]]};
}
export function geometry(e,proposed,quote){
 if(!proposed?.admitted||!e||proposed.asOf!==e.at||![1,-1].includes(proposed.direction)||!positive(quote?.bid)||!positive(quote?.ask)||quote.ask<quote.bid)return null;
 const d=proposed.direction,entry=d===1?quote.ask:quote.bid,exitSide=d===1?quote.bid:quote.ask,h=e.H1;
 if(!positive(h.atr)||!positive(h.bbLower)||!positive(h.bbUpper)||entry<=h.bbLower||entry>=h.bbUpper)return null;
 const levels=['H4','H1','M15'].flatMap(f=>[e[f].pivot.p,...e[f].pivot.R,...e[f].pivot.S]);
 const behind=levels.filter(x=>positive(x)&&d*(exitSide-x)>=.25*h.atr&&d*(entry-x)<=2.5*h.atr);
 if(!behind.length)return null;
 const anchor=behind.sort((a,b)=>d*(entry-a)-d*(entry-b))[0];
 const stop=d===1?Math.max(h.bbLower,anchor-.1*h.atr):Math.min(h.bbUpper,anchor+.1*h.atr);
 const ahead=levels.filter(x=>positive(x)&&d*(x-entry)>0);
 const target=d===1?Math.min(h.bbUpper,...ahead):Math.max(h.bbLower,...ahead);
 if(!positive(stop)||!positive(target)||d*(exitSide-stop)<=0||d*(target-entry)<=0||d*(target-entry)<d*(entry-stop))return null;
 return {stop,target,entry};
}
export function protectiveBand(position,m1){
 if(!position||![1,-1].includes(position.direction)||!m1?.complete||![m1.close,m1.bbLower,m1.bbUpper].every(positive))return null;
 return position.direction===1&&m1.close<=m1.bbLower||position.direction===-1&&m1.close>=m1.bbUpper?'M1_ADVERSE_BAND':null;
}
