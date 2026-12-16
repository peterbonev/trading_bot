/* NN.3M raw-source reproduction and fixed-policy parity. No test fold access. */
'use strict';
const fs=require('node:fs'),crypto=require('node:crypto'),assert=require('node:assert/strict');
const {reconstruct,study}=require('./nn3m_raw_volatility_research.js'),{build}=require('./argmax_ohlc_research.js');
const base='research/argmax_ohlc_xauusdt_v1/';
const expected=JSON.parse(fs.readFileSync(base+'nn3m_raw_diagnostic.json','utf8'));
function read(path,sha){const b=fs.readFileSync(path);assert.equal(crypto.createHash('sha1').update('blob '+b.length+'\0').update(b).digest('hex'),sha,path);return JSON.parse(b);}
const folds=expected.manifests.map(({fold,sha})=>{
 assert.ok(['train','calibration'].includes(fold));const dir=base+fold+'/',m=read(dir+'manifest.json',sha);
 const raw=m.m1_files.flatMap(p=>read(dir+p,m.source_git_blobs[p])),h4=read(dir+m.h4_file,m.source_git_blobs[m.h4_file]);
 const a=reconstruct(raw,h4),b=build(raw,h4,true);let cells=0,eligible=0,maxError=0;
 for(let i=0;i<a.rows.length;i++){const r=a.rows[i],s=b.rows[i];assert.equal(r.origin,s.origin_ms);for(let j=0;j<128;j++){const c=r.cube[j*2],d=s.cube[j];assert.equal(Boolean(c),Boolean(d));cells++;if(c){eligible++;let e=Math.max(Math.abs(c.lo*r.scale-10-d[0]),Math.abs(c.hi*r.scale-10-d[1]));maxError=Math.max(e,maxError);assert.ok(e<1e-8);assert.equal(c.offset,d[2]);}}}
 const modified=raw.map(x=>x.slice());for(let i=3000;i<3060;i++)for(let j=1;j<=4;j++)modified[i][j]*=1.02;
 assert.deepEqual(reconstruct(modified,h4).rows[0].x,a.rows[0].x);
 console.log({fold,cells,eligible,maxError,firstOriginFeatureFuturePerturbation:'PASS'});return a;
});
const r=study(...folds);for(const key of ['train','calibration','replay'])assert.deepEqual(r[key],expected[key]);for(const mode of ['prior','specialist'])for(const key of ['brier','rmseBps'])assert.ok(Math.abs(r.metrics[mode][key]-expected.metrics[mode][key])<1e-8);
assert.equal(r.testLoaded,false);assert.equal(r.qualified,false);
console.log({metrics:r.metrics,replay:r.replay,qualified:false});
