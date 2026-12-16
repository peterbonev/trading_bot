'use strict';
const fs=require('node:fs'),crypto=require('node:crypto'),assert=require('node:assert/strict');
const root='research/nn4_strategy_corpus_v1/',base='research/argmax_ohlc_xauusdt_v1/',m=JSON.parse(fs.readFileSync(root+'manifest.json','utf8')),read=p=>JSON.parse(fs.readFileSync(p,'utf8'));
for(const p of [...m.pins,...m.sourcePins]){const b=fs.readFileSync(p.path);assert.equal(crypto.createHash('sha1').update('blob '+b.length+'\0').update(b).digest('hex'),p.sha,p.path);}
const folds=['train','calibration'].map(f=>{const d=base+f+'/',p=read(d+'manifest.json');return {raw:p.m1_files.flatMap(x=>read(d+x)),warm:read(d+'nn3n_warmup.json').warm};});
const r=require('./nn4_strategy_corpus.js').run(folds,require('./nn3n_protection_research.js'),require('./argmax_ohlc_research.js'));
assert.deepEqual(r.summary,m.summary);assert.deepEqual(r.registry,m.registry);assert.deepEqual(r.keys,m.featureKeys);
for(const n of ['train','validation']){const f=m.folds[n];assert.deepEqual(r[n].observations.map(z=>z.slice(0,4)),read(root+f.originsFile));assert.deepEqual(r[n].members,read(root+f.memberships));assert.deepEqual(r[n].metrics,read(root+f.metrics));}
if(process.argv[2]){const dest=process.argv[2];fs.mkdirSync(dest,{recursive:true});for(const n of ['train','validation']){for(const key of ['observations','labels','members','metrics'])fs.writeFileSync(dest+'/'+n+'_'+key+'.json',JSON.stringify(r[n][key])+'\n',{flag:'wx'});}}
console.log(JSON.stringify(r.summary,null,2));
