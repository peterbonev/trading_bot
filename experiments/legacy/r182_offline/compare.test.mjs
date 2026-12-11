import test from 'node:test';
import assert from 'node:assert/strict';
import {mkdtempSync,writeFileSync,readFileSync,rmSync} from 'node:fs';
import {tmpdir} from 'node:os';
import {join} from 'node:path';
import {spawnSync} from 'node:child_process';
import {fixtureBars} from '../r180_technical/fixture.mjs';
import {SYMBOLS} from '../r178_fxcm/core.mjs';
import {canonicalTick} from '../r182_source/quality.mjs';
import {freeze,H} from './replay.mjs';
import {compare} from './compare.mjs';
import {readTicks} from './cli.mjs';
const T=Date.UTC(2025,0,1),D=86400000,C=T+32280*60000;
const tick=(seq,at,mid=1.1)=>({seq,at,receivedAt:at+10,brokerSeq:seq,bid:(mid-.000005).toFixed(9),ask:(mid+.000005).toFixed(9)});
const config=()=>({sources:Object.fromEntries(SYMBOLS.map(symbol=>[symbol,{source:'SYNTHETIC',symbol,start:T,end:T+120*D,sessions:[{start:T,end:symbol==='EUR/USD'?C+H+2000:T+4000}],calendarSha256:'a'.repeat(64),maxGapMs:2000,brokerSequenceMode:'CONTIGUOUS'}])),instruments:Object.fromEntries(SYMBOLS.map(symbol=>[symbol,{symbol,minQty:100,stepQty:100,maxQty:10000,usdPerPriceUnit:1,marginUsdPerQty:.04,roundTripFeeUsdPerQty:.000005}])),account:{currency:'USD',equity:100,usableMargin:100},virtualEquity:100});
function* ticks(){let seq=0,last;for(const b of fixtureBars(1,32280)){for(let i=0;i<30;i++)yield tick(seq++,b.at-60000+i*2000,i===0?b.o:i===1?b.h:i===2?b.l:b.c);last=b;}yield tick(seq++,C,last.c);for(let x=2000;x<=H;x+=2000)yield tick(seq++,C+x,last.c+(x>=4000?.0002:0));}
const tiny=()=>[tick(0,T),tick(1,T+2000)];
test('nonempty paired baseline and mock comparison uses same frozen cohort, executable paths and separate inference cost',()=>{const make=()=>({'EUR/USD':ticks(),'GBP/USD':tiny(),'XAU/USD':tiny()});const m=freeze(config(),make());assert.equal(m.candidates.length,1);const c=m.candidates[0],d={manifestId:m.id,rows:[{id:c.id,at:c.receivedAt+500,verdict:'APPROVE',reservedNanoUsd:40960000}]};const r=compare(m,make,d);assert.equal(r.base.arm,'DETERMINISTIC');assert.equal(r.gated.arm,'MOCK_GATED');assert.equal(r.base.reservedInferenceUsd,0);assert.equal(r.gated.reservedInferenceUsd,.04096);assert.equal(r.base.logs.find(x=>x.type==='EXIT').reason,'TARGET');assert.equal(r.gated.logs.find(x=>x.type==='EXIT').reason,'TARGET');assert.equal(r.metrics.total.enteredDirectionalAccuracy,1);assert.ok(Math.abs(r.metrics.incrementalRealizedNet+.04096)<1e-10);assert.ok(r.metrics.blockers.includes('WILSON'));assert.equal(r.metrics.qualified,false);console.log('PAIRED',JSON.stringify(r.metrics));});
test('standalone CLI freeze and compare, exclusive outputs and strict canonical JSONL',()=>{const d=mkdtempSync(join(tmpdir(),'r182-'));try{const cfg=config();cfg.sources['EUR/USD'].sessions=[{start:T,end:T+4000}];const files=Object.fromEntries(SYMBOLS.map((s,i)=>[s,join(d,i+'.jsonl')]));for(const p of Object.values(files))writeFileSync(p,tiny().map(canonicalTick).join('\n')+'\n');const cp=join(d,'c.json'),fp=join(d,'f.json'),mp=join(d,'m.json'),dp=join(d,'d.json'),op=join(d,'o.json');writeFileSync(cp,JSON.stringify(cfg));writeFileSync(fp,JSON.stringify(files));const run=(...a)=>spawnSync(process.execPath,['r182_offline/cli.mjs',...a],{encoding:'utf8'});assert.equal(run('freeze',cp,fp,mp).status,0);const m=JSON.parse(readFileSync(mp));assert.equal(m.candidates.length,0);writeFileSync(dp,JSON.stringify({manifestId:m.id,rows:[]}));assert.equal(run('compare',mp,fp,dp,op).status,0);assert.equal(JSON.parse(readFileSync(op)).metrics.qualified,false);assert.equal(run('freeze',cp,fp,mp).status,2);const p=Object.values(files)[0];writeFileSync(p,JSON.stringify(tick(0,T))+' ');assert.throws(()=>[...readTicks(p)],/FINAL_NEWLINE/);}finally{rmSync(d,{recursive:true,force:true});}});
