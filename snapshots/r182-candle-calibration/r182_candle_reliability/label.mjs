/** Independent close-to-close labels; never imports or reads detector state. */
import {createHash} from 'node:crypto';
const M=60000;
export const LABEL_POLICY=Object.freeze({version:'R182-CANDLE-LABEL-1',gridMinutes:15,lookbackMinutes:60,horizonMinutes:60,trendBps:2,barrierBps:2});
export const hash=x=>createHash('sha256').update(JSON.stringify(x)).digest('hex');
const check=(x,m)=>{if(!x)throw Error(m);};
export class PriceLabels{
 #past=[];#pending=[];#last=null;#session=null;#finished=false;
 push(b,session){check(!this.#finished&&Number.isSafeInteger(b?.at)&&b.at>0&&b.at%M===0&&b.complete===true&&Number.isFinite(b.c)&&b.c>0&&Number.isSafeInteger(session)&&session>=0&&(this.#last===null||b.at>this.#last),'LABEL_INPUT');
  const out=[];if(this.#last!==null&&(b.at!==this.#last+M||session!==this.#session)){for(const p of this.#pending)out.push(this.#finish(p,'MISSING_PATH'));this.#pending=[];this.#past=[];}
  this.#last=b.at;this.#session=session;
  for(const p of this.#pending){const change=(b.c/p.close-1)*10000*p.priorDirection;if(p.firstHit===null&&p.priorDirection!==0&&Math.abs(change)>=LABEL_POLICY.barrierBps){p.firstHit=change<0?'REVERSAL':'CONTINUATION';p.hitAt=b.at;}if(b.at===p.at+LABEL_POLICY.horizonMinutes*M)out.push(this.#finish(p,p.priorDirection===0?'NO_PRIOR_TREND':p.firstHit??'NO_BARRIER'));}
  this.#pending=this.#pending.filter(p=>b.at<p.at+LABEL_POLICY.horizonMinutes*M);
  this.#past.push(b.c);if(this.#past.length>LABEL_POLICY.lookbackMinutes+1)this.#past.shift();
  if(b.at%(LABEL_POLICY.gridMinutes*M)===0){const ready=this.#past.length===LABEL_POLICY.lookbackMinutes+1,change=ready?(b.c/this.#past[0]-1)*10000:null;const priorDirection=ready&&Math.abs(change)>=LABEL_POLICY.trendBps?Math.sign(change):0;const p={at:b.at,session,close:b.c,priorDirection,lookbackBps:change,firstHit:null,hitAt:null};if(ready)this.#pending.push(p);else out.push(this.#finish(p,'MISSING_LOOKBACK'));}
  return out;
 }
 #finish(p,label){const {firstHit,hitAt,...body}=p;const record={...body,label,hitAt:['REVERSAL','CONTINUATION'].includes(label)?hitAt:null};return {id:hash(record),...record};}
 finish(){check(!this.#finished,'LABEL_FINISHED');this.#finished=true;return this.#pending.splice(0).map(p=>this.#finish(p,'MISSING_PATH'));}
}
