/** R182F: immutable candle evidence and bounded quote revalidation. Synthetic only. */
import {EvidenceBook} from '../r180_technical/indicators.mjs';
import {technicalCandidate,geometry} from '../r180_technical/gate.mjs';
import {riskPlan,validateQuote} from '../r178_fxcm/core.mjs';
import {OfflineSol,requestFor} from '../r182_sol/sol_boundary.mjs';
import {QUOTE_POLICY,quoteGuard} from './quote_guard.mjs';
const TTL=15000, SYMBOL='EUR/USD';
const exact=(x,keys)=>x&&typeof x==='object'&&!Array.isArray(x)&&Object.keys(x).length===keys.length&&keys.every(k=>Object.hasOwn(x,k));
const integer=x=>Number.isSafeInteger(x)&&x>=0;
const hold=reason=>({status:'HOLD',reason,qualified:false,ordersAuthorized:false});
// Deliberately synthetic contract parameters. No broker specifications are inferred.
const instrument=Object.freeze({symbol:SYMBOL,minQty:100,stepQty:100,maxQty:10000,usdPerPriceUnit:1,marginUsdPerQty:.04,roundTripFeeUsdPerQty:.000005});
function project(e,p){
 const frames=Object.fromEntries(['M5','M15','H1','H4'].map(f=>{
  const x=e[f];return [f,{at:x.at,regime:x.regime,macd:x.macd,roc:x.roc,rsi:x.rsi,adx:x.adx,di:x.di,momentum:x.momentum?.[0],R_stage:x.R_stage,S_stage:x.S_stage,bbLower:x.bbLower,bbUpper:x.bbUpper}];
 }));
 const m=e.M1;
 return {source:'SYNTHETIC',symbol:SYMBOL,asOf:e.at,direction:p.direction,price:e.price,frames,m1:{at:m.at,close:m.close,bbLower:m.bbLower,bbUpper:m.bbUpper}};
}
export class LatestQuoteCoordinator{
 #book=new EvidenceBook();#quote=null;#revision=0;#stopped=false;#busy=false;#clock;#lastNow=-1;#sol;#account;#equity;#window=null;
 constructor({transport,clock,maxCalls=0,maxReservedTokens=0,timeoutMs=5000,virtualEquity=100,usableMargin=100}={}){
  if(typeof clock!=='function'||![virtualEquity,usableMargin].every(x=>Number.isFinite(x)&&x>0&&x<=100000))throw Error('FIXTURE_CONFIG');
  this.#clock=clock;this.#equity=virtualEquity;this.#account=Object.freeze({currency:'USD',equity:virtualEquity,usableMargin});
  this.#sol=new OfflineSol({transport,clock:()=>this.#now(),maxCalls,maxReservedTokens,timeoutMs});
  Object.freeze(this);
 }
 #now(){const n=this.#clock();if(!integer(n)||n<this.#lastNow){this.stop();throw Error('CLOCK');}this.#lastNow=n;return n;}
 // Trusted local replay ingestion only. No HTTP, agent-facing method or live data source.
 pushBar(b){
  if(this.#stopped)return false;
  try{if(!exact(b,['at','o','h','l','c','complete']))throw Error('BAR_SCHEMA');this.#book.push({...b},this.#now());this.#revision++;return true;}
  catch{this.stop();return false;}
 }
 pushQuote(q){
  if(this.#stopped)return false;
  try{const now=this.#now();if(!exact(q,['symbol','bid','ask','at'])||q.symbol!==SYMBOL||!validateQuote(q,now)||this.#quote&&q.at<=this.#quote.at)throw Error('QUOTE');const latest=Object.freeze({...q}),previous=this.#quote;this.#quote=latest;
   const w=this.#window;if(w&&!w.violation){const check=quoteGuard({...w,previous,latest,now});if(!check.ok)w.violation=check.reason;}
   if(w)w.ticks++;return true;}
  catch{this.stop();return false;}
 }
 stop(){this.#stopped=true;this.#revision++;this.#quote=null;}
 status(){return {...this.#sol.status(),coordinatorStopped:this.#stopped,coordinatorBusy:this.#busy};}
 #risk(p,g,q,now,fraction,cap=instrument.maxQty){return riskPlan({account:this.#account,instrument:{...instrument,maxQty:cap},quote:q,direction:p.direction,stop:g.stop,target:g.target,now,riskFraction:fraction,virtualEquity:this.#equity});}
 async evaluate(...args){
  if(args.length)return hold('CALLER_EVIDENCE_DENIED');
  if(this.#stopped||this.#busy)return hold('COORDINATOR_STOPPED_OR_BUSY');
  this.#busy=true;
  try{
   const now=this.#now(),e=this.#book.snapshot();
   if(!e||now-e.at>=TTL||e.at>now)return hold('EVIDENCE_STALE_OR_MISSING');
   const p=technicalCandidate(e);if(!p.admitted)return hold(p.reason);
   const q=this.#quote;if(!validateQuote(q,now,QUOTE_POLICY.maxAgeMs)||q.at<e.at)return hold('QUOTE_STALE_OR_MISSING');
   const g=geometry(e,p,q);if(!g)return hold('GEOMETRY');
   const first=quoteGuard({e,p,original:q,anchor:g,previous:null,latest:q,now});if(!first.ok)return hold(first.reason);
   const initial=this.#risk(p,g,q,now,.0025);if(!initial.admitted)return hold('PRE_RISK_'+initial.reason);
   const c=project(e,p),binding=requestFor(c,now),revision=this.#revision;
   const w={e,p,original:q,anchor:g,violation:null,ticks:0};this.#window=w;
   const decision=await this.#sol.evaluate(c);
   // New completed bars or stop invalidate advice; ticks are checked against the original envelope.
   const end=this.#now();if(this.#stopped||revision!==this.#revision||end-e.at>=TTL)return hold('EVIDENCE_CHANGED_OR_EXPIRED');
   if(w.violation)return hold(w.violation);
   const latest=this.#quote,check=quoteGuard({...w,previous:latest,latest,now:end});if(!check.ok)return hold(check.reason);
   if(decision.status!=='OFFLINE_DECISION')return hold(decision.reason);
   if(decision.candidateId!==binding.candidateId||decision.qualified!==false||decision.ordersAuthorized!==false)return hold('DECISION_BINDING');
   if(decision.decision==='REJECT')return hold('SOL_REJECT');
   // Frozen candle state is private; final technical admission is independently recalculated.
   const fresh=technicalCandidate(this.#book.snapshot());if(!fresh.admitted||fresh.direction!==p.direction||fresh.asOf!==p.asOf)return hold('POST_TECHNICAL');
   const fraction=Math.min(decision.decision==='REDUCE'?.00125:.0025,initial.riskUsd/this.#equity);
   const final=this.#risk(fresh,check.geometry,latest,end,fraction,initial.qty);
   if(!final.admitted)return hold('POST_RISK_'+final.reason);
   if(final.qty>initial.qty||final.riskUsd>initial.riskUsd+1e-9||final.marginUsd>initial.marginUsd+1e-9)return hold('POST_RISK_INCREASE');
   const {admitted,...plan}=final;
   return {status:'HYPOTHETICAL_PLAN',source:'SYNTHETIC',candidateId:binding.candidateId,decision:decision.decision,usage:decision.usage,plan,quoteAt:latest.at,revalidatedTicks:w.ticks,qualified:false,ordersAuthorized:false};
  }catch{this.stop();return hold('COORDINATOR_ERROR');}
  finally{this.#window=null;this.#busy=false;}
 }
}
