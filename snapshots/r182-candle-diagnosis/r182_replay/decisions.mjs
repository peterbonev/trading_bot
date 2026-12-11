/** Reconcile immutable local MOCK journal snapshots and saved responses. No API. */
import fs from 'node:fs';
import path from 'node:path';
import {createHash} from 'node:crypto';
import {journalStatus,INPUT,OUTPUT,TOKENS} from '../r182_inference/transport.mjs';
import {MODEL,requestFor,OfflineSol} from '../r182_sol/sol_boundary.mjs';
const exact=(x,keys)=>x&&typeof x==='object'&&!Array.isArray(x)&&Object.keys(x).length===keys.length&&keys.every(k=>Object.hasOwn(x,k));
const require=(ok,code)=>{if(!ok)throw Error(code);};
const hex=x=>typeof x==='string'&&/^[0-9a-f]{64}$/.test(x);
const time=x=>Number.isSafeInteger(x)&&x>=0;
const digest=b=>createHash('sha256').update(b).digest('hex');
export async function reconcile({manifestId,cohort,evidence,journals,receipts}){
 require(hex(manifestId)&&[cohort,evidence,journals,receipts].every(Array.isArray)&&cohort.length>0&&cohort.length<=10000&&journals.length<=100,'INPUT');
 const candidates=new Map(),features=new Map(),saved=new Map(),attempts=new Map(),keys=new Set(),audit=[],blockers=[];
 for(const c of cohort){require(hex(c.id)&&!candidates.has(c.id)&&time(c.at),'CANDIDATE');const k=c.symbol+':'+c.at;require(!keys.has(k),'CANDIDATE_KEY');keys.add(k);candidates.set(c.id,c);}
 for(const f of evidence){
  const c=candidates.get(f.id);require(c&&!features.has(f.id)&&f.evidence?.symbol===c.symbol&&f.evidence.asOf===c.at&&f.evidence.direction===c.direction&&f.qualified===false&&f.ordersAuthorized===false,'FEATURE_BINDING');
  if(f.requestStatus==='SYNTHETIC_READY')require(f.evidence.source==='SYNTHETIC'&&requestFor(f.evidence,c.at).candidateId===c.id,'REQUEST_BINDING');
  else require(['SOL_CONTRACT_HOLD','BROKER_SOURCE_HOLD'].includes(f.requestStatus)&&f.request===null,'REQUEST_HOLD');
  features.set(f.id,f);
 }
 require(features.size===candidates.size,'MISSING_FEATURES');
 for(const r of receipts){require(exact(r,['id','at','response'])&&candidates.has(r.id)&&!saved.has(r.id)&&time(r.at)&&r.at>=candidates.get(r.id).at,'RECEIPT');saved.set(r.id,r);}
 for(const dir of journals){
  // Use only stopped/quiescent immutable snapshots under operator custody.
  const p=path.join(dir,'journal.jsonl'),status=journalStatus(dir);require(status.mode==='MOCK','MOCK_ONLY');
  const raw=fs.readFileSync(p),rows=raw.toString('utf8').trimEnd().split('\n').map(JSON.parse);
  const check=journalStatus(dir);require(JSON.stringify(status)===JSON.stringify(check)&&raw.equals(fs.readFileSync(p)),'JOURNAL_CHANGED');
  const policy=rows[0].policy,cost=INPUT*policy.inputNanoUsd+OUTPUT*policy.outputNanoUsd;let n=0;
  for(const row of rows.slice(1)){
   if(row.kind==='RESERVE'){
    const c=candidates.get(row.id);require(c&&!attempts.has(row.id)&&row.key===c.symbol+':'+c.at&&features.get(row.id).requestStatus==='SYNTHETIC_READY','RESERVATION_BINDING');
    attempts.set(row.id,{cost,result:null});n++;
   }else{const a=attempts.get(row.id);require(a&&!a.result,'RESULT_BINDING');a.result=row;}
  }
  require(n===status.attempts&&n*cost===status.reservedNanoUsd,'RESERVATION_TOTAL');
  if(status.stopped)blockers.push('JOURNAL_HOLD');
  audit.push({sha256:digest(raw),attempts:n,reservedNanoUsd:status.reservedNanoUsd,stopped:status.stopped,unresolved:status.unresolved});
 }
 for(const id of saved.keys())require(attempts.get(id)?.result?.result==='OK','ORPHAN_RECEIPT');
 const rows=[];
 for(const c of cohort){
  const a=attempts.get(c.id),receipt=saved.get(c.id);let verdict='HOLD',at=receipt?.at??c.at;
  if(a?.result?.result==='OK'){
   if(!receipt)blockers.push('MISSING_RECEIPT:'+c.id);
   else if(at-c.at>=15000)blockers.push('STALE_RECEIPT:'+c.id);
   else{
    const sol=new OfflineSol({transport:()=>receipt.response,clock:()=>at,maxCalls:1,maxReservedTokens:TOKENS});
    const r=await sol.evaluate(features.get(c.id).evidence);
    if(r.status!=='OFFLINE_DECISION'||r.candidateId!==c.id||r.usage.input!==a.result.input||r.usage.output!==a.result.output)blockers.push('INVALID_RECEIPT:'+c.id);
    else verdict=r.decision;
   }
  }
  rows.push({id:c.id,model:MODEL,decision:verdict,at,attempted:!!a,reserved_nano_usd:a?.cost??0});
 }
 return {bundle:{manifest_id:manifestId,rows},audit:{journals:audit,blockers,qualification:'HOLD_MOCK_OR_UNVERIFIED',qualified:false,ordersAuthorized:false}};
}
