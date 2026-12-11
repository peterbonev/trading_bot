import test from 'node:test';
import assert from 'node:assert/strict';
import {LatestQuoteCoordinator} from './coordinator.mjs';
import {QUOTE_POLICY,quoteGuard} from './quote_guard.mjs';
import {fixtureBars,fixtureCandidate} from '../r180_technical/fixture.mjs';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import http from 'node:http';
import {initializeJournal,journalStatus,makeTransport,TOKENS} from '../r182_inference/transport.mjs';
import {MODEL} from '../r182_sol/sol_boundary.mjs';
const fixtures=new Map([1,-1].map(d=>[d,fixtureCandidate(d)]));
const T=fixtures.get(1).evidence.at;
function reply(body,decision='APPROVE',reason='CONFLUENCE'){
 const {candidateId}=JSON.parse(body.input);
 return {model:MODEL,status:'completed',output:[{type:'message',role:'assistant',status:'completed',content:[{type:'output_text',text:JSON.stringify({candidateId,decision,reason})}]}],usage:{input_tokens:400,output_tokens:100,total_tokens:500}};
}
function prepare(d=1,options={}){
 const f=fixtures.get(d);let now=Date.UTC(2025,0,1),calls=0,release,body;
 const {transport,...config}=options;
 const c=new LatestQuoteCoordinator({clock:()=>now,maxCalls:3,maxReservedTokens:30720,...config,transport:(b,signal)=>{calls++;body=b;if(transport)return transport(b,signal);return new Promise(r=>{release=(decision='APPROVE',reason='CONFLUENCE')=>r(reply(b,decision,reason));});}});
 let last;for(const b of fixtureBars(d,32280)){now=b.at;last=b;assert.equal(c.pushBar(b),true);}
 assert.equal(now,T);
 const q=(delta=0,dt=0,extra={})=>{now+=dt;return c.pushQuote({...f.quote,bid:f.quote.bid+delta,ask:f.quote.ask+delta,at:now,...extra});};
 return {c,f,q,last,calls:()=>calls,body:()=>body,now:()=>now,advance:n=>{now+=n;},release:(...a)=>release(...a)};
}
async function start(x){assert.equal(x.q(),true);const pending=x.c.evaluate();await Promise.resolve();assert.equal(x.calls(),1);return {pending};}
const assertHold=(r,reason)=>{assert.equal(r.status,'HOLD');assert.equal(r.reason,reason);assert.equal(r.qualified,false);assert.equal(r.ordersAuthorized,false);assert.equal(r.plan,undefined);};
for(const d of [1,-1])test('100 streamed ticks, '+d+' latest executable price, same stop/target, no new risk',async()=>{
 const x=prepare(d),{pending}=await start(x);
 for(let i=1;i<=100;i++)assert.equal(x.q(d*(i%2?1e-6:2e-6),20),true);
 x.release();const r=await pending;assert.equal(r.status,'HYPOTHETICAL_PLAN');assert.equal(r.quoteAt,T+2000);assert.equal(r.revalidatedTicks,100);assert.equal(r.plan.entry,(d===1?x.f.quote.ask:x.f.quote.bid)+d*2e-6);assert.equal(r.plan.stop,x.f.plan.stop);assert.equal(r.plan.target,x.f.plan.target);assert.ok(r.plan.qty<600);assert.ok(r.plan.riskUsd<=.054438746323);assert.ok(r.plan.marginUsd<=24);assert.equal(r.ordersAuthorized,false);assert.equal(r.qualified,false);assert.equal(x.calls(),1);
});
test('better price does not increase quantity, margin or risk',async()=>{
 const x=prepare(),{pending}=await start(x);x.q(-2e-6,500);x.release();const r=await pending;assert.equal(r.status,'HYPOTHETICAL_PLAN');assert.equal(r.plan.qty,600);assert.ok(r.plan.riskUsd<.054438746323);assert.equal(r.plan.marginUsd,24);
});
test('fixed original envelope rejects cumulative drift even when increments are small',async()=>{
 const x=prepare(),{pending}=await start(x);for(let i=1;i<=10;i++)x.q(-i*1e-6,100);x.release();const r=await pending;assert.equal(r.status,'HOLD');assert.match(r.reason,/^QUOTE_/);assert.equal(x.calls(),1);
 const y=prepare(),{pending:p}=await start(y);y.q(-10e-6,10);y.release();assertHold(await p,'QUOTE_DRIFT');
});
test('spread spike remains a veto after recovery',async()=>{
 const x=prepare(),{pending}=await start(x);x.q(0,100,{ask:x.f.quote.ask+6e-6});x.q(0,100);x.release();assertHold(await pending,'QUOTE_SPREAD');
});
test('adverse transient movement remains a veto after recovery',async()=>{
 const x=prepare(),{pending}=await start(x);x.q(-10e-6,100);x.q(0,100);x.release();assertHold(await pending,'QUOTE_DRIFT');
});
test('M1 band crossing inside drift budget is rejected',async()=>{
 const x=prepare(),{pending}=await start(x);x.q(5e-6,100);x.release();assertHold(await pending,'QUOTE_BAND_M1');
});
test('losing original Fibonacci tier inside drift budget is rejected',async()=>{
 const x=prepare(),{pending}=await start(x);x.q(-4e-6,100);x.release();assertHold(await pending,'QUOTE_FIBONACCI_M15');
});
test('stale final quote and discontinuity each block a decision',async()=>{
 const a=prepare(),{pending}=await start(a);a.advance(2001);a.release();assertHold(await pending,'QUOTE_FRESHNESS');
 const b=prepare(),{pending:p}=await start(b);b.q(0,2001);b.release();assertHold(await p,'QUOTE_GAP');
});
test('new completed candle, invalid quote or kill switch invalidates advice',async()=>{
 for(const change of [x=>{x.advance(60000);assert.equal(x.c.pushBar({...x.last,at:T+60000}),true);},x=>{assert.equal(x.q(0,1,{bid:2,ask:1}),false);},x=>x.c.stop()]){const x=prepare(),{pending}=await start(x);change(x);x.release();assertHold(await pending,'EVIDENCE_CHANGED_OR_EXPIRED');}
});
test('candidate expiry persists despite fresh continuous quotes',async()=>{
 const x=prepare(),{pending}=await start(x);for(let i=0;i<15;i++)x.q(0,1000);x.release();assertHold(await pending,'EVIDENCE_CHANGED_OR_EXPIRED');
});
test('initial stale quote or zero spread spends nothing',async()=>{
 const x=prepare();x.q();x.advance(2001);assertHold(await x.c.evaluate(),'QUOTE_STALE_OR_MISSING');assert.equal(x.calls(),0);
 const y=prepare();y.q(0,0,{bid:y.f.evidence.price,ask:y.f.evidence.price});assertHold(await y.c.evaluate(),'QUOTE_SPREAD');assert.equal(y.calls(),0);
});
test('REJECT is final and REDUCE preserves independent risk caps',async()=>{
 const a=prepare(),{pending}=await start(a);a.q(1e-6,10);a.release('REJECT','CONTRADICTION');assertHold(await pending,'SOL_REJECT');
 const b=prepare(),{pending:p}=await start(b);b.q(1e-6,10);b.release('REDUCE','UNCERTAIN');const r=await p;assert.equal(r.status,'HYPOTHETICAL_PLAN');assert.ok(r.plan.riskUsd<=.125);assert.ok(r.plan.qty<=600);assert.equal(r.ordersAuthorized,false);
});
test('minimum size cannot be bypassed if new price would exceed original risk',async()=>{
 const x=prepare(1,{virtualEquity:16,usableMargin:100}),{pending}=await start(x);x.q(1e-6,10);x.release();assertHold(await pending,'POST_RISK_MINIMUM_SIZE_OR_MARGIN');
});
test('no caller evidence, duplicate paid attempt or concurrent evaluation',async()=>{
 const x=prepare();assertHold(await x.c.evaluate({direction:-1}),'CALLER_EVIDENCE_DENIED');const {pending}=await start(x);assertHold(await x.c.evaluate(),'COORDINATOR_STOPPED_OR_BUSY');x.q(1e-6,50);x.release();assert.equal((await pending).status,'HYPOTHETICAL_PLAN');assertHold(await x.c.evaluate(),'DUPLICATE');assert.equal(x.calls(),1);
});
test('boundary conditions and immutable policy',()=>{
 assert.throws(()=>{QUOTE_POLICY.maxAgeMs=100000;},TypeError);
 const f=fixtures.get(1),base={e:f.evidence,p:f.proposed,original:f.quote,anchor:f.plan,previous:f.quote,latest:f.quote};
 assert.equal(quoteGuard({...base,now:T+2000}).ok,true);assert.equal(quoteGuard({...base,now:T+2001}).reason,'QUOTE_FRESHNESS');
 assert.equal(quoteGuard({...base,latest:{...f.quote,at:T+2001},now:T+2001}).reason,'QUOTE_GAP');
});

for(const veto of [false,true])test('durable mock HTTP reservation survives '+(veto?'quote veto':'latest quote admission'),async t=>{
 const root=fs.mkdtempSync(path.join(os.tmpdir(),'r182f-'));t.after(()=>fs.rmSync(root,{recursive:true,force:true}));
 const dir=path.join(root,'state');initializeJournal(dir,{mode:'MOCK',model:MODEL,maxCalls:1,maxTokens:TOKENS,maxNanoUsd:40960000,inputNanoUsd:2500,outputNanoUsd:10000,expiresAt:Date.now()+60000});
 let arrived,release,count=0;const received=new Promise(r=>arrived=r);
 const srv=http.createServer(async(req,res)=>{count++;let raw='';for await(const chunk of req)raw+=chunk;const b=JSON.parse(raw);release=()=>{res.writeHead(200,{'Content-Type':'application/json'});res.end(JSON.stringify(reply(b)));};arrived();});
 await new Promise(r=>srv.listen(0,'127.0.0.1',r));t.after(()=>new Promise(r=>{srv.closeAllConnections();srv.close(r);}));
 let x;const transport=makeTransport({dir,mode:'MOCK',port:srv.address().port,clock:()=>x.now()});x=prepare(1,{transport});x.q();const p=x.c.evaluate();
 await Promise.race([received,p.then(()=>{throw Error('NO_POST');})]);assert.equal(journalStatus(dir).unresolved,true);assert.equal(journalStatus(dir).reservedNanoUsd,40960000);
 x.q(veto?10e-6:1e-6,500);if(veto)x.q(0,100);release();const r=await p;
 if(veto)assertHold(r,'QUOTE_DRIFT');else{assert.equal(r.status,'HYPOTHETICAL_PLAN');assert.equal(r.quoteAt,T+500);assert.equal(r.plan.qty,500);}
 assert.equal(count,1);const j=journalStatus(dir);assert.equal(j.attempts,1);assert.equal(j.reservedNanoUsd,40960000);assert.equal(j.unresolved,false);assert.equal(j.estimatedReportedNanoUsd,2000000);assertHold(await x.c.evaluate(),'DUPLICATE');assert.equal(count,1);
});
