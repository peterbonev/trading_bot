import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import {spawnSync} from 'node:child_process';
import {createHash} from 'node:crypto';
import {canonicalTick} from '../r182_source/quality.mjs';
import {SYMBOLS} from '../r178_fxcm/core.mjs';
const T=Date.UTC(2025,0,1),D=86400000;
const ticks=[0,2000].map((x,seq)=>({seq,at:T+x,receivedAt:null,brokerSeq:null,bid:'1.1',ask:'1.10001'}));
const cfg={sources:Object.fromEntries(SYMBOLS.map(symbol=>[symbol,{source:'SYNTHETIC',symbol,start:T,end:T+120*D,sessions:[{start:T,end:T+4000}],calendarSha256:'a'.repeat(64),maxGapMs:2000,brokerSequenceMode:'UNAVAILABLE'}])),instruments:Object.fromEntries(SYMBOLS.map(symbol=>[symbol,{symbol,minQty:100,stepQty:100,maxQty:10000,usdPerPriceUnit:1,marginUsdPerQty:.04,roundTripFeeUsdPerQty:.000005}])),account:{currency:'USD',equity:100,usableMargin:100},virtualEquity:100};
const scenario=(name,quoteDelayMs)=>({name,quoteDelayMs,decisionDelayMs:0,entryDelayMs:0,exitDelayMs:0,costs:Object.fromEntries(SYMBOLS.map(s=>[s,{extraHalfSpread:0,entrySlip:0,exitSlip:0,financing:[]}]))});
test('CLI freezes canonical sources, seals scenario set, refuses overwrite and mutated source',()=>{
 const dir=fs.mkdtempSync(path.join(os.tmpdir(),'h2f-'));try{const p=x=>path.join(dir,x),write=(n,x)=>fs.writeFileSync(p(n),JSON.stringify(x)),read=n=>JSON.parse(fs.readFileSync(p(n),'utf8')),raw=ticks.map(canonicalTick).join('\n')+'\n';
 const files=Object.fromEntries(SYMBOLS.map((s,i)=>[s,p(i+'.jsonl')]));for(const f of Object.values(files))fs.writeFileSync(f,raw);
 write('config.json',cfg);write('files.json',files);const scenarios=[scenario('base',0),scenario('stress',100)];write('scenarios.json',scenarios);
 const run=(...a)=>spawnSync(process.execPath,['r182_historical/cli.mjs',a[0],...a.slice(1).map(p)],{encoding:'utf8'});
 assert.equal(run('freeze','config.json','files.json','manifest.json').status,0);const m=read('manifest.json');assert.equal(m.audits['EUR/USD'].normalizedSha256,createHash('sha256').update(raw).digest('hex'));
 assert.equal(run('run','manifest.json','files.json','scenarios.json','report.json').status,0);const r=read('report.json');assert.equal(r.scenarioSetSha256,createHash('sha256').update(JSON.stringify(scenarios)).digest('hex'));assert.equal(r.results.length,2);assert.ok(r.results.every(x=>x.qualified===false&&x.ordersAuthorized===false&&x.latencyBasis==='ASSUMED'));
 assert.equal(run('freeze','config.json','files.json','manifest.json').status,2);assert.equal(run('run','manifest.json','files.json','scenarios.json','report.json').status,2);
 fs.writeFileSync(files['EUR/USD'],raw.replace('1.10001','1.10002'));assert.equal(run('run','manifest.json','files.json','scenarios.json','changed.json').status,2);assert.equal(fs.existsSync(p('changed.json')),false);
 write('scenarios.json',[scenario('duplicate',0),scenario('duplicate',100)]);assert.equal(run('run','manifest.json','files.json','scenarios.json','duplicate.json').status,2);assert.equal(fs.existsSync(p('duplicate.json')),false);
 }finally{fs.rmSync(dir,{recursive:true,force:true});}
});
