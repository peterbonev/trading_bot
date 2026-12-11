/** R182H2F: historical counterfactual execution. No broker, model or order API. */
import {createHash} from 'node:crypto';
import {canonicalTick,SourceQuality} from '../r182_source/quality.mjs';
import {EvidenceBook} from '../r180_technical/indicators.mjs';
import {technicalCandidate,geometry} from '../r180_technical/gate.mjs';
import {riskPlan,SYMBOLS} from '../r178_fxcm/core.mjs';
import {SequencedMinutes,quote,veto,cappedPlan,exitReason,H,GAP,TTL} from '../r182_offline/replay.mjs';
import {preparePolicy,entryCap,exitCap,remaining} from '../r182_historical_g/policy.mjs';
import {prepareEventPolicy,PortfolioEvents,entryAllowed,protection} from '../r182_candle_portfolio/policy.mjs';
const check=(x,m)=>{if(!x)throw Error(m);};
const exact=(x,ks)=>x&&typeof x==='object'&&!Array.isArray(x)&&Object.keys(x).length===ks.length&&ks.every(k=>Object.hasOwn(x,k));
const hash=x=>createHash('sha256').update(JSON.stringify(x)).digest('hex');
const safe=x=>Number.isSafeInteger(x)&&x>=0;
const pos=x=>Number.isFinite(x)&&x>0&&x<=1e9;
const nonneg=x=>Number.isFinite(x)&&x>=0&&x<=1e9;
const symMap=x=>exact(x,SYMBOLS);
function configCheck(c){
 check(exact(c,['sources','instruments','account','virtualEquity'])&&symMap(c.sources)&&symMap(c.instruments)&&exact(c.account,['currency','equity','usableMargin'])&&c.account.currency==='USD'&&pos(c.account.equity)&&pos(c.account.usableMargin)&&c.account.usableMargin<=c.account.equity&&pos(c.virtualEquity),'CONFIG');
 const first=c.sources[SYMBOLS[0]];
 for(const s of SYMBOLS){const a=c.sources[s],i=c.instruments[s];check(a.symbol===s&&a.source===first.source&&['SYNTHETIC','ICM_DEMO_CLAIMED'].includes(a.source)&&a.start===first.start&&a.end===first.end&&a.maxGapMs===GAP,'SOURCE_CONFIG');new SourceQuality(a);check(exact(i,['symbol','minQty','stepQty','maxQty','usdPerPriceUnit','marginUsdPerQty','roundTripFeeUsdPerQty'])&&i.symbol===s&&[i.minQty,i.stepQty,i.maxQty,i.usdPerPriceUnit,i.marginUsdPerQty].every(pos)&&i.minQty<=i.maxQty&&nonneg(i.roundTripFeeUsdPerQty),'INSTRUMENT');}
}
class Feed{
 #quality;#minute=new SequencedMinutes();#book=new EvidenceBook();#prefix=createHash('sha256');#index=0;#events;
 constructor(cfg,s,events=false){this.#events=events?new PortfolioEvents(s):null;this.c=cfg.sources[s];this.i=cfg.instruments[s];this.account=cfg.account;this.virtual=cfg.virtualEquity;this.#quality=new SourceQuality(this.c);}
 push(t){
  check(t?.receivedAt===null,'HISTORICAL_RECEIPT_MUST_BE_NULL');this.#quality.push(t);this.#prefix.update(canonicalTick(t)+'\n');
  const c=this.c;while(this.#index<c.sessions.length&&t.at>=c.sessions[this.#index].end)this.#index++;const s=c.sessions[this.#index],session=s&&t.at>=s.start?this.#index:null;
  const q=quote(c.symbol,t),bar=this.#minute.push(t,session);let m1=null,candidate=null,event=null;
  if(bar){this.#book.push(bar,t.at);m1=this.#book.snapshot(bar.at).M1;if(this.#events)event=this.#events.push(bar,t.at,session);}
  if(bar&&bar.at===t.at&&t.at%H===0&&t.at+H<c.end&&s.end>t.at+H){const e=this.#book.snapshot(t.at),p=technicalCandidate(e),g=geometry(e,p,q);if(g){const plan=riskPlan({account:this.account,instrument:this.i,quote:q,direction:p.direction,stop:g.stop,target:g.target,now:q.at,virtualEquity:this.virtual});if(plan.admitted){const body={symbol:c.symbol,source:c.source,seq:t.seq,at:t.at,receivedAt:null,prefix:this.#prefix.copy().digest('hex'),evidence:e,proposed:p,quote:q,plan};candidate={id:hash(body),...body};}}}
  return {q,bar,m1,candidate,session,event};
 }
 finish(){return this.#quality.finish();}
}
export function freezeHistorical(config,streams){
 config=structuredClone(config);configCheck(config);check(symMap(streams),'STREAMS');const candidates=[],audits={};for(const s of SYMBOLS){const f=new Feed(config,s);for(const t of streams[s]){const x=f.push(t);if(x.candidate){candidates.push(x.candidate);check(candidates.length<=10000,'COHORT_LIMIT');}}audits[s]=f.finish();}
 const body={version:'R182H2F',config,audits,candidates};return {...body,id:hash(body),qualified:false,ordersAuthorized:false};
}
function manifestCheck(m){check(exact(m,['version','config','audits','candidates','id','qualified','ordersAuthorized']),'MANIFEST_SCHEMA');const {id,qualified,ordersAuthorized,...body}=m;check(m.version==='R182H2F'&&qualified===false&&ordersAuthorized===false&&id===hash(body)&&Array.isArray(m.candidates)&&m.candidates.length<=10000&&symMap(m.audits),'MANIFEST');configCheck(m.config);}
export function scenarioCheck(s,c){
 check(exact(s,['name','quoteDelayMs','decisionDelayMs','entryDelayMs','exitDelayMs','costs'])&&typeof s.name==='string'&&/^[A-Za-z0-9_-]{1,64}$/.test(s.name)&&[s.quoteDelayMs,s.decisionDelayMs,s.entryDelayMs,s.exitDelayMs].every(x=>safe(x)&&x<=60000)&&symMap(s.costs),'SCENARIO');
 for(const symbol of SYMBOLS){const k=s.costs[symbol],a=c.sources[symbol];check(exact(k,['extraHalfSpread','entrySlip','exitSlip','financing'])&&[k.extraHalfSpread,k.entrySlip,k.exitSlip].every(nonneg)&&Array.isArray(k.financing)&&k.financing.length<=1000,'COSTS');let last=-1;for(const e of k.financing){check(exact(e,['at','longUsdPerQty','shortUsdPerQty'])&&safe(e.at)&&e.at>last&&e.at>=a.start&&e.at<a.end&&nonneg(e.longUsdPerQty)&&nonneg(e.shortUsdPerQty),'FINANCING');last=e.at;}}
}
/** Financing convention: debit events strictly after entry source time, through exit inclusive. */
export function financingPerQty(events,d,start,end){check([1,-1].includes(d)&&safe(start)&&safe(end)&&end>=start,'FINANCING_INTERVAL');let n=0;for(const e of events){if(e.at>end)break;if(e.at>start)n+=d===1?e.longUsdPerQty:e.shortUsdPerQty;}return n;}
export function stressedQuote(q,k){const v={...q,bid:q.bid-k.extraHalfSpread,ask:q.ask+k.extraHalfSpread};check(pos(v.bid)&&pos(v.ask)&&v.ask>=v.bid,'STRESSED_QUOTE');return v;}
export function entryQuote(q,k,d){const v={...q};if(d===1)v.ask+=k.entrySlip;else v.bid-=k.entrySlip;check(pos(v.bid)&&pos(v.ask)&&v.ask>=v.bid,'ENTRY_QUOTE');return v;}
export function exitPrice(q,k,d){const v=d===1?q.bid-k.exitSlip:q.ask+k.exitSlip;check(pos(v),'EXIT_PRICE');return v;}
export function netAt(p,q,k,at){const px=exitPrice(q,k,p.direction),financing=p.qty*financingPerQty(k.financing,p.direction,p.entryAt,at);return {price:px,financing,pnl:p.direction*(px-p.entry)*p.qty*p.usdPerPriceUnit-p.feeUsd-financing};}
/** No assumption that the first observed quote is executable during a closed session. */
export function runHistorical(manifest,streams,scenario,executionPolicy,eventPolicy){
 manifestCheck(manifest);scenario=structuredClone(scenario);const cfg=manifest.config;scenarioCheck(scenario,cfg);check(symMap(streams),'STREAMS');
 const policy=preparePolicy(manifest,executionPolicy),eventRule=prepareEventPolicy(eventPolicy);check(!eventRule||!policy?.p.decisions,'EVENT_DETERMINISTIC_ONLY');
 const cs=new Map(manifest.candidates.map(c=>[c.id,c]));check(cs.size===manifest.candidates.length,'DUPLICATE_CANDIDATE');const seen=new Set(),pending=new Map(),positions=new Map(),logs=[],blockers=new Set(['COUNTERFACTUAL_ONLY','LATENCY_ASSUMED_NOT_MEASURED','SOURCE_AND_CONTRACT_UNVERIFIED']);
 const feeds={},iter={},heads={},latest={};let balance=cfg.account.equity,peakMargin=0,peakRisk=0,totalFinancing=0,totalFees=0,totalSlip=0,prev=-1;
 for(const s of SYMBOLS){feeds[s]=new Feed(cfg,s,!!eventRule&&eventRule.rule!=='BASELINE');iter[s]=streams[s][Symbol.iterator]();heads[s]=iter[s].next();}
 function log(type,data){logs.push({type,...data});check(logs.length<=100000,'LOG_LIMIT');}
 function mark(now){let e=balance,margin=0,risk=0;for(const [s,p] of positions){const l=latest[s];e+=netAt(p,l.q,scenario.costs[s],Math.max(p.entryAt,now-scenario.quoteDelayMs)).pnl;margin+=p.marginUsd;risk+=p.riskUsd;}return {e,margin,risk};}
 function reject(s,p,reason,now){pending.delete(s);log('VETO',{id:p.c.id,symbol:s,reason,simulatedAt:now});}
 function close(s,p,q,t,now){const original=p; if(policy){p=exitCap(p,policy.p.liquidity[s].exitQty,cfg.instruments[s]);if(!p){blockers.add('EXIT_LIQUIDITY_BLOCKED');return;}}const k=scenario.costs[s],v=netAt(p,q,k,t.at);balance+=v.pnl;totalFinancing+=v.financing;totalFees+=p.feeUsd;totalSlip+=p.qty*p.usdPerPriceUnit*(k.entrySlip+k.exitSlip);const rest=remaining(original,p);if(rest){positions.set(s,rest);blockers.add('PARTIAL_EXIT_ASSUMED');}else positions.delete(s);log(rest?'PARTIAL_EXIT':'EXIT',{qty:p.qty,remainingQty:rest?.qty??0,id:p.id,symbol:s,sourceAt:t.at,simulatedAt:now,seq:t.seq,trigger:p.trigger,price:v.price,financingUsd:v.financing,feeUsd:p.feeUsd,pnl:v.pnl});}
 try{while(SYMBOLS.some(s=>!heads[s].done)){
  let s=null;for(const k of SYMBOLS)if(!heads[k].done){check(safe(heads[k].value.at),'SOURCE_TIME');if(s===null||heads[k].value.at<heads[s].value.at)s=k;}
  const t=heads[s].value;heads[s]=iter[s].next();const now=t.at+scenario.quoteDelayMs;check(safe(now)&&now>=prev,'SIMULATED_CLOCK');prev=now;
  const prior=latest[s],x=feeds[s].push(t),k=scenario.costs[s],q=stressedQuote(x.q,k);latest[s]={q,t,session:x.session};const gap=!!prior&&(t.at-prior.t.at>GAP||prior.session!==x.session),stale=scenario.quoteDelayMs>GAP;
  const p=positions.get(s);if(p){
   if(gap||x.session===null){blockers.add('POSITION_DATA_GAP');if(!p.trigger)p.trigger={reason:'DATA_GAP',simulatedAt:now,seq:t.seq};}
   if(!p.trigger){const reason=exitReason(p,q,t,x,false,stale);if(reason){p.trigger={reason,simulatedAt:now,seq:t.seq};if(reason==='M1_UNAVAILABLE'||reason==='DATA_GAP')blockers.add(reason);}else{const warning=protection(eventRule,p,x);if(warning)p.trigger={...warning,simulatedAt:now,seq:t.seq};}}
   if(p.trigger&&x.session!==null&&now>=p.trigger.simulatedAt+scenario.exitDelayMs&&(scenario.exitDelayMs===0||t.seq>p.trigger.seq))close(s,p,q,t,now);
  }
  const w=pending.get(s);if(w){const c=w.c;const reason=gap||stale||x.session===null?'DATA_GAP':x.bar?'NEW_BAR':now>=c.at+TTL?'EXPIRED':veto(c,q);
   if(reason)reject(s,w,reason,now);
   else if(now>w.ready&&t.seq>c.seq){const {e,margin,risk}=mark(now),limit=Math.min(e,cfg.virtualEquity),available=Math.min(cfg.account.usableMargin-margin,e-margin,limit*.25-margin),riskLeft=limit*.0025-risk,otherStale=[...positions.keys()].some(a=>latest[a].session===null||now-latest[a].t.at>GAP);
    const i=cfg.instruments[s],d=c.plan.direction,fill=entryQuote(q,k,d),reserveFin=financingPerQty(k.financing,d,t.at,Math.min(cfg.sources[s].end,c.at+H+scenario.exitDelayMs+scenario.quoteDelayMs+GAP)),effective={...i,roundTripFeeUsdPerQty:i.roundTripFeeUsdPerQty+k.exitSlip*i.usdPerPriceUnit+reserveFin};
    let plan=!otherStale&&!positions.has(s)&&pos(e)&&pos(available)&&pos(riskLeft)?cappedPlan(c,fill,{currency:'USD',equity:e,usableMargin:available},effective,cfg.virtualEquity,w.verdict??'APPROVE',available,riskLeft):null;
    const requestedQty=plan?.qty??0;if(policy)plan=entryCap(plan,policy.p.liquidity[s].entryQty,i);
    if(!plan)reject(s,w,requestedQty>0?'ENTRY_LIQUIDITY_BLOCKED':'PORTFOLIO_RISK_OR_COST',now);else{positions.set(s,{...plan,feeUsd:plan.qty*i.roundTripFeeUsdPerQty,id:c.id,entryAt:t.at,horizon:c.at+H,trigger:null});pending.delete(s);const v=mark(now);peakMargin=Math.max(peakMargin,v.margin);peakRisk=Math.max(peakRisk,v.risk);log('ENTRY',{requestedQty,id:c.id,symbol:s,sourceAt:t.at,simulatedAt:now,seq:t.seq,price:plan.entry,qty:plan.qty,riskUsd:plan.riskUsd,marginUsd:plan.marginUsd,reservedFinancingUsd:plan.qty*reserveFin});}
   }
  }
  if(x.candidate){const c=cs.get(x.candidate.id);check(c&&!seen.has(c.id),'CANDIDATE_CHANGED');seen.add(c.id);const verdict=policy?.decisions.get(c.id)?.verdict??'APPROVE';const ready=now+scenario.decisionDelayMs+scenario.entryDelayMs;if(verdict==='REJECT'||verdict==='HOLD')log('VETO',{id:c.id,symbol:s,reason:verdict,simulatedAt:now});else if(eventRule&&eventRule.rule!=='BASELINE'&&!entryAllowed(eventRule,c.plan.direction,x.event?.evidence??[]))log('VETO',{id:c.id,symbol:s,reason:'CANDLE_ENTRY_FILTER',simulatedAt:now});else if(stale||gap||ready>=c.at+TTL||positions.has(s)||pending.has(s)||veto(c,q))log('VETO',{id:c.id,symbol:s,reason:'INITIAL_HOLD',simulatedAt:now});else pending.set(s,{c,ready,verdict});}
 }
 for(const s of SYMBOLS){const a=feeds[s].finish();check(hash(a)===hash(manifest.audits[s]),'SOURCE_CHANGED');for(const b of a.blockers)blockers.add(s+':'+b);}check(seen.size===cs.size,'MISSING_CANDIDATE');
 for(const [s,p] of pending){blockers.add('UNRESOLVED_ENTRY');reject(s,p,'END_OF_INPUT',prev);}if(positions.size)blockers.add('UNRESOLVED_POSITION');
 return {version:eventRule?'R182-CANDLE-PORTFOLIO-1':policy?'R182H2G':'R182H2F',...(eventRule?{eventPolicy:eventRule}:{}),...(policy?{executionPolicySha256:policy.digest,liquidityBasis:'ASSUMED_PER_QUOTE',arm:policy.p.decisions?'MOCK_GATED':'DETERMINISTIC',reservedInferenceUsd:policy.cost/1e9,realizedNetAfterReservedInference:balance-cfg.account.equity-policy.cost/1e9,partialExits:logs.filter(x=>x.type==='PARTIAL_EXIT').length}:{}),manifestId:manifest.id,source:cfg.sources[SYMBOLS[0]].source,scenario,scenarioSha256:hash(scenario),latencyBasis:'ASSUMED',status:'HOLD',initialEquity:cfg.account.equity,realizedBalance:balance,realizedNetUsd:balance-cfg.account.equity,financingUsd:totalFinancing,feeUsd:totalFees,adverseSlippageUsd:totalSlip,peakMargin,peakRisk,candidates:cs.size,entries:logs.filter(x=>x.type==='ENTRY').length,exits:logs.filter(x=>x.type==='EXIT').length,openPositions:[...positions.values()],logs,blockers:[...blockers],qualified:false,ordersAuthorized:false};
 }finally{for(const s of SYMBOLS)iter[s]?.return?.();}
}
