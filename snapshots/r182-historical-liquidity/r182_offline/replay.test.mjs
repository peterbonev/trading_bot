import test from 'node:test';
import assert from 'node:assert/strict';
import {fixtureBars} from '../r180_technical/fixture.mjs';
import {SequencedMinutes,freeze,paths,portfolio,H,exitReason,cappedPlan} from './replay.mjs';
import {pairedMetrics,wilson} from './compare.mjs';
import {SYMBOLS} from '../r178_fxcm/core.mjs';
const T=Date.UTC(2025,0,1),D=86400000,C=T+32280*60000;
const tick=(seq,at,mid=1.1,receivedAt=at+10)=>({seq,at,receivedAt,brokerSeq:seq,bid:(mid-.000005).toFixed(9),ask:(mid+.000005).toFixed(9)});
const instrument=symbol=>({symbol,minQty:100,stepQty:100,maxQty:10000,usdPerPriceUnit:1,marginUsdPerQty:.04,roundTripFeeUsdPerQty:.000005});
const config=()=>({sources:Object.fromEntries(SYMBOLS.map(symbol=>[symbol,{source:'SYNTHETIC',symbol,start:T,end:T+120*D,sessions:[{start:T,end:C+H+2000}],calendarSha256:'a'.repeat(64),maxGapMs:2000,brokerSequenceMode:'CONTIGUOUS'}])),instruments:Object.fromEntries(SYMBOLS.map(s=>[s,instrument(s)])),account:{currency:'USD',equity:100,usableMargin:100},virtualEquity:100});
function* ticks(d=1,tail='flat'){
 let seq=0,last;
 for(const b of fixtureBars(d,32280)){for(let i=0;i<30;i++)yield tick(seq++,b.at-60000+i*2000,i===0?b.o:i===1?b.h:i===2?b.l:b.c);last=b;}
 yield tick(seq++,C,last.c);yield tick(seq++,C,last.c+d*.0000001);
 for(let x=2000;x<=H;x+=2000){let m=last.c;if(tail==='stop'&&x>=4000)m-=d*.0002;if(tail==='target'&&x>=4000)m+=d*.0002;if(tail==='veto'&&x===2000)m+=d*.00002;yield tick(seq++,C+x,m);}
}
const streams=(a='flat',b='flat',c='flat')=>({'EUR/USD':ticks(1,a),'GBP/USD':ticks(-1,b),'XAU/USD':ticks(1,c)});
const decisions=m=>({manifestId:m.id,rows:m.candidates.map(c=>({id:c.id,at:c.receivedAt+500,verdict:'APPROVE',reservedNanoUsd:40960000}))});
test('same-ms order contributes to high, low and close; next minute is excluded',()=>{let b=new SequencedMinutes(),seq=0;for(let i=0;i<30;i++){b.push(tick(seq++,T+i*2000,1.1));if(i===29){b.push(tick(seq++,T+i*2000,1.2));b.push(tick(seq++,T+i*2000,1.05));}}const bar=b.push(tick(seq,T+60000,1.4));assert.equal(bar.at,T+60000);assert.ok(Math.abs(bar.o-1.1)<1e-12);assert.ok(Math.abs(bar.h-1.2)<1e-12);assert.ok(Math.abs(bar.l-1.05)<1e-12);assert.ok(Math.abs(bar.c-1.05)<1e-12);});
test('gapped, cross-session and unclosed minutes do not emit',()=>{for(const session of [0,1]){let b=new SequencedMinutes();b.push(tick(0,T));b.push(tick(1,T+58000));assert.equal(b.push(tick(2,T+60000),session),null);}let b=new SequencedMinutes();for(let i=0;i<30;i++)b.push(tick(i,T+i*2000));assert.equal(b.push(tick(30,T+60000),1),null);});
test('sequence reversal and duplicate ordinal latch stop',()=>{let b=new SequencedMinutes();b.push(tick(0,T));assert.throws(()=>b.push(tick(0,T)),/SEQUENCE/);assert.throws(()=>b.push(tick(1,T)),/STOPPED/);});
test('broker-labeled sources cannot enter synthetic replay',()=>{const c=config();c.sources['EUR/USD'].source='ICM_DEMO_CLAIMED';assert.throws(()=>freeze(c,{}),/SYNTHETIC_ONLY/);});
test('full causal three-symbol fixture with ordered paths, latency, shared margin and stop',()=>{
 const m=freeze(config(),streams('stop','target','veto'));assert.equal(m.candidates.length,3);assert.deepEqual(m.candidates.map(c=>c.plan.direction),[1,-1,1]);assert.ok(m.candidates.every(c=>c.at===C&&c.receivedAt===C+10));assert.ok(Object.values(m.audits).every(a=>a.sameMillisecond===1&&a.gapCount===0));
 const p=paths(m,streams('stop','target','veto'));assert.equal(p.rows.length,3);for(const r of p.rows){assert.equal(r.quotes.length,452);assert.equal(r.quotes[0].at,r.quotes[1].at);assert.equal(r.quotes[1].seq,r.quotes[0].seq+1);assert.equal(r.quotes.at(-1).at,C+H);}
 const r=portfolio(m,streams('stop','target','veto'),decisions(m));console.log('RESULT',JSON.stringify(r));assert.equal(r.status,'HOLD');assert.equal(r.ordersAuthorized,false);assert.equal(r.reservedInferenceUsd,.12288);assert.equal(r.openPositions.length,0);assert.ok(r.peakMargin<=25&&r.peakRisk<=.25);assert.ok(r.logs.some(x=>x.type==='ENTRY'));assert.ok(r.logs.some(x=>x.type==='VETO'&&x.reason==='PORTFOLIO_RISK_OR_MARGIN'));assert.ok(r.logs.some(x=>x.type==='VETO'&&x.reason==='DRIFT_OR_SPREAD'));assert.ok(r.logs.some(x=>x.type==='EXIT'&&x.reason==='STOP'));for(const x of r.logs.filter(x=>x.type==='ENTRY'))assert.ok(x.at>C+510);
 const mock=decisions(m);mock.rows[0].verdict='REJECT';const second=portfolio(m,streams('stop','target','veto'),mock);assert.ok(second.logs.some(x=>x.type==='EXIT'&&x.symbol==='GBP/USD'&&x.reason==='TARGET'));assert.ok(second.logs.some(x=>x.type==='VETO'&&x.reason==='DRIFT_OR_SPREAD'));const metric=pairedMetrics(m,p,r,second);assert.equal(metric.total.candidates,3);assert.equal(metric.total.entered,1);assert.equal(metric.total.enteredDirectionalAccuracy,1);assert.ok(metric.blockers.includes('WILSON'));assert.equal(metric.qualified,false);console.log('SECOND',JSON.stringify(second));console.log('METRICS',JSON.stringify(metric));
 const tampered=structuredClone(m);tampered.candidates[0].plan.qty*=2;assert.throws(()=>portfolio(tampered,{},decisions(m)),/MANIFEST/);assert.throws(()=>portfolio(m,{}, {manifestId:m.id,rows:[]}),/DECISION_COVERAGE/);
});

test('M1 adverse band protection uses completed bars in both directions, with stop priority',()=>{const t={at:T},long={symbol:'EUR/USD',direction:1,entry:1.1,stop:1,target:1.3,qty:100,feeUsd:0,usdPerPriceUnit:1,horizon:T+H},q={symbol:'EUR/USD',at:T,bid:1.09,ask:1.091},x={session:0,bar:{},m1:{complete:true,close:1.09,bbLower:1.1,bbUpper:1.2}};assert.equal(exitReason(long,q,t,x,false,false),'M1_ADVERSE_BAND');assert.equal(exitReason({...long,direction:-1,stop:1.3,target:1},q,t,{...x,m1:{...x.m1,close:1.21}},false,false),'M1_ADVERSE_BAND');assert.equal(exitReason(long,q,t,{...x,bar:null},false,false),null);assert.equal(exitReason(long,{...q,bid:.99},t,x,false,false),'STOP');assert.equal(exitReason(long,q,t,{...x,m1:null},false,false),'M1_UNAVAILABLE');assert.equal(exitReason(long,q,t,x,true,false),'DATA_GAP');assert.equal(exitReason(long,q,{at:T+H},{...x,bar:null},false,false),'HORIZON');});
test('Wilson confidence gate does not promote a single success',()=>{assert.equal(wilson(0,0),0);assert.ok(wilson(1,1)<.85);assert.ok(wilson(100,100)>.85);});

test('deterministic baseline is independent of mock decisions and charges zero inference cost',()=>{const make=()=>Object.fromEntries(SYMBOLS.map(s=>[s,[tick(0,T),tick(1,T+2000)]]));const m=freeze(config(),make());const r=portfolio(m,make(),null,{baseline:true});assert.equal(r.arm,'DETERMINISTIC');assert.equal(r.reservedInferenceUsd,0);assert.equal(r.qualified,false);assert.throws(()=>portfolio(m,make(),{manifestId:m.id,rows:[]},{baseline:true}),/BASELINE_NO_DECISIONS/);});
