import test from 'node:test';
import assert from 'node:assert/strict';
import {MODEL,requestFor,OfflineSol} from './sol_boundary.mjs';
const T=Date.UTC(2025,0,1),RESERVE=10240;
function candidate(d=1,t=T){
 const frames=Object.fromEntries(Object.entries({M5:300000,M15:900000,H1:3600000,H4:14400000}).map(([f,step])=>[f,{at:Math.floor(t/step)*step,regime:d,macd:d*.01,roc:d*.1,rsi:50,adx:25,di:d,momentum:d*.001,R_stage:d===1?2:0,S_stage:d===-1?2:0,bbLower:1,bbUpper:1.2}]));
 return {source:'SYNTHETIC',symbol:'EUR/USD',asOf:t,direction:d,price:1.1,frames,m1:{at:t,close:1.1,bbLower:1.09,bbUpper:1.11}};
}
function reply(body,decision='APPROVE',reason='CONFLUENCE'){
 const {candidateId}=JSON.parse(body.input);
 return {status:'completed',model:MODEL,output:[{type:'reasoning',summary:[]},{type:'message',role:'assistant',status:'completed',content:[{type:'output_text',text:JSON.stringify({candidateId,decision,reason})}]}],usage:{input_tokens:400,output_tokens:100,total_tokens:500,output_tokens_details:{reasoning_tokens:60}}};
}
const opts={clock:()=>T,maxCalls:3,maxReservedTokens:3*RESERVE};
const fresh=(transport,extra={})=>new OfflineSol({...opts,transport,...extra});
test('canonical schema binding, no tools or secrets, bounded output',()=>{
 const r=requestFor(candidate(),T);assert.equal(r.body.model,MODEL);assert.equal(r.body.store,false);assert.equal(r.body.max_output_tokens,2048);assert.equal(r.body.tools,undefined);assert.equal(r.body.text.format.strict,true);assert.equal(r.body.text.format.schema.additionalProperties,false);assert.deepEqual(r.body.text.format.schema.properties.candidateId.enum,[r.candidateId]);assert.equal(r.candidateId,requestFor(candidate(),T).candidateId);
});
test('both directional paths return only unqualified offline decisions',async()=>{
 for(const d of [1,-1])for(const [decision,reason] of [['APPROVE','CONFLUENCE'],['REDUCE','UNCERTAIN'],['REJECT','CONTRADICTION']]){
  const s=fresh(b=>reply(b,decision,reason));const r=await s.evaluate(candidate(d));assert.equal(r.status,'OFFLINE_DECISION');assert.equal(r.decision,decision);assert.equal(r.qualified,false);assert.equal(r.ordersAuthorized,false);assert.equal(r.usage.total,500);assert.equal(s.status().reservedTokens,RESERVE);
 }
});
test('invalid evidence never invokes transport',async()=>{
 const s=fresh(()=>assert.fail('transport called'));
 for(const c of [{...candidate(),source:'BROKER'},{...candidate(),secret:'x'},{...candidate(),asOf:T-900000},{...candidate(),asOf:T+900000},{...candidate(),price:NaN},{...candidate(),frames:{...candidate().frames,H4:null}},{...candidate(),m1:{...candidate().m1,bbUpper:1.1}},{...candidate(),frames:{...candidate().frames,M15:{...candidate().frames.M15,R_stage:1}}},{...candidate(),frames:{...candidate().frames,H1:{...candidate().frames.H1,macd:-1}}},{...candidate(),frames:{...candidate().frames,M5:{...candidate().frames.M5,at:T-300000}}}])assert.equal((await s.evaluate(c)).reason,'INVALID_CANDIDATE');
 assert.equal(s.status().attempts,0);
});
test('default zero budget and insufficient reservation block calls',async()=>{
 for(const s of [new OfflineSol({clock:()=>T,transport:()=>assert.fail()}),fresh(()=>assert.fail(),{maxReservedTokens:RESERVE-1})])assert.equal((await s.evaluate(candidate())).reason,'BUDGET');
});
test('same instrument and close cannot retry with modified evidence',async()=>{
 const s=fresh(b=>reply(b));assert.equal((await s.evaluate(candidate())).status,'OFFLINE_DECISION');assert.equal((await s.evaluate(candidate(-1))).reason,'DUPLICATE');assert.equal(s.status().attempts,1);
});
test('distinct candidates exhaust reservation without refund',async()=>{
 const s=fresh(b=>reply(b),{maxCalls:3,maxReservedTokens:2*RESERVE});for(const symbol of ['EUR/USD','GBP/USD'])assert.equal((await s.evaluate({...candidate(),symbol})).status,'OFFLINE_DECISION');assert.equal((await s.evaluate({...candidate(),symbol:'XAU/USD'})).reason,'BUDGET');assert.equal(s.status().reservedTokens,2*RESERVE);
});
test('simultaneous attempts blocked while one decision in flight',async()=>{
 let release;const s=fresh(b=>new Promise(r=>{release=()=>r(reply(b));}));const p=s.evaluate(candidate());await Promise.resolve();assert.equal((await s.evaluate({...candidate(),symbol:'GBP/USD'})).reason,'STOPPED_OR_BUSY');release();assert.equal((await p).status,'OFFLINE_DECISION');assert.equal(s.status().attempts,1);
});
test('reject malformed, mismatched, refused or contradictory outputs and latch HOLD',async()=>{
 const mutations=[r=>{r.model='other';},r=>{r.status='incomplete';},r=>{r.output[1].content=[{type:'refusal',refusal:'no'}];},r=>{r.output.push({type:'function_call'});},r=>{r.output[1].content[0].text='{}';},r=>{r.output[1].content[0].text=r.output[1].content[0].text.replace('CONFLUENCE','UNCERTAIN');},r=>{const x=JSON.parse(r.output[1].content[0].text);x.candidateId='wrong';r.output[1].content[0].text=JSON.stringify(x);},r=>{r.output[1].content[0].text=r.output[1].content[0].text.replace('"decision":','"decision":"REJECT","decision":');},r=>{const x=JSON.parse(r.output[1].content[0].text);x.qty=1;r.output[1].content[0].text=JSON.stringify(x);},r=>{r.output.push(r.output[1]);}];
 for(const mutate of mutations){const s=fresh(b=>{const r=reply(b);mutate(r);return r;});assert.equal((await s.evaluate(candidate())).reason,'TRANSPORT_OR_RESPONSE');assert.equal(s.status().stopped,true);assert.equal((await s.evaluate({...candidate(),symbol:'GBP/USD'})).reason,'STOPPED_OR_BUSY');assert.equal(s.status().reservedTokens,RESERVE);}
});
test('usage overflow, invalid totals and reasoning accounting fail closed',async()=>{
 for(const u of [{input_tokens:8193,output_tokens:100,total_tokens:8293},{input_tokens:1,output_tokens:2049,total_tokens:2050},{input_tokens:1,output_tokens:2,total_tokens:4},{input_tokens:1,output_tokens:2,total_tokens:3,output_tokens_details:{reasoning_tokens:3}},null]){const s=fresh(b=>({...reply(b),usage:u}));assert.equal((await s.evaluate(candidate())).reason,'TRANSPORT_OR_RESPONSE');assert.equal(s.status().stopped,true);}
});
test('transport exception and timeout reserve full amount, no retry',async()=>{
 let aborted=false;for(const t of [()=>{throw Error('network');},(b,signal)=>new Promise(()=>signal.addEventListener('abort',()=>{aborted=true;}))]){const s=fresh(t,{timeoutMs:10});assert.equal((await s.evaluate(candidate())).reason,'TRANSPORT_OR_RESPONSE');assert.equal(s.status().reservedTokens,RESERVE);assert.equal(s.status().stopped,true);}assert.equal(aborted,true);
});
test('late decisions, clock rollback and caller mutation cannot change original expiry',async()=>{
 for(const later of [T+15000,T-1]){let now=T;const c=candidate();const s=fresh(b=>{now=later;c.asOf=later;return reply(b);},{clock:()=>now});assert.equal((await s.evaluate(c)).reason,'EXPIRED');assert.equal(s.status().attempts,1);}
});
test('configuration rejects unreasonable limits and mutable settings',()=>{
 for(const extra of [{maxCalls:101},{maxCalls:-1},{inputReserve:0},{timeoutMs:10001},{transport:null}])assert.throws(()=>fresh(b=>reply(b),extra),/CONFIG/);const s=fresh(b=>reply(b));assert.throws(()=>{s.maxCalls=99;},TypeError);
});
test('request schema cannot mutate global decision or reason allowlists',()=>{
 const r=requestFor(candidate(),T);assert.throws(()=>r.body.text.format.schema.properties.decision.enum.push('EXECUTE'),TypeError);assert.throws(()=>r.body.text.format.schema.properties.reason.enum.push('OVERRIDE'),TypeError);
});
