/** Frozen historical candidate context and independent 15-minute outcome screen. */
import {createHash} from 'node:crypto';
import {SourceQuality,canonicalTick} from '../r182_source/quality.mjs';
import {SequencedMinutes,quote,H,GAP} from '../r182_offline/replay.mjs';
import {technicalCandidate,geometry} from '../r180_technical/gate.mjs';
import {riskPlan,SYMBOLS} from '../r178_fxcm/core.mjs';
import {ContextBook,overlay,hash,POLICY} from './context.mjs';
const check=(x,m)=>{if(!x)throw Error(m);};
function scan(m,streams,withOutcomes){
 const {id,qualified,ordersAuthorized,...body}=m;check(m.version==='R182H2F'&&qualified===false&&ordersAuthorized===false&&id===hash(body)&&Array.isArray(m.candidates)&&m.candidates.length<=10000,'MANIFEST');
 check(streams&&Object.keys(streams).length===3&&SYMBOLS.every(s=>streams[s]?.[Symbol.iterator]),'STREAMS');
 const rows=[],outcomes=[];for(const symbol of SYMBOLS){const cfg=m.config.sources[symbol],qcheck=new SourceQuality(cfg),minutes=new SequencedMinutes(),book=new ContextBook(symbol),prefix=createHash('sha256'),expected=m.candidates.filter(c=>c.symbol===symbol);let i=0,j=0,active=null;
  function finish(ok){if(!active)return;const {c,last,hit,gap}=active,p=c.plan;const side=c.plan.direction===1?'bid':'ask';const net=px=>p.direction*(px-p.entry)*p.qty*p.usdPerPriceUnit-p.feeUsd;outcomes.push({id:c.id,valid:ok&&!gap,horizonNet:ok&&!gap?net(last[side]):null,tradeNet:ok&&!gap?net(hit??last[side]):null});active=null;}
  for(const t of streams[symbol]){check(t.receivedAt===null,'HISTORICAL_ONLY');qcheck.push(t);prefix.update(canonicalTick(t)+'\n');while(i<cfg.sessions.length&&t.at>=cfg.sessions[i].end)i++;const s=cfg.sessions[i],session=s&&t.at>=s.start?i:null;
   if(active){if(t.at>active.c.at+H)finish(false);else{const q=quote(symbol,t),p=active.c.plan;active.gap||=t.at-active.last.at>GAP||session!==active.session;active.last=q;const px=p.direction===1?q.bid:q.ask;if(active.hit===null&&(p.direction*(px-p.stop)<=0||p.direction*(px-p.target)>=0))active.hit=px;if(t.at===active.c.at+H)finish(true);}}
   const b=minutes.push(t,session);if(!b)continue;book.push(b,t.at);
   if(b.at!==t.at||t.at%H!==0||t.at+H>=cfg.end||s.end<=t.at+H)continue;
   const e=book.snapshot(t.at),p=technicalCandidate(e),q=quote(symbol,t),g=geometry(e,p,q);if(!g)continue;
   const plan=riskPlan({account:m.config.account,instrument:m.config.instruments[symbol],quote:q,direction:p.direction,stop:g.stop,target:g.target,now:q.at,virtualEquity:m.config.virtualEquity});if(!plan.admitted)continue;
   const candidate={symbol,source:cfg.source,seq:t.seq,at:t.at,receivedAt:null,prefix:prefix.copy().digest('hex'),evidence:e,proposed:p,quote:q,plan};const c=expected[j++];check(c&&c.id===hash(candidate)&&hash(c)===hash({id:c.id,...candidate}),'CANDIDATE_CHANGED');
   const signals=book.evidence(t.at,t.at);rows.push({id:c.id,symbol,at:c.at,direction:p.direction,signals,overlay:overlay(p.direction,signals)});
   if(withOutcomes){check(!active,'OVERLAPPING_PATH');active={c,last:q,hit:null,gap:false,session};}
  }
  finish(false);check(j===expected.length&&hash(qcheck.finish())===hash(m.audits[symbol]),'SOURCE_OR_COHORT_CHANGED');
 }
 check(rows.length===m.candidates.length&&new Set(rows.map(r=>r.id)).size===rows.length,'COHORT_COVERAGE');return {rows,outcomes};
}
function seal(m,rows){const body={version:POLICY.version,policy:POLICY,manifestId:m.id,rows};return {...body,id:hash(body),qualified:false,ordersAuthorized:false};}
export function freezeContext(m,streams){return seal(m,scan(m,streams,false).rows);}
export function scoreContext(m,frozen,streams){const {rows,outcomes}=scan(m,streams,true);check(hash(frozen)===hash(seal(m,rows)),'CONTEXT_CHANGED');const byId=new Map(outcomes.map(x=>[x.id,x]));check(byId.size===rows.length,'OUTCOME_COVERAGE');
 function metrics(rs,n=rows.length){const o=rs.map(r=>byId.get(r.id)),valid=o.filter(x=>x.valid),complete=o.length===valid.length,k=valid.filter(x=>x.horizonNet>0).length,p=valid.length?k/valid.length:0,z=1.959963984540054;return {selected:rs.length,coverage:n?rs.length/n:0,valid:valid.length,missing:o.length-valid.length,directionalAccuracy:complete&&valid.length?p:null,wilsonLower95:complete&&valid.length?Math.max(0,(p+z*z/(2*valid.length)-z*Math.sqrt(p*(1-p)/valid.length+z*z/(4*valid.length**2)))/(1+z*z/valid.length)):null,independentTradeNetUsd:complete?valid.reduce((a,x)=>a+x.tradeNet,0):null};}
 const names=['BASELINE','REQUIRE_M15_CONFIRMATION','VETO_CONFIRMED_OPPOSITION'];
 function group(rs){const base=metrics(rs,rs.length);return Object.fromEntries(names.map(k=>{const x=metrics(rs.filter(r=>r.overlay.rules[k]),rs.length);return [k,{...x,incrementalNetUsd:x.independentTradeNetUsd===null||base.independentTradeNetUsd===null?null:x.independentTradeNetUsd-base.independentTradeNetUsd}];}));}
 const rules=group(rows),bySymbol=Object.fromEntries(SYMBOLS.map(s=>[s,group(rows.filter(r=>r.symbol===s))]));
 const labels=[...new Set(rows.flatMap(r=>r.signals.map(s=>s.frame+':'+s.pattern)))].sort();const patterns=Object.fromEntries(labels.map(k=>{const present=r=>r.signals.some(s=>s.frame+':'+s.pattern===k);return [k,{...metrics(rows.filter(present)),without:metrics(rows.filter(r=>!present(r)))}];}));
 return {manifestId:m.id,contextId:frozen.id,status:'HOLD',rules,bySymbol,patterns,blockers:['INDEPENDENT_CANDIDATE_SCREEN_NOT_PORTFOLIO','NO_EMPIRICAL_QUALIFICATION',...(outcomes.some(x=>!x.valid)?['INCOMPLETE_OUTCOMES']:[])],qualified:false,ordersAuthorized:false};}
