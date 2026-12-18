/* NN.3N offline reproduction; never reads test fold. */
'use strict';
const fs=require('node:fs'),crypto=require('node:crypto'),assert=require('node:assert/strict');
const {build,experiment}=require('./nn3n_protection_research.js');
const base='research/argmax_ohlc_xauusdt_v1/',expected=JSON.parse(fs.readFileSync(base+'nn3n_protection_diagnostic.json','utf8'));
function read(path){const p=expected.pins.find(x=>x.path===path);assert.ok(p,path);const b=fs.readFileSync(path);assert.equal(crypto.createHash('sha1').update('blob '+b.length+'\0').update(b).digest('hex'),p.sha);return JSON.parse(b);}
const folds=['train','calibration'].map(f=>{const dir=base+f+'/',m=read(dir+'manifest.json'),warm=read(dir+'nn3n_warmup.json').warm,raw=m.m1_files.flatMap(p=>read(dir+p)),a=build(raw,warm);
assert.ok(a.cov.every(v=>v===a.origins.length));assert.ok(a.events.every(e=>e.dx.length===23&&e.dx.every(Number.isFinite)));
const e=a.events[0],j=(e.at-raw[0][0])/60000,changed=raw.map(x=>x.slice());for(let i=j;i<Math.min(j+60,changed.length);i++)for(let k=1;k<=4;k++)changed[i][k]*=1.01;
const b=build(changed,warm),same=b.events.find(s=>s.origin===e.origin&&s.key===e.key&&s.at===e.at);assert.ok(same);assert.deepEqual(same.dx,e.dx);assert.deepEqual(a.origins.find(o=>o.origin===e.origin).x,b.origins.find(o=>o.origin===e.origin).x);return a;});
const r=experiment(...folds);for(const k of ['training','calibration','replay'])assert.deepEqual(r[k],expected[k]);
for(const mode of ['prior','specialist'])for(const k of ['brier','rmseBps'])assert.ok(Math.abs(r.metrics[mode][k]-expected.metrics[mode][k])<1e-8);
assert.equal(r.testLoaded,false);assert.equal(r.qualified,false);console.log(JSON.stringify({metrics:r.metrics,replay:r.replay,qualified:false},null,2));
