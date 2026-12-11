import test from 'node:test';
import assert from 'node:assert/strict';
import {SyntheticCoordinator} from './coordinator.mjs';
import {fixtureBars,fixtureCandidate} from '../r180_technical/fixture.mjs';
import {MODEL} from '../r182_sol/sol_boundary.mjs';
const LONG=fixtureCandidate(1),SHORT=fixtureCandidate(-1),T=LONG.evidence.at,RESERVE=10240;
function reply(body,decision='APPROVE',reason='CONFLUENCE'){
 const {candidateId}=JSON.parse(body.input);
 return {model:MODEL,status:'completed',output:[{type:'message',role:'assistant',status:'completed',content:[{type:'output_text',text:JSON.stringify({candidateId,decision,reason})}]}],usage:{input_tokens:400,output_tokens:100,total_tokens:500}};
}
function run(d=1,extra={},limit=32280,skip=-1){
 let now=Date.UTC(2025,0,1),calls=0,last,request;
 const {transport=(body)=>reply(body),...options}=extra;
 const c=new SyntheticCoordinator({clock:()=>now,maxCalls:3,maxReservedTokens:3*RESERVE,...options,transport:(body,signal)=>{calls++;request=body;return transport(body,signal);}});
 let i=0;
 for(const b of fixtureBars(d,limit)){i++;now=b.at;last=b;if(i!==skip)assert.equal(c.pushBar(b),true);}
 return {c,now:()=>now,advance:n=>{now+=n;},calls:()=>calls,request:()=>request,last};
}
function prepare(d=1,extra={},limit=32280,skip=-1){return run(d,{transport:b=>reply(b),...extra},limit,skip);}
function quote(x,d=1,patch={}){const f=d===1?LONG:SHORT;return x.c.pushQuote({...f.quote,...patch});}
for(const d of [1,-1])test('calculated R180 '+d+' -> bound Sol -> hypothetical risk plan',async()=>{
 const x=prepare(d);assert.equal(x.now(),T);assert.equal(quote(x,d),true);const r=await x.c.evaluate();assert.equal(r.status,'HYPOTHETICAL_PLAN');assert.equal(r.plan.direction,d);assert.equal(r.plan.qty,600);assert.ok(r.plan.riskUsd<=.25);assert.ok(r.plan.marginUsd<=25);assert.equal(r.ordersAuthorized,false);assert.equal(r.qualified,false);assert.equal(r.plan.admitted,undefined);const input=JSON.parse(x.request().input);assert.equal(input.direction,d);assert.equal(input.asOf,T);assert.equal(input.price,(d===1?LONG:SHORT).evidence.price);assert.equal(input.frames.H4.R_stage,d===1?1:0);assert.equal(input.frames.H4.S_stage,d===-1?1:0);assert.equal(input.candidateId,r.candidateId);assert.equal(x.calls(),1);assert.equal(x.c.status().reservedTokens,RESERVE);
});
test('no caller-supplied features, directions or plans',async()=>{const x=prepare();quote(x);assert.equal((await x.c.evaluate({direction:-1})).reason,'CALLER_EVIDENCE_DENIED');assert.equal(x.calls(),0);});
test('warmup and incomplete H1 bucket block before inference',async()=>{
 const a=prepare(1,{},15);assert.match((await a.c.evaluate()).reason,/WARMUP/);assert.equal(a.calls(),0);
 const b=prepare(1,{},32280,32279);assert.match((await b.c.evaluate()).reason,/WARMUP_OR_GAP/);assert.equal(b.calls(),0);
});
test('incomplete, malformed and future candles stop the coordinator',async()=>{for(const patch of [{complete:false},{h:0},{at:T+60000},{regime:1}]){const x=prepare(1,{},0);assert.equal(x.c.pushBar({at:T,o:1,h:1,l:1,c:1,complete:true,...patch}),false);assert.equal((await x.c.evaluate()).reason,'COORDINATOR_STOPPED_OR_BUSY');assert.equal(x.calls(),0);}});
test('missing, old and crossed quotes block before inference',async()=>{
 const a=prepare();assert.equal((await a.c.evaluate()).reason,'QUOTE_STALE_OR_MISSING');assert.equal(quote(a,1,{at:T-1}),true);assert.equal((await a.c.evaluate()).reason,'QUOTE_STALE_OR_MISSING');assert.equal(a.calls(),0);
 const b=prepare();assert.equal(quote(b,1,{bid:2,ask:1}),false);assert.equal((await b.c.evaluate()).reason,'COORDINATOR_STOPPED_OR_BUSY');assert.equal(b.calls(),0);
});
test('geometry and insufficient margin reject before inference',async()=>{
 const a=prepare();quote(a,1,{bid:2,ask:2.00001});assert.equal((await a.c.evaluate()).reason,'GEOMETRY');assert.equal(a.calls(),0);
 const b=prepare(1,{usableMargin:1});quote(b);assert.equal((await b.c.evaluate()).reason,'PRE_RISK_MINIMUM_SIZE_OR_MARGIN');assert.equal(b.calls(),0);
});
test('REDUCE never increases size; REJECT cannot authorize',async()=>{
 const a=prepare(1,{transport:b=>reply(b,'REDUCE','UNCERTAIN')});quote(a);const r=await a.c.evaluate();assert.equal(r.status,'HYPOTHETICAL_PLAN');assert.ok(r.plan.riskUsd<=.125);assert.ok(r.plan.qty<=600);
 const b=prepare(1,{transport:b=>reply(b,'REJECT','CONTRADICTION')});quote(b);assert.equal((await b.c.evaluate()).reason,'SOL_REJECT');assert.equal(b.calls(),1);
});
test('minimum-size rejection cannot be bypassed by requesting REDUCE',async()=>{
 const a=prepare(1,{virtualEquity:5,usableMargin:100,transport:b=>reply(b,'REDUCE','UNCERTAIN')});quote(a); // Margin cap is below one lot step, so pre-gate rejects.
 assert.equal((await a.c.evaluate()).reason,'PRE_RISK_MINIMUM_SIZE_OR_MARGIN');assert.equal(a.calls(),0);
});
test('duplicate and zero budget do not call model',async()=>{
 const a=prepare();quote(a);assert.equal((await a.c.evaluate()).status,'HYPOTHETICAL_PLAN');assert.equal((await a.c.evaluate()).reason,'DUPLICATE');assert.equal(a.calls(),1);
 const b=prepare(1,{maxCalls:0,maxReservedTokens:0});quote(b);assert.equal((await b.c.evaluate()).reason,'BUDGET');assert.equal(b.calls(),0);
});
test('late decision, new quote and kill-switch invalidate in-flight advice',async()=>{
 for(const mutate of [x=>x.advance(15000),x=>{x.advance(1);assert.equal(quote(x,1,{at:T+1}),true);},x=>{x.advance(60000);assert.equal(x.c.pushBar({...x.last,at:T+60000}),true);},x=>x.c.stop()]){
  let release;const x=prepare(1,{transport:b=>new Promise(r=>{release=()=>r(reply(b));})});quote(x);const pending=x.c.evaluate();await Promise.resolve();assert.equal(typeof release,'function');mutate(x);release();assert.equal((await pending).reason,'EVIDENCE_CHANGED_OR_EXPIRED');assert.equal(x.calls(),1);
 }
});
test('concurrent evaluation blocks; invalid model response latches boundary',async()=>{
 let release;const x=prepare(1,{transport:b=>new Promise(r=>{release=()=>r({...reply(b),model:'other'});})});quote(x);const pending=x.c.evaluate();await Promise.resolve();assert.equal((await x.c.evaluate()).reason,'COORDINATOR_STOPPED_OR_BUSY');release();assert.equal((await pending).reason,'TRANSPORT_OR_RESPONSE');assert.equal(x.c.status().stopped,true);assert.equal(x.calls(),1);
});
test('clock rollback cannot admit, and expired evidence cannot spend',async()=>{
 const a=prepare();quote(a);a.advance(15000);assert.equal((await a.c.evaluate()).reason,'EVIDENCE_STALE_OR_MISSING');assert.equal(a.calls(),0);
 const b=prepare();quote(b);b.advance(-1);assert.equal((await b.c.evaluate()).reason,'COORDINATOR_ERROR');assert.equal(b.calls(),0);
});
test('caller quote mutation cannot alter geometry; duplicate candle stops ingestion',async()=>{
 const x=prepare();const q={...LONG.quote};assert.equal(x.c.pushQuote(q),true);q.bid=10;q.ask=10;const r=await x.c.evaluate();assert.equal(r.status,'HYPOTHETICAL_PLAN');assert.equal(r.plan.entry,LONG.quote.ask);
 const a=prepare(1,{},0);a.advance(60000);const bar={at:a.now(),o:1,h:1.1,l:.9,c:1,complete:true};assert.equal(a.c.pushBar(bar),true);bar.at+=60000;bar.c=0;assert.equal(a.c.status().coordinatorStopped,false);assert.equal(a.c.pushBar({at:a.now(),o:1,h:1.1,l:.9,c:1,complete:true}),false);
});
