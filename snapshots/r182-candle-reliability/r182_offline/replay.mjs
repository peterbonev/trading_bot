/** R182H2B-D: synthetic-only causal research. No network, order interface or model call. */
import {createHash} from 'node:crypto';
import {canonicalTick,SourceQuality} from '../r182_source/quality.mjs';
import {EvidenceBook,M,stage} from '../r180_technical/indicators.mjs';
import {technicalCandidate,geometry,protectiveBand} from '../r180_technical/gate.mjs';
import {riskPlan,shadowExit,SYMBOLS} from '../r178_fxcm/core.mjs';
export const H=15*M,GAP=2000,TTL=15000;
const check=(x,m)=>{if(!x)throw Error(m);};
const hash=x=>createHash('sha256').update(JSON.stringify(x)).digest('hex');
const safe=x=>Number.isSafeInteger(x)&&x>=0;
const pos=x=>Number.isFinite(x)&&x>0;
const exact=(x,ks)=>x&&typeof x==='object'&&!Array.isArray(x)&&Object.keys(x).length===ks.length&&ks.every(k=>Object.hasOwn(x,k));
const decimal=s=>{const [a,b='']=s.split('.');return BigInt(a)*1000000000n+BigInt(b.padEnd(9,'0'));};
function price(s){const n=Number(s);check(decimal(s)===decimal(n.toFixed(9)),'DECIMAL_PRECISION');return n;}
export function quote(symbol,t){return {symbol,at:t.at,bid:price(t.bid),ask:price(t.ask)};}
export class SequencedMinutes{
 #last=null;#bucket=null;#dead=false;
 push(t,session=0){
  check(!this.#dead,'STOPPED');try{
   canonicalTick(t);const p=this.#last;check(p?t.seq===p.seq+1&&t.at>=p.at:t.seq===0,'SEQUENCE');this.#last={...t};
   if(session===null){this.#bucket=null;return null;}
   const start=Math.floor(t.at/M)*M,mid=(price(t.bid)+price(t.ask))/2,old=this.#bucket;let bar=null;
   if(!old||old.start!==start||old.session!==session){
    if(old&&old.session===session&&old.start+M===start&&old.valid&&start-old.last<=GAP&&t.at-old.last<=GAP)bar={at:start,o:old.o,h:old.h,l:old.l,c:old.c,complete:true};
    this.#bucket={session,start,last:t.at,valid:t.at-start<=GAP,o:mid,h:mid,l:mid,c:mid};
   }else{old.valid&&=t.at-old.last<=GAP;old.last=t.at;old.h=Math.max(old.h,mid);old.l=Math.min(old.l,mid);old.c=mid;}
   return bar;
  }catch(e){this.#dead=true;throw e;}
 }
}
function validInstrument(i,s){return exact(i,['symbol','minQty','stepQty','maxQty','usdPerPriceUnit','marginUsdPerQty','roundTripFeeUsdPerQty'])&&i.symbol===s&&[i.minQty,i.stepQty,i.maxQty,i.usdPerPriceUnit,i.marginUsdPerQty].every(x=>pos(x)&&x<=1e9)&&i.minQty<=i.maxQty&&Number.isFinite(i.roundTripFeeUsdPerQty)&&i.roundTripFeeUsdPerQty>=0&&i.roundTripFeeUsdPerQty<=1e9;}
function validAccount(a){return exact(a,['currency','equity','usableMargin'])&&a.currency==='USD'&&pos(a.equity)&&pos(a.usableMargin)&&a.usableMargin<=a.equity;}
class Feed{
 #quality;#minutes=new SequencedMinutes();#book=new EvidenceBook();#prefix=createHash('sha256');#idx=0;#cfg;#instrument;#account;#virtual;
 constructor(cfg,instrument,account,virtual){check(validInstrument(instrument,cfg.symbol)&&validAccount(account)&&pos(virtual),'CONTRACT');this.#cfg=structuredClone(cfg);this.#quality=new SourceQuality(cfg);this.#instrument=structuredClone(instrument);this.#account=structuredClone(account);this.#virtual=virtual;}
 push(t){
  this.#quality.push(t);this.#prefix.update(canonicalTick(t)+'\n');const c=this.#cfg;
  while(this.#idx<c.sessions.length&&t.at>=c.sessions[this.#idx].end)this.#idx++;
  const s=c.sessions[this.#idx],session=s&&t.at>=s.start?this.#idx:null;
  const bar=this.#minutes.push(t,session),q=quote(c.symbol,t);let m1=null,candidate=null;
  if(bar){this.#book.push(bar,t.at);m1=this.#book.snapshot(bar.at).M1;}
  if(bar&&bar.at===t.at&&t.at%H===0&&t.at+H<c.end&&s.end>t.at+H){
   const e=this.#book.snapshot(t.at),p=technicalCandidate(e),g=geometry(e,p,q);
   if(g){const plan=riskPlan({account:this.#account,instrument:this.#instrument,quote:q,direction:p.direction,stop:g.stop,target:g.target,now:q.at,virtualEquity:this.#virtual});
    if(plan.admitted){const prefix=this.#prefix.copy().digest('hex');const body={symbol:c.symbol,source:c.source,seq:t.seq,at:t.at,receivedAt:t.receivedAt,prefix,evidence:e,proposed:p,quote:q,plan};candidate={id:hash(body),...body};}
   }
  }
  return {q,bar,m1,candidate,session};
 }
 finish(){return this.#quality.finish();}
}
// All inputs are repeatable synchronous iterables. Every pass validates every quote.
function feedFor(config,s){return new Feed(config.sources[s],config.instruments[s],config.account,config.virtualEquity);}
function validate(config){check(exact(config,['sources','instruments','account','virtualEquity'])&&validAccount(config.account)&&pos(config.virtualEquity),'CONFIG');for(const s of SYMBOLS){check(config.sources[s]?.source==='SYNTHETIC'&&config.sources[s].symbol===s&&config.sources[s].maxGapMs===GAP&&validInstrument(config.instruments[s],s),'SYNTHETIC_ONLY');check(config.sources[s].start===config.sources[SYMBOLS[0]].start&&config.sources[s].end===config.sources[SYMBOLS[0]].end,'COMMON_WINDOW');}check(Object.keys(config.sources).length===3&&Object.keys(config.instruments).length===3,'SYMBOLS');}
export function freeze(config,streams){
 validate(config);const candidates=[],audits={};for(const s of SYMBOLS){const f=feedFor(config,s);for(const t of streams[s]){const x=f.push(t);if(x.candidate){candidates.push(x.candidate);check(candidates.length<=10000,'COHORT_LIMIT');}}audits[s]=f.finish();}
 const body={version:'R182H2',config:structuredClone(config),audits,candidates};return {...body,id:hash(body),qualified:false,ordersAuthorized:false};
}
function manifestOK(m){const {id,qualified,ordersAuthorized,...body}=m;check(qualified===false&&ordersAuthorized===false&&id===hash(body)&&m.version==='R182H2','MANIFEST');validate(m.config);}
// Frozen source-order paths, no deduplication. No path may disappear due to its outcome.
export function paths(manifest,streams){
 manifestOK(manifest);const out=[];for(const s of SYMBOLS){const f=feedFor(manifest.config,s),cs=manifest.candidates.filter(c=>c.symbol===s);let i=0,qs=[],total=0;
  for(const t of streams[s]){const x=f.push(t);while(i<cs.length){const c=cs[i];if(t.seq<c.seq)break;check(t.at<=c.at+H,'MISSING_HORIZON');if(!qs.length)check(x.candidate?.id===c.id,'ENTRY_BINDING');else check(t.seq===qs.at(-1).seq+1&&t.at-qs.at(-1).at<=GAP,'PATH_GAP');qs.push({...t});check(++total<=1000000,'PATH_LIMIT');if(t.at<c.at+H)break;out.push({id:c.id,quotes:qs});qs=[];i++;}}
  check(i===cs.length&&hash(f.finish())===hash(manifest.audits[s]),'SOURCE_OR_PATH_CHANGED');
 }return {manifestId:manifest.id,rows:out,qualified:false,ordersAuthorized:false};
}
function pnl(p,q){return p.direction*((p.direction===1?q.bid:q.ask)-p.entry)*p.qty*p.usdPerPriceUnit-p.feeUsd;}
export function veto(c,q){const o=c.quote,p=c.plan,e=c.evidence,d=p.direction,mid=(o.bid+o.ask)/2,drift=Math.min(.1*Math.abs(p.entry-p.stop),mid*.00005),spread=q.ask-q.bid;
 if(Math.max(Math.abs(q.bid-o.bid),Math.abs(q.ask-o.ask))>drift||spread<=0||spread>Math.min(1.5*(o.ask-o.bid),mid*.00005))return 'DRIFT_OR_SPREAD';
 for(const frame of ['M1','H1'])if(q.bid<=e[frame].bbLower||q.ask>=e[frame].bbUpper)return 'BAND';
 const px=d===1?q.bid:q.ask;for(const [i,frame] of ['H4','H1','M15'].entries())if(stage(px,e[frame].pivot,d)<c.proposed.tiers[i])return 'FIBONACCI';
 if(d*(px-p.stop)<=0||d*(p.target-(d===1?q.ask:q.bid))<=0||!geometry(e,technicalCandidate(e),q))return 'GEOMETRY';return null;
}
export function cappedPlan(c,q,account,instrument,virtual,verdict,margin,risk){
 const p=c.plan,d=p.direction,entry=d===1?q.ask:q.bid,r=d*(entry-p.stop)*instrument.usdPerPriceUnit+instrument.roundTripFeeUsdPerQty;
 const base=riskPlan({account,instrument,quote:q,direction:d,stop:p.stop,target:p.target,now:q.at,virtualEquity:virtual,riskFraction:verdict==='REDUCE'?.00125:.0025});if(!base.admitted)return null;
 const raw=Math.min(base.qty,p.qty,p.riskUsd/r,p.marginUsd/instrument.marginUsdPerQty,margin/instrument.marginUsdPerQty,risk/r),qty=Math.floor(raw/instrument.stepQty+1e-10)*instrument.stepQty;
 if(qty<instrument.minQty||qty*r>Math.min(risk,p.riskUsd)+1e-9||qty*instrument.marginUsdPerQty>Math.min(margin,p.marginUsd)+1e-9)return null;
 return {...base,qty,riskUsd:qty*r,marginUsd:qty*instrument.marginUsdPerQty,feeUsd:qty*instrument.roundTripFeeUsdPerQty};
}
export function exitReason(p,q,t,x,discontinuity,stale){
 if(discontinuity||stale||x.session===null)return 'DATA_GAP';
 const exit=shadowExit(p,q,q.at);if(exit)return exit.reason;
 if(x.bar&&(!x.m1||!pos(x.m1.bbLower)||!pos(x.m1.bbUpper)))return 'M1_UNAVAILABLE';
 if(x.bar&&protectiveBand(p,x.m1))return 'M1_ADVERSE_BAND';
 return t.at>=p.horizon?'HORIZON':null;
}
// Global receive-time merge, deterministic symbol priority for tied receipts. Entry is
// strictly after decision and configured execution delay; no same-receipt fills.
export function portfolio(manifest,streams,decisionBundle,{executionDelayMs=0,baseline=false}={}){
 manifestOK(manifest);check(safe(executionDelayMs)&&executionDelayMs<TTL&&typeof baseline==='boolean','DELAY');
 if(baseline){check(decisionBundle===null,'BASELINE_NO_DECISIONS');decisionBundle={manifestId:manifest.id,rows:manifest.candidates.map(c=>({id:c.id,at:c.receivedAt,verdict:'APPROVE',reservedNanoUsd:0}))};}
 check(exact(decisionBundle,['manifestId','rows'])&&decisionBundle.manifestId===manifest.id&&Array.isArray(decisionBundle.rows),'DECISIONS');
 const cfg=manifest.config,cs=new Map(manifest.candidates.map(c=>[c.id,c])),ds=new Map();check(cs.size===manifest.candidates.length,'DUPLICATE_CANDIDATE');
 for(const d of decisionBundle.rows){const c=cs.get(d.id);check(c&&!ds.has(d.id)&&exact(d,['id','at','verdict','reservedNanoUsd'])&&safe(d.at)&&c.receivedAt!==null&&d.at>=c.receivedAt&&['APPROVE','REDUCE','REJECT','HOLD'].includes(d.verdict)&&safe(d.reservedNanoUsd)&&(baseline?d.reservedNanoUsd===0:d.reservedNanoUsd>=40960000||d.verdict==='HOLD'&&d.reservedNanoUsd===0),'DECISION');ds.set(d.id,{...d});}
 check(ds.size===cs.size,'DECISION_COVERAGE');
 const feeds={},iter={},heads={},latest={},pending=new Map(),positions=new Map(),seen=new Set(),logs=[],blockers=new Set();let balance=cfg.account.equity,cost=0,peakMargin=0,peakRisk=0,prev=-1;
 for(const s of SYMBOLS){feeds[s]=feedFor(cfg,s);iter[s]=streams[s][Symbol.iterator]();heads[s]=iter[s].next();}
 const mark=()=>{let e=balance,margin=0,risk=0;for(const [s,p] of positions){e+=pnl(p,latest[s].q);margin+=p.marginUsd;risk+=p.riskUsd;}return {e,margin,risk};};
 function log(type,data){logs.push({type,...data});check(logs.length<=100000,'LOG_LIMIT');}
 function reject(s,p,reason,at){pending.delete(s);log('VETO',{id:p.c.id,reason,at});}
 function close(s,p,q,t,reason){const net=pnl(p,q);balance+=net;positions.delete(s);log('EXIT',{id:p.id,symbol:s,at:t.receivedAt,sourceAt:t.at,seq:t.seq,price:p.direction===1?q.bid:q.ask,reason,pnl:net});}
 while(SYMBOLS.some(s=>!heads[s].done)){
  let s=null;for(const k of SYMBOLS)if(!heads[k].done){check(safe(heads[k].value.receivedAt),'LATENCY_UNOBSERVED');if(s===null||heads[k].value.receivedAt<heads[s].value.receivedAt)s=k;}
  const t=heads[s].value;heads[s]=iter[s].next();const now=t.receivedAt;check(now>=prev,'GLOBAL_RECEIPT_ORDER');prev=now;
  const prior=latest[s],x=feeds[s].push(t),q=x.q;latest[s]={q,t};const discontinuity=prior&&(t.at-prior.t.at>GAP||now-prior.t.receivedAt>GAP),stale=now-t.at>GAP;
  // Existing position exits always precede possible entries on this quote.
  const open=positions.get(s);if(open){const reason=exitReason(open,q,t,x,discontinuity,stale);if(reason){if(reason==='DATA_GAP')blockers.add('POSITION_DATA_GAP');if(reason==='M1_UNAVAILABLE')blockers.add('M1_PROTECTION_UNAVAILABLE');close(s,open,q,t,reason);}}
  const p=pending.get(s);if(p){const c=p.c,d=p.d;const reason=discontinuity||stale||x.session===null?'DATA_GAP':x.bar?'NEW_BAR':now>=c.receivedAt+TTL||now>=c.at+TTL?'EXPIRED':veto(c,q);
   if(reason)reject(s,p,reason,now);
   else if(now>d.at+executionDelayMs&&t.seq>c.seq){
    const {e,margin,risk}=mark(),limit=Math.min(e,cfg.virtualEquity),staleOther=[...positions.keys()].some(k=>now-latest[k].q.at>GAP);
    const available=Math.min(cfg.account.usableMargin-margin,e-margin,limit*.25-margin),riskLeft=limit*.0025-risk;
    const plan=!staleOther&&!positions.has(s)&&pos(e)&&pos(available)&&pos(riskLeft)?cappedPlan(c,q,{currency:'USD',equity:e,usableMargin:available},cfg.instruments[s],cfg.virtualEquity,d.verdict,available,riskLeft):null;
    if(!plan)reject(s,p,'PORTFOLIO_RISK_OR_MARGIN',now);else{positions.set(s,{...plan,id:c.id,horizon:c.at+H});pending.delete(s);const v=mark();peakMargin=Math.max(peakMargin,v.margin);peakRisk=Math.max(peakRisk,v.risk);log('ENTRY',{id:c.id,symbol:s,at:now,sourceAt:t.at,seq:t.seq,price:plan.entry,qty:plan.qty,marginUsd:plan.marginUsd,riskUsd:plan.riskUsd});}
   }
  }
  if(x.candidate){const c=cs.get(x.candidate.id);check(c&&!seen.has(c.id),'CANDIDATE_CHANGED');seen.add(c.id);const d=ds.get(c.id);cost+=d.reservedNanoUsd;check(Number.isSafeInteger(cost),'COST_OVERFLOW');
   if(d.verdict==='APPROVE'||d.verdict==='REDUCE'){if(stale||discontinuity||d.at>=c.at+TTL||positions.has(s)||pending.has(s)){log('VETO',{id:c.id,reason:'INITIAL_HOLD',at:now});}else pending.set(s,{c,d});}else log('VETO',{id:c.id,reason:d.verdict,at:now});
  }
 }
 for(const s of SYMBOLS){const a=feeds[s].finish();check(hash(a)===hash(manifest.audits[s]),'SOURCE_CHANGED');for(const b of a.blockers)blockers.add(s+':'+b);}check(seen.size===cs.size,'MISSING_CANDIDATE');
 for(const p of pending.values()){blockers.add('UNRESOLVED_DECISION');log('VETO',{id:p.c.id,reason:'END_OF_INPUT',at:prev});}if(positions.size)blockers.add('UNRESOLVED_POSITION');
 return {manifestId:manifest.id,arm:baseline?'DETERMINISTIC':'MOCK_GATED',decisionSha256:hash(decisionBundle),status:'HOLD',initialEquity:cfg.account.equity,realizedBalance:balance,reservedInferenceUsd:cost/1e9,realizedNetAfterReservedInference:balance-cfg.account.equity-cost/1e9,peakMargin,peakRisk,openPositions:[...positions.values()],logs,blockers:['SYNTHETIC_ONLY','UNQUALIFIED_MODEL_AND_EXECUTION',...blockers],qualified:false,ordersAuthorized:false};
}
