/** H2E: read-only legacy MOCK journal bridge; never calls a network transport. */
import fs from 'node:fs';
import path from 'node:path';
import {createHash} from 'node:crypto';
import {isDeepStrictEqual} from 'node:util';
import {requestFor} from '../r182_sol/sol_boundary.mjs';
import {reconcile} from '../r182_replay/decisions.mjs';
import {journalStatus} from '../r182_inference/transport.mjs';
const check=(x,m)=>{if(!x)throw Error(m);};
const digest=b=>createHash('sha256').update(b).digest('hex');
const hash=x=>digest(JSON.stringify(x));
const hex=x=>typeof x==='string'&&/^[0-9a-f]{64}$/.test(x);
const time=x=>Number.isSafeInteger(x)&&x>=0;
const exact=(x,ks)=>x&&typeof x==='object'&&!Array.isArray(x)&&Object.keys(x).length===ks.length&&ks.every(k=>Object.hasOwn(x,k));
const F=['M5','M15','H1','H4'];
function manifestCheck(m){
 check(exact(m,['version','config','audits','candidates','id','qualified','ordersAuthorized']),'MANIFEST_SCHEMA');
 const {id,qualified,ordersAuthorized,...body}=m;
 check(m.version==='R182H2'&&qualified===false&&ordersAuthorized===false&&id===hash(body)&&Array.isArray(m.candidates)&&m.candidates.length<=10000,'MANIFEST');
 check(['EUR/USD','GBP/USD','XAU/USD'].every(s=>m.config?.sources?.[s]?.source==='SYNTHETIC'),'SYNTHETIC_ONLY');
}
function project(c){const e=c.evidence,m=e.M1;
 return {source:c.source,symbol:c.symbol,asOf:e.at,direction:c.proposed.direction,price:e.price,frames:Object.fromEntries(F.map(f=>{const x=e[f];return [f,{at:x.at,regime:x.regime,macd:x.macd,roc:x.roc,rsi:x.rsi,adx:x.adx,di:x.di,momentum:x.momentum?.[0]??null,R_stage:x.R_stage,S_stage:x.S_stage,bbLower:x.bbLower,bbUpper:x.bbUpper}];})),m1:{at:m.at,close:m.close,bbLower:m.bbLower,bbUpper:m.bbUpper}};
}
/** Freeze before the first mock attempt; keep with the source manifest independently. */
export function prepareBinding(manifest){
 manifestCheck(manifest);const ids=new Set(),legacyIds=new Set(),keys=new Set();const rows=[];
 for(const c of manifest.candidates){
  const {id,...body}=c,key=c.symbol+':'+c.at;
  check(hex(id)&&id===hash(body)&&!ids.has(id)&&!keys.has(key)&&c.source==='SYNTHETIC'&&hex(c.prefix)&&time(c.seq)&&time(c.at)&&time(c.receivedAt)&&c.receivedAt>=c.at&&c.evidence?.at===c.at&&c.proposed?.asOf===c.at&&c.quote?.at===c.at&&c.quote.symbol===c.symbol&&c.plan?.symbol===c.symbol&&c.plan.direction===c.proposed.direction&&[1,-1].includes(c.plan.direction),'CANDIDATE_BINDING');
  ids.add(id);keys.add(key);let evidence=project(c),request=null;
  try{request=requestFor(evidence,c.receivedAt);}catch{/* incompatible evidence remains HOLD; no attempt allowed */}
  const legacyId=request?.candidateId??id;check(!legacyIds.has(legacyId),'LEGACY_COLLISION');legacyIds.add(legacyId);
  rows.push({id,legacyId,key,seq:c.seq,at:c.at,receivedAt:c.receivedAt,prefix:c.prefix,requestStatus:request?'SYNTHETIC_READY':'SOL_CONTRACT_HOLD',evidence,request});
 }
 const body={version:'R182H2E',manifestId:manifest.id,rows};return {...body,id:hash(body),qualified:false,ordersAuthorized:false};
}
/** Digests are operator-provided seals; not signatures, not proof of provenance. */
function snapshot(dir,sha){
 check(typeof dir==='string'&&hex(sha),'JOURNAL_SEAL');
 const p=path.join(dir,'journal.jsonl');check(!fs.existsSync(path.join(dir,'inflight.lock')),'JOURNAL_INFLIGHT');
 const s=journalStatus(dir);check(s.mode==='MOCK','MOCK_ONLY');const raw=fs.readFileSync(p);check(digest(raw)===sha,'JOURNAL_DIGEST');
 // Legacy reader accepts noncanonical JSON; refuse duplicate keys and ambiguous records.
 const canonical=raw.toString('utf8').slice(0,-1).split('\n').map(line=>JSON.stringify(JSON.parse(line))).join('\n')+'\n';check(raw.equals(Buffer.from(canonical)),'JOURNAL_CANONICAL');
 return s;
}
/** Receipt envelope binds both IDs and the pre-frozen map. No network calls. */
export async function reconcileBound({manifest,binding,journals,receipts,receiptsSha256}){
 const expected=prepareBinding(manifest);check(isDeepStrictEqual(binding,expected),'BINDING_CHANGED');
 check(Array.isArray(journals)&&journals.length<=100&&Array.isArray(receipts)&&receipts.length<=10000&&hex(receiptsSha256)&&hash(receipts)===receiptsSha256,'INPUT_SEAL');
 // Snapshot input values before asynchronous validation.
 binding=structuredClone(binding);journals=structuredClone(journals);receipts=structuredClone(receipts);
 const byId=new Map(binding.rows.map(r=>[r.id,r])),dirs=new Set(),states=[];
 for(const j of journals){check(exact(j,['dir','sha256','bindingId'])&&j.bindingId===binding.id&&!dirs.has(j.dir),'JOURNAL_BINDING');dirs.add(j.dir);states.push(snapshot(j.dir,j.sha256));}
 const oldReceipts=[],early=new Set(),seen=new Set();
 for(const r of receipts){const b=byId.get(r.id);check(exact(r,['id','legacyId','bindingId','at','response'])&&b&&b.requestStatus==='SYNTHETIC_READY'&&r.legacyId===b.legacyId&&r.bindingId===binding.id&&!seen.has(r.id)&&time(r.at)&&r.at>=b.at,'RECEIPT_BINDING');seen.add(r.id);if(r.at<b.receivedAt)early.add(r.id);oldReceipts.push({id:r.legacyId,at:r.at,response:r.response});}
 let result;
 if(!binding.rows.length){check(!journals.length&&!receipts.length,'EMPTY_COHORT_ATTEMPT');result={bundle:{rows:[]},audit:{journals:[],blockers:['EMPTY_COHORT']}};}
 else result=await reconcile({manifestId:binding.manifestId,cohort:binding.rows.map(r=>({id:r.legacyId,symbol:r.evidence.symbol,at:r.at,direction:r.evidence.direction})),evidence:binding.rows.map(r=>({id:r.legacyId,evidence:r.evidence,request:r.request,requestStatus:r.requestStatus,qualified:false,ordersAuthorized:false})),journals:journals.map(j=>j.dir),receipts:oldReceipts});
 for(const [i,j] of journals.entries()){check(isDeepStrictEqual(states[i],snapshot(j.dir,j.sha256))&&result.audit.journals[i].sha256===j.sha256,'JOURNAL_CHANGED');}
 const byLegacy=new Map(result.bundle.rows.map(r=>[r.id,r]));check(byLegacy.size===binding.rows.length,'RECONCILE_COVERAGE');
 let cost=0,attempts=0;const blockers=[...result.audit.blockers];const rows=binding.rows.map(b=>{const r=byLegacy.get(b.legacyId);check(r,'MISSING_RECONCILE_ROW');cost+=r.reserved_nano_usd;attempts+=Number(r.attempted);check(Number.isSafeInteger(cost),'COST_OVERFLOW');if(early.has(b.id))blockers.push('PRE_RECEIPT_DECISION:'+b.id);if(b.requestStatus!=='SYNTHETIC_READY')blockers.push('SOL_CONTRACT_HOLD:'+b.id);return {id:b.id,at:Math.max(b.receivedAt,r.at),verdict:early.has(b.id)?'HOLD':r.decision,reservedNanoUsd:r.reserved_nano_usd};});
 check(cost===states.reduce((a,b)=>a+b.reservedNanoUsd,0)&&attempts===states.reduce((a,b)=>a+b.attempts,0),'TOTAL_RESERVATIONS');
 return {bundle:{manifestId:binding.manifestId,rows},audit:{bindingId:binding.id,receiptsSha256,attempts,reservedNanoUsd:cost,journals:result.audit.journals,blockers,qualification:'HOLD_MOCK_OR_UNVERIFIED',qualified:false,ordersAuthorized:false}};
}
