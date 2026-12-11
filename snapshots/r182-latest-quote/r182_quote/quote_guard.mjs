/** R182F experimental synthetic quote envelope. No broker or model I/O. */
import {validateQuote} from '../r178_fxcm/core.mjs';
import {geometry} from '../r180_technical/gate.mjs';
import {stage} from '../r180_technical/indicators.mjs';
export const QUOTE_POLICY=Object.freeze({maxAgeMs:2000,maxGapMs:2000,driftStopFraction:.10,driftBps:.5,maxSpreadRatio:1.5,maxSpreadBps:.5});
const fail=reason=>({ok:false,reason});
const mid=q=>q.bid+(q.ask-q.bid)/2;
const spread=q=>q.ask-q.bid;
/** Inputs are private, trusted R180 evidence and an original admitted geometry. */
export function quoteGuard({e,p,original,anchor,previous,latest,now}){
 const policy=QUOTE_POLICY;
 if(!Number.isSafeInteger(now)||!validateQuote(latest,now,policy.maxAgeMs)||latest.symbol!==original.symbol||latest.at<e.at)return fail('QUOTE_FRESHNESS');
 if(previous&&(latest.at<previous.at||latest.at-previous.at>policy.maxGapMs))return fail('QUOTE_GAP');
 const d=p.direction,entry=d===1?latest.ask:latest.bid,exit=d===1?latest.bid:latest.ask;
 const baseSpread=spread(original),currentSpread=spread(latest);
 if(!(baseSpread>0&&currentSpread>0)||currentSpread>Math.min(baseSpread*policy.maxSpreadRatio,mid(original)*policy.maxSpreadBps/10000))return fail('QUOTE_SPREAD');
 const drift=Math.min(Math.abs(anchor.entry-anchor.stop)*policy.driftStopFraction,mid(original)*policy.driftBps/10000);
 if(!(drift>0)||Math.max(Math.abs(latest.bid-original.bid),Math.abs(latest.ask-original.ask))>drift)return fail('QUOTE_DRIFT');
 for(const frame of ['M1','H1'])if(!(latest.bid>e[frame].bbLower&&latest.ask<e[frame].bbUpper))return fail('QUOTE_BAND_'+frame);
 if(d*(exit-anchor.stop)<=0||d*(anchor.target-entry)<=0)return fail('QUOTE_STOP_TARGET');
 // The conservative exit-side price must retain every original directional tier.
 for(const [i,frame] of ['H4','H1','M15'].entries())if(stage(exit,e[frame].pivot,d)<p.tiers[i])return fail('QUOTE_FIBONACCI_'+frame);
 const g=geometry(e,p,latest);
 if(!g||g.stop!==anchor.stop||g.target!==anchor.target)return fail('QUOTE_GEOMETRY');
 return {ok:true,geometry:g};
}
