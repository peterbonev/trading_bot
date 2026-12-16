/* NN.3O pinned offline reproduction. No test fold access. */
'use strict';
const fs=require('node:fs'),crypto=require('node:crypto'),assert=require('node:assert/strict');
const {run}=require('./nn3o_equivalence_research.js');
const base='research/argmax_ohlc_xauusdt_v1/',expected=JSON.parse(fs.readFileSync(base+'nn3o_diagnostic.json','utf8'));
function verified(path,roster){const p=roster.find(x=>x.path===path);assert.ok(p,path);const b=fs.readFileSync(path);assert.equal(crypto.createHash('sha1').update('blob '+b.length+'\0').update(b).digest('hex'),p.sha,path);return b;}
function read(path){return JSON.parse(verified(path,expected.pins));}
for(const p of expected.sourcePins)verified(p.path,expected.sourcePins);
const folds=['train','calibration'].map(f=>{const dir=base+f+'/',m=read(dir+'manifest.json');return {raw:m.m1_files.flatMap(p=>read(dir+p)),warm:read(dir+'nn3n_warmup.json').warm};});
const r=run(folds,require('./nn3n_protection_research.js'),require('./argmax_ohlc_research.js'));
for(const k of ['origins','policy','equivalence'])assert.deepEqual(r[k],expected[k]);
for(const mode of ['entry','protection']){for(const key of ['trainStates','calibrationStates','trainLabels','calibrationLabels','architecture'])assert.deepEqual(r[mode][key],expected[mode][key]);for(const model of ['prior','specialist'])for(const key of ['brier','rmseBps'])assert.ok(Math.abs(r[mode].metrics[model][key]-expected[mode].metrics[model][key])<1e-8);}
assert.deepEqual(r.entry.replay,expected.entry.replay);assert.equal(r.testLoaded,false);assert.equal(r.qualified,false);assert.equal(r.equivalence.productionTransfer,false);
let count=0;for(let i=0;i<128;i++)for(const j of r.equivalence.edges[i]){assert.notEqual(i,j);assert.ok(r.equivalence.edges[j].includes(i));count++;}assert.equal(count,2*r.equivalence.passed);
console.log(JSON.stringify({entry:r.entry.metrics,protection:r.protection.metrics,equivalence:r.equivalence.passed,replay:r.entry.replay,qualified:false},null,2));
