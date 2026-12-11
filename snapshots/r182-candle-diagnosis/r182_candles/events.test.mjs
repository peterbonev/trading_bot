import test from 'node:test';
import assert from 'node:assert/strict';
import {createHash} from 'node:crypto';
import {CandleEvents,EventEvidenceBook} from './events.mjs';
import {EvidenceBook,M} from '../r180_technical/indicators.mjs';
import {scanEvents} from './scan.mjs';
const T=Date.UTC(2025,0,1),D=86400000;
// o,c,l,h; positive prices, mirrored about 200 for bearish counterparts.
const bar=(v,i,step=M)=>({at:T+(i+1)*step,o:v[0],c:v[1],l:v[2],h:v[3],complete:true});
const mirror=v=>[200-v[0],200-v[1],200-v[3],200-v[2]];
const cases=[
 ['HAMMER_CONFIRMED','SHOOTING_STAR_CONFIRMED',[[105,106,100,106.4],[106,108,105,109]]],
 ['BULLISH_ENGULFING','BEARISH_ENGULFING',[[110,100,99,111],[99,112,98,113]]],
 ['BULLISH_HARAMI','BEARISH_HARAMI',[[110,100,99,111],[102,104,101,105]]],
 ['BULLISH_HARAMI_CROSS','BEARISH_HARAMI_CROSS',[[110,100,99,111],[103,103,102,104]]],
 ['PIERCING_FX','DARK_CLOUD_COVER_FX',[[110,100,99,111],[100,107,99,108]]],
 ['TWEEZER_BOTTOM','TWEEZER_TOP',[[110,100,99,111],[101,106,99,107]]],
 ['MORNING_STAR_FX','EVENING_STAR_FX',[[110,100,99,111],[99,100,98,101],[100,108,99,109]]],
 ['MORNING_DOJI_STAR_FX','EVENING_DOJI_STAR_FX',[[110,100,99,111],[99,99,98,100],[100,108,99,109]]],
 ['THREE_INSIDE_UP','THREE_INSIDE_DOWN',[[110,100,99,111],[102,104,101,105],[104,112,103,113]]],
 ['THREE_OUTSIDE_UP','THREE_OUTSIDE_DOWN',[[110,100,99,111],[99,112,98,113],[112,115,111,116]]],
 ['THREE_WHITE_SOLDIERS','THREE_BLACK_CROWS',[[100,106,99,107],[104,110,103,111],[108,114,107,115]]],
 ['INSIDE_BREAKOUT_UP','INSIDE_BREAKOUT_DOWN',[[100,108,99,110],[103,105,102,106],[105,112,104,113]]],
 ['THREE_LINE_STRIKE_UP','THREE_LINE_STRIKE_DOWN',[[115,110,109,116],[111,105,104,112],[106,100,99,107],[99,117,98,118]]],
 ['MORNING_STAR_CONFIRMED_FX','EVENING_STAR_CONFIRMED_FX',[[110,100,99,111],[99,100,98,101],[100,108,99,109],[108,113,107,114]]],
 ['COMPRESSION_BREAKOUT_UP','COMPRESSION_BREAKOUT_DOWN',[[100,108,98,112],[103,106,101,109],[104,105,102,108],[105,114,104,115]]]
];
for(const [up,down,vs] of cases)for(const d of [1,-1])test(d===1?up:down,()=>{const name=d===1?up:down,stream=new CandleEvents('EUR/USD','M1');const data=d===1?vs:vs.map(mirror);let found;for(const [i,v] of data.entries()){const out=stream.push(bar(v,i));if(i<data.length-1)assert.ok(!out.some(e=>e.pattern===name));else found=out.find(e=>e.pattern===name);}assert.ok(found);assert.equal(found.direction,d);assert.equal(found.length,vs.length);assert.equal(found.ordersAuthorized,false);assert.equal(found.startAt,T);});
test('neutral inside/outside events',()=>{for(const [name,v] of [['INSIDE_BAR',[103,105,102,106]],['OUTSIDE_BAR',[103,105,98,112]]]){const e=new CandleEvents('EUR/USD','M1');e.push(bar([100,108,99,110],0));assert.equal(e.push(bar(v,1)).find(x=>x.pattern===name).direction,0);}});
test('prior trend is separate from pattern and computed before its start',()=>{const e=new CandleEvents('EUR/USD','M1');for(const [i,v] of [[120,119,118,121],[119,116,115,120],[116,113,112,117]].entries())e.push(bar(v,i));e.push(bar([110,100,99,111],3));const x=e.push(bar([99,112,98,113],4)).find(e=>e.pattern==='BULLISH_ENGULFING');assert.equal(x.priorTrend,-1);assert.equal(x.context,'COUNTERTREND');});
test('no pattern bridges a gap; reject incomplete, future and repeated bars, latch stopped',()=>{const v=cases[1][2],e=new CandleEvents('EUR/USD','M1');e.push(bar(v[0],0));assert.equal(e.push(bar(v[1],2)).length,0);for(const b of [{...bar(v[0],0),complete:false},bar(v[0],1)]){const x=new CandleEvents('EUR/USD','M1');assert.throws(()=>x.push(b,T+M),/BAR/);assert.throws(()=>x.push(bar(v[0],2)),/STOPPED/);}assert.throws(()=>e.push(bar(v[1],2)),/BAR/);});
test('near miss does not become star; equal close not a breakout',()=>{const e=new CandleEvents('EUR/USD','M1');for(const [i,v] of [[110,100,99,111],[99,100,98,101],[100,104,99,105]].entries())assert.ok(!e.push(bar(v,i)).some(x=>x.pattern==='MORNING_STAR_FX'));const f=new CandleEvents('EUR/USD','M1');for(const [i,v] of [[100,108,99,110],[103,105,102,106],[105,110,104,111]].entries())assert.ok(!f.push(bar(v,i)).some(x=>x.pattern==='INSIDE_BREAKOUT_UP'));});
test('multi-frame observer retains exact R180 snapshots and no future evidence',()=>{const e=new EventEvidenceBook('XAU/USD'),base=new EvidenceBook();let all=[];for(let i=0;i<30;i++){const j=Math.floor(i/5),v=j===0?[110,100,99,111]:j===1?[99,112,98,113]:[112,113,111,114],b=bar(v,i);const r=e.push(b,b.at+100);assert.deepEqual(r.emitted,base.push(b,b.at+100));assert.deepEqual(e.snapshot(b.at),base.snapshot(b.at));all.push(...r.events);}
 const found=all.find(x=>x.frame==='M5'&&x.pattern==='BULLISH_ENGULFING');assert.ok(found);assert.equal(found.at,T+10*M);assert.equal(found.observedAt,found.at+100);assert.ok(all.every(x=>x.observedAt>=x.at));});
const config={source:'SYNTHETIC',symbol:'EUR/USD',start:T,end:T+120*D,sessions:[{start:T,end:T+3*M+2000}],calendarSha256:'a'.repeat(64),maxGapMs:2000,brokerSequenceMode:'UNAVAILABLE'};
function* ticks(){let seq=0;for(const [j,v] of cases[1][2].entries())for(let i=0;i<30;i++){const px=i===0?v[0]:i===1?v[3]:i===2?v[2]:v[1];yield {seq:seq++,at:T+j*M+i*2000,receivedAt:null,brokerSeq:null,bid:(px-.005).toFixed(3),ask:(px+.005).toFixed(3)};}yield {seq:seq++,at:T+2*M,receivedAt:null,brokerSeq:null,bid:'111.995',ask:'112.005'};}
test('raw sequenced ticks to completed M1 formation and sealed event stream',()=>{const out=[],r=scanEvents(config,ticks(),x=>out.push(x));assert.equal(r.bars.M1,2);assert.ok(out.some(x=>x.pattern==='BULLISH_ENGULFING'));assert.equal(r.eventSha256,createHash('sha256').update(out.map(x=>JSON.stringify(x)+'\n').join('')).digest('hex'));assert.equal(r.events,out.length);assert.equal(r.sourceAudit.ticks,61);assert.equal(r.qualified,false);assert.deepEqual(scanEvents(config,ticks()),r);});
test('standalone CLI seals event file and refuses duplicate output',async t=>{const fs=await import('node:fs'),os=await import('node:os'),path=await import('node:path'),{spawnSync}=await import('node:child_process'),{canonicalTick}=await import('../r182_source/quality.mjs');const d=fs.mkdtempSync(path.join(os.tmpdir(),'candles-'));t.after(()=>fs.rmSync(d,{recursive:true,force:true}));const p=n=>path.join(d,n);fs.writeFileSync(p('config'),JSON.stringify(config));fs.writeFileSync(p('ticks'),[...ticks()].map(canonicalTick).join('\n')+'\n');const run=()=>spawnSync(process.execPath,['r182_candles/cli.mjs',p('config'),p('ticks'),p('out')],{encoding:'utf8'});assert.equal(run().status,0);const marker=JSON.parse(fs.readFileSync(p('out/COMPLETE.json')));assert.equal(marker.eventSha256,createHash('sha256').update(fs.readFileSync(p('out/events.jsonl'))).digest('hex'));assert.equal(run().status,2);});
test('observed clock rollback fails closed',()=>{const e=new CandleEvents('EUR/USD','M1');e.push(bar([110,100,99,111],0),T+3*M);assert.throws(()=>e.push(bar([99,112,98,113],1),T+2*M),/BAR/);});
