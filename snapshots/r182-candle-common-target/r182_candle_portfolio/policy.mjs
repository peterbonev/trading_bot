/** Fixed research rules. No broker or order authority. */
import {ContextBook,overlay,hash} from '../r182_candle_context/context.mjs';
import {FRAMES,M} from '../r180_technical/indicators.mjs';
export const VERSION='R182-CANDLE-PORTFOLIO-1';
export const RULES=Object.freeze(['BASELINE','REQUIRE_M15_CONFIRMATION','VETO_CONFIRMED_OPPOSITION','M1_PROTECT','M1_EXHAUSTION','M15_AND_M1_PROTECT']);
const check=(x,m)=>{if(!x)throw Error(m);};
export function prepareEventPolicy(p){if(p===undefined)return null;check(p&&Object.keys(p).length===1&&RULES.includes(p.rule),'EVENT_POLICY');const body={version:VERSION,rule:p.rule};return {...body,id:hash(body)};}
export function entryAllowed(policy,d,signals){if(!policy)return true;const rule=policy.rule==='M15_AND_M1_PROTECT'?'REQUIRE_M15_CONFIRMATION':policy.rule;return overlay(d,signals).rules[rule]??true;}
/** An opposite reversal formation while the original regime still persists, with RSI retreat and weakening momentum. */
export function exhaustion(event,current,previous,continuous){
 const d=event.direction,old=-d;if(![1,-1].includes(d)||!['REVERSAL','REVERSAL_CONFIRMATION'].includes(event.family)||event.priorTrend!==old||continuous<20||!current||!previous||current.at!==event.at||current.at-previous.at!==FRAMES[event.frame]*M||current.count<50||current.regime!==old||previous.regime!==old||![current.rsi,previous.rsi,current.macd,previous.macd].every(Number.isFinite)||!current.momentum?.every(Number.isFinite)||current.momentum.length!==3)return null;
 const retreat=d===1?previous.rsi<=40&&current.rsi>previous.rsi:previous.rsi>=60&&current.rsi<previous.rsi;
 if(!retreat||current.momentum[0]*d<=0||current.momentum.filter(x=>x*d>0).length<2)return null;
 const body={kind:'TREND_EXHAUSTION',frame:event.frame,pattern:event.pattern,eventId:event.id,at:event.at,observedAt:event.observedAt,protectsAgainst:old,direction:d,ordersAuthorized:false};return {...body,id:hash(body)};
}
export class PortfolioEvents{
 #book;#session;#last=0;#previous={};#runs={};#symbol;
 constructor(symbol){this.#symbol=symbol;this.#book=new ContextBook(symbol);}
 push(b,at,session){if(session!==this.#session){this.#book=new ContextBook(this.#symbol);this.#last=0;this.#previous={};this.#runs={};this.#session=session;}
 if(this.#last&&b.at!==this.#last+M){this.#previous={};this.#runs={};}
 const r=this.#book.push(b,at),e=this.#book.snapshot(b.at),extra=[];
 for(const f of Object.keys(r.emitted)){const x=e[f],prev=this.#previous[f];this.#runs[f]=prev?.at===x.at-FRAMES[f]*M?(this.#runs[f]??0)+1:1;for(const ev of r.events.filter(v=>v.frame===f)){const v=exhaustion(ev,x,prev,this.#runs[f]);if(v)extra.push(v);}this.#previous[f]=x;}
 this.#last=b.at;return {signals:r.signals,exhaustion:extra,evidence:this.#book.evidence(b.at,at)};
 }
}
/** Only newly completed post-entry M1 observations can trigger. Existing exits take precedence. */
export function protection(policy,p,x){if(!policy||!x?.bar||!x.event)return null;const isWarn=['M1_PROTECT','M15_AND_M1_PROTECT'].includes(policy.rule),isExhaust=policy.rule==='M1_EXHAUSTION';if(!isWarn&&!isExhaust)return null;
 const signals=isExhaust?x.event.exhaustion:x.event.signals;const match=signals.filter(s=>s.frame==='M1'&&s.at===x.bar.at&&s.at>p.entryAt&&s.protectsAgainst===p.direction).sort((a,b)=>a.id.localeCompare(b.id));return match.length?{reason:isExhaust?'M1_CANDLE_EXHAUSTION':'M1_CANDLE_WARNING',eventIds:match.map(s=>s.id)}:null;}
