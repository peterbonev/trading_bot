'use strict';
const fs=require('node:fs'),crypto=require('node:crypto'),assert=require('node:assert/strict');
const base='research/argmax_ohlc_xauusdt_v1/',expected=JSON.parse(fs.readFileSync(base+'nn3q_diagnostic.json','utf8'));
function verified(p){const b=fs.readFileSync(p.path);assert.equal(crypto.createHash('sha1').update('blob '+b.length+'\0').update(b).digest('hex'),p.sha,p.path);return b;}
const inputs=new Map(expected.pins.map(p=>[p.path,JSON.parse(verified(p))]));
for(const p of expected.sourcePins)verified(p);
const folds=['train','calibration'].map(f=>{const dir=base+f+'/',m=inputs.get(dir+'manifest.json');return {raw:m.m1_files.flatMap(p=>inputs.get(dir+p)),warm:inputs.get(dir+'nn3n_warmup.json').warm};});
const {run}=require('./nn3q_conditional_economics.js'),p=require('./nn3n_protection_research.js'),t=require('./argmax_ohlc_research.js');
const r=run(folds,p,t);
for(const k of ['policy','origins','pairwise','stats','replay','foldReplay','selectedRows','testLoaded','qualified','nativeIntegration'])assert.deepEqual(r[k],expected[k]);
assert.equal(r.stats.positiveEvidence+r.stats.negativeEvidence+r.stats.uncertain,r.stats.distributionCandidates);
assert.equal(r.stats.negativeFalsePositive+r.stats.negativeAmbiguous+r.stats.negativeKnownLoss,r.stats.negativeEvidence);
assert.equal(r.testLoaded,false);assert.equal(r.qualified,false);assert.equal(r.nativeIntegration,false);
console.log(JSON.stringify({stats:r.stats,replay:r.replay,pairwise:r.pairwise},null,2));
