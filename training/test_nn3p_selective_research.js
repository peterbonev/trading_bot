/* NN.3P pinned reproduction and admission diagnostics; no test fold access. */
'use strict';
const fs=require('node:fs'),crypto=require('node:crypto'),assert=require('node:assert/strict');
const {run}=require('./nn3p_selective_research.js');
const base='research/argmax_ohlc_xauusdt_v1/',expected=JSON.parse(fs.readFileSync(base+'nn3p_diagnostic.json','utf8'));
function verified(path,roster){const p=roster.find(x=>x.path===path);assert.ok(p,path);const b=fs.readFileSync(path);assert.equal(crypto.createHash('sha1').update('blob '+b.length+'\0').update(b).digest('hex'),p.sha,path);return b;}
function read(path){return JSON.parse(verified(path,expected.pins));}
for(const p of expected.sourcePins)verified(p.path,expected.sourcePins);
const folds=['train','calibration'].map(f=>{const dir=base+f+'/',m=read(dir+'manifest.json');return {raw:m.m1_files.flatMap(p=>read(dir+p)),warm:read(dir+'nn3n_warmup.json').warm};});
const protection=require('./nn3n_protection_research.js'),teacher=require('./argmax_ohlc_research.js'),r=run(folds,protection,teacher);
for(const k of ['policy','regimeMedian','origins','train','calibration','equivalence'])assert.deepEqual(r[k],expected[k]);
for(const mode of ['prior','normal','asymmetric']){assert.deepEqual(r.diagnostics[mode].sweep,expected.diagnostics[mode].sweep);for(const k of ['brier','rmseBps','averagePrecision'])assert.ok(Math.abs(r.diagnostics[mode].metrics[k]-expected.diagnostics[mode].metrics[k])<1e-8);}
assert.equal(r.testLoaded,false);assert.equal(r.qualified,false);assert.equal(r.equivalence.productionTransfer,false);
const a=protection.build(folds[1].raw,folds[1].warm),b=teacher.build(folds[1].raw,folds[1].warm[240].slice(-50),true);
const stats={oracleOriginsWithPositive:0,oracleOriginsWithStressPositive:0,origins:0,models:{}};
const geo=j=>[j<64?1:-1,(Math.floor(j/16)%4)/3,(Math.floor(j/4)%4)/3,(j%4)/3];
const predict=(net,x)=>{const h=net.w.map(w=>Math.tanh(w[x.length]+x.reduce((s,z,i)=>s+z*w[i],0))),o=net.v.map(w=>w[h.length]+h.reduce((s,z,i)=>s+z*w[i],0));const max=Math.max(...o.slice(0,3)),p=o.slice(0,3).map(v=>Math.exp(v-max)),sum=p.reduce((a,b)=>a+b,0);return {p:p[2]/sum,v:o[3]};};
for(const name of ['normal','asymmetric','prior'])stats.models[name]={candidates:0,score25:0,score85:0,economicPass:0,joint25:0,joint85:0,maxStressedExpectedBps:null};
for(let i=0;i<a.origins.length;i++){const row=a.origins[i],q=b.rows[i];assert.equal(row.origin,q.origin_ms);if(row.scale<r.policy.highCut)continue;stats.origins++;stats.oracleOriginsWithPositive+=Number(q.cube.some(c=>c&&c[0]>1));stats.oracleOriginsWithStressPositive+=Number(q.cube.some(c=>c&&c[0]>6));
for(let j=0;j<128;j++){if(!q.cube[j])continue;const x=[...row.x.map(z=>z/8),Math.min(2,10/row.scale),...geo(j)];
for(const name of ['normal','asymmetric','prior']){let z;if(name==='prior'){const p=r.weights.priors[j];z={p:p[2]/(p[0]+p[1]+p[2]),v:p[4]?p[3]/p[4]:0};}else z=predict(r.weights[name],x);const k=stats.models[name],econ=z.v*row.scale-15;k.candidates++;k.score25+=Number(z.p>=.25);k.score85+=Number(z.p>=.85);k.economicPass+=Number(econ>1);k.joint25+=Number(z.p>=.25&&econ>1);k.joint85+=Number(z.p>=.85&&econ>1);k.maxStressedExpectedBps=k.maxStressedExpectedBps===null?econ:Math.max(k.maxStressedExpectedBps,econ);}}}
assert.equal(stats.oracleOriginsWithPositive,152);assert.equal(stats.oracleOriginsWithStressPositive,116);
for(const k of Object.values(stats.models))assert.equal(k.economicPass,0);
console.log(JSON.stringify({diagnostics:r.diagnostics,admissionFunnel:stats,qualified:false},null,2));
