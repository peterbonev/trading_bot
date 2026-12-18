/* Offline NN.3L reproduction; never reads test fold. Run from repository root. */
'use strict';
const fs=require('node:fs'), crypto=require('node:crypto'), assert=require('node:assert/strict');
const {rawFeatures,experiment}=require('./nn3l_volatility_research.js');
const base='research/argmax_ohlc_xauusdt_v1/';
const expected=JSON.parse(fs.readFileSync(base+'nn3l_diagnostic.json','utf8'));
const rows=expected.sourcePins.map(({path,sha})=>{
 const bytes=fs.readFileSync(path);
 const got=crypto.createHash('sha1').update('blob '+bytes.length+'\0').update(bytes).digest('hex');
 assert.equal(got,sha,path);
 return JSON.parse(bytes);
});
const bars=Array.from({length:240},(_,i)=>{const c=100+i*.04+Math.sin(i/3)*.2;return [i*60000,c-.02,c+.1,c-.1,c];});
const f=rawFeatures(bars),g=rawFeatures(bars.map(([t,...p])=>[t,...p.map(x=>x*5)]));
assert.ok(Math.abs(g.atr/f.atr-5)<1e-10);
for(const key of ['distance','ewmaMomentum','trend'])assert.ok(f[key].every((x,i)=>Math.abs(x-g[key][i])<1e-9),key);
assert.throws(()=>rawFeatures(bars.slice(0,200)),/MA200 warmup/);
const result=experiment(rows.slice(0,5).flat(),rows[5]);
assert.equal(result.train.origins,994);assert.equal(result.calibration.origins,197);
assert.ok(result.history.every(Number.isFinite));
assert.equal(result.testLoaded,false);assert.equal(result.replay.minimax.qualified,false);
for(const key of ['train','calibration','replay'])assert.deepEqual(result[key],expected[key],key);
for(const name of ['prior','specialist'])for(const key of ['brier','rmseBps'])assert.ok(Math.abs(result.metrics[name][key]-expected.metrics[name][key])<1e-8,name+' '+key);
console.log(JSON.stringify({train:result.train,calibration:result.calibration,metrics:result.metrics,replay:result.replay,qualified:false,testLoaded:false},null,2));
