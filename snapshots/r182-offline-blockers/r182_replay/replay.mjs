/** R182H: causal offline normalization and R180 candidate export. No network. */
import {createHash} from 'node:crypto';
import {EvidenceBook,M} from '../r180_technical/indicators.mjs';
import {technicalCandidate,geometry} from '../r180_technical/gate.mjs';
import {riskPlan,SYMBOLS} from '../r178_fxcm/core.mjs';
import {requestFor} from '../r182_sol/sol_boundary.mjs';
export const H=15*M, DAY=86400000, GAP=2000;
const exact=(x,keys)=>x&&typeof x==='object'&&!Array.isArray(x)&&Object.keys(x).length===keys.length&&keys.every(k=>Object.hasOwn(x,k));
const time=x=>Number.isSafeInteger(x)&&x>=0;
const require=(ok,code)=>{if(!ok)throw Error(code);};
const hash=x=>createHash('sha256').update(JSON.stringify(x)).digest('hex');
function units(s){const [a,b='']=s.split('.');return BigInt(a)*1000000000n+BigInt(b.padEnd(9,'0'));}
function dec(s){require(typeof s==='string'&&/^\d{1,10}(?:\.\d{1,9})?$/.test(s)&&Number(s)<=1e9,'DECIMAL');const n=Number(s);require(units(s)===units(n.toFixed(9)),'DECIMAL_PRECISION');return n;}
function fixed(x){require(Number.isFinite(x)&&x>=0&&x<=1e9,'DECIMAL_RANGE');return x.toFixed(9);}
function project(source,symbol,e,p){
 const frames=Object.fromEntries(['M5','M15','H1','H4'].map(f=>{const x=e[f];return [f,{at:x.at,regime:x.regime,macd:x.macd,roc:x.roc,rsi:x.rsi,adx:x.adx,di:x.di,momentum:x.momentum?.[0],R_stage:x.R_stage,S_stage:x.S_stage,bbLower:x.bbLower,bbUpper:x.bbUpper}];}));
 const m=e.M1;return {source,symbol,asOf:e.at,direction:p.direction,price:e.price,frames,m1:{at:m.at,close:m.close,bbLower:m.bbLower,bbUpper:m.bbUpper}};
}
/** Ticks are normalized exact decimal strings; duplicate ms currently fail closed.
 * Minute is [start,end), emitted only on next received tick at/after end.
 * No carried-forward or manufactured quote. */
export class MinuteBuilder{
 #bucket=null;#last=-1;#stopped=false;
 push(t){
  require(!this.#stopped,'STOPPED');
  try{
   require(exact(t,['at','bid','ask'])&&time(t.at)&&t.at>this.#last,'TICK_TIME_SCHEMA');
   const bid=dec(t.bid),ask=dec(t.ask);require(bid>0&&ask>=bid,'CROSSED_QUOTE');
   const start=Math.floor(t.at/M)*M,mid=(bid+ask)/2,old=this.#bucket;
   let bar=null,missing=0;
   if(!old||start!==old.start){
    if(old){
     const end=old.start+M;
     if(old.valid&&end-old.last<=GAP&&t.at-old.last<=GAP&&start===end)bar={at:end,o:old.o,h:old.h,l:old.l,c:old.c,complete:true};
     else missing++;
     missing+=Math.max(0,(start-end)/M);
    }
    this.#bucket={start,last:t.at,valid:t.at-start<=GAP,o:mid,h:mid,l:mid,c:mid};
   }else{old.valid&&=t.at-old.last<=GAP;old.last=t.at;old.h=Math.max(old.h,mid);old.l=Math.min(old.l,mid);old.c=mid;}
   this.#last=t.at;return {bar,missing,quote:{at:t.at,bid,ask}};
  }catch(e){this.#stopped=true;throw e;}
 }
}
/** One source, symbol and fixed counterfactual account. No quote outcomes in candidate artifact. */
export class CandidateReplay{
 #builder=new MinuteBuilder();#book=new EvidenceBook();#prefix=createHash('sha256');#stopped=false;#seen=0;#counts={ticks:0,completeMinutes:0,excludedMinutes:0,exactBoundaries:0,eligible:0,reasons:{}};#config;
 constructor(config){
  require(exact(config,['source','symbol','start','end','instrument','account','virtualEquity']),'CONFIG_SCHEMA');
  const {source,symbol,start,end,instrument,account,virtualEquity}=config;
  require(['SYNTHETIC','ICM_DEMO_CLAIMED'].includes(source)&&SYMBOLS.includes(symbol)&&time(start)&&time(end)&&start%H===0&&end-start===120*DAY,'CONFIG_WINDOW');
  require(exact(instrument,['symbol','minQty','stepQty','maxQty','usdPerPriceUnit','marginUsdPerQty','roundTripFeeUsdPerQty'])&&instrument.symbol===symbol&&Object.entries(instrument).filter(([k])=>k!=='symbol').every(([k,v])=>Number.isFinite(v)&&v<=1e9&&(k==='roundTripFeeUsdPerQty'?v>=0:v>0))&&instrument.minQty<=instrument.maxQty,'INSTRUMENT');
  require(exact(account,['currency','equity','usableMargin'])&&account.currency==='USD'&&[account.equity,account.usableMargin,virtualEquity].every(x=>Number.isFinite(x)&&x>0&&x<=1e9),'ACCOUNT');
  this.#config={source,symbol,start,end,instrument:{...instrument},account:{...account},virtualEquity};Object.freeze(this);
 }
 #exclude(reason){this.#counts.reasons[reason]=(this.#counts.reasons[reason]||0)+1;return null;}
 push(t){
  require(!this.#stopped,'STOPPED');
  try{
   require(time(t?.at)&&t.at<=this.#config.end,'TICK_AFTER_WINDOW');
   const {bar,missing,quote:q}=this.#builder.push(t);this.#counts.ticks++;this.#counts.excludedMinutes+=missing;
   this.#prefix.update(JSON.stringify([t.at,t.bid,t.ask])+'\n');
   if(bar){this.#book.push(bar,q.at);this.#counts.completeMinutes++;}
   const {source,symbol,start,end,instrument,account,virtualEquity}=this.#config;
   if(q.at%H!==0||q.at<start||q.at+H>=end)return null;
   this.#counts.exactBoundaries++;
   if(!bar||bar.at!==q.at)return this.#exclude('INCOMPLETE_BOUNDARY');
   const e=this.#book.snapshot(q.at),p=technicalCandidate(e);if(!p.admitted)return this.#exclude(p.reason);
   const quote={...q,symbol},g=geometry(e,p,quote);if(!g)return this.#exclude('GEOMETRY');
   // Preserve the scorer's nine-decimal interchange; round levels, then recheck risk.
   const stop=Number(fixed(g.stop)),target=Number(fixed(g.target));
   const args={account,instrument,quote,direction:p.direction,stop,target,now:q.at,virtualEquity};
   const plan=riskPlan(args);if(!plan.admitted)return this.#exclude('RISK_'+plan.reason);
   const reduced=riskPlan({...args,riskFraction:.00125});
   const evidence=project(source,symbol,e,p);let id=hash(evidence),request=null,requestStatus='BROKER_SOURCE_HOLD';
   if(source==='SYNTHETIC'){
    try{request=requestFor(evidence,q.at);id=request.candidateId;requestStatus='SYNTHETIC_READY';}catch{requestStatus='SOL_CONTRACT_HOLD';}
   } // Claimed real data must NOT be relabeled synthetic to use R182C.
   const row={id,symbol,at:q.at,direction:p.direction,bid:t.bid,ask:t.ask,stop:fixed(stop),target:fixed(target),qty:fixed(plan.qty),reduce_qty:fixed(reduced.admitted?reduced.qty:0),multiplier:fixed(instrument.usdPerPriceUnit),fee_per_qty:fixed(instrument.roundTripFeeUsdPerQty)};
   // Do not export silently rounded contract quantities or fees.
   for(const [k,v] of [['qty',plan.qty],['reduce_qty',reduced.admitted?reduced.qty:0],['multiplier',instrument.usdPerPriceUnit],['fee_per_qty',instrument.roundTripFeeUsdPerQty]])require(Number(row[k])===v,'INTERCHANGE_PRECISION');
   this.#counts.eligible++;this.#seen=q.at;
   return {row,evidence,prefixSha256:this.#prefix.copy().digest('hex'),request,requestStatus,qualified:false,ordersAuthorized:false};
  }catch(e){this.#stopped=true;throw e;}
 }
 audit(){const expected=(this.#config.end-this.#config.start)/H-1;return {...structuredClone(this.#counts),expectedBoundaries:expected,missingBoundaries:expected-this.#counts.exactBoundaries,lastCandidateAt:this.#seen,source:this.#config.source,symbol:this.#config.symbol,prefixSha256:this.#prefix.copy().digest('hex'),stopped:this.#stopped,qualified:false,ordersAuthorized:false};}
}
