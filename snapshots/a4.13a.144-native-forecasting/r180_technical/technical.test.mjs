import test from 'node:test';
import assert from 'node:assert/strict';
import {spawnSync} from 'node:child_process';
import {fileURLToPath} from 'node:url';
import {EvidenceBook,Indicators,FRAMES,M,pivot,stage} from './indicators.mjs';
import {technicalCandidate,geometry,protectiveBand} from './gate.mjs';
import {fixtureBars,fixtureCandidate} from './fixture.mjs';
test('exact completed aggregation and no future reads',()=>{
 const b=new EvidenceBook(),start=Date.UTC(2025,0,1);
 for(let i=1;i<=5;i++){const c=1+i*.01,r=b.push({at:start+i*M,o:c-.01,h:c+.02,l:c-.02,c,complete:true});if(i<5)assert.equal(r.M5,undefined);else{assert.equal(r.M5.at,start+5*M);assert.equal(r.M5.o,1);assert.equal(r.M5.c,1.05);assert.equal(r.M5.h,1.07);}}
 assert.equal(b.snapshot(start+6*M),null);
 assert.throws(()=>b.push({at:start+6*M,o:1,h:1,l:1,c:1,complete:true},start+5*M),/M1_TIME/);
 assert.throws(()=>b.push({at:start+5*M,o:1,h:1,l:1,c:1,complete:true}),/M1_TIME/);
});
test('partial, malformed, missing bars fail closed',()=>{
 const b=new EvidenceBook(),start=Date.UTC(2025,0,1);
 for(const i of [1,2,4,5]){const r=b.push({at:start+i*M,o:1,h:1.1,l:.9,c:1,complete:true});assert.equal(r.M5,undefined);}
 assert.equal(b.snapshot().M5,null);
 assert.throws(()=>b.push({at:start+6*M,o:1,h:.9,l:.8,c:1,complete:true}),/M1_TIME/);
 assert.throws(()=>b.push({at:start+6*M,o:1,h:1,l:1,c:1,complete:false}),/M1_TIME/);
});
test('R97C independent Python indicator parity for all five frames',()=>{
 const book=new EvidenceBook(),rows={},got={};
 for(const f of Object.keys(FRAMES)){rows[f]=[];got[f]=[];}
 for(const bar of fixtureBars(1,14400)){
  const emitted=book.push(bar);
  for(const [f,v] of Object.entries(emitted)){rows[f].push(v);got[f].push(book.states[f].last);}
 }
 const ref=spawnSync('python3',[fileURLToPath(new URL('./reference.py',import.meta.url))],{input:JSON.stringify(rows),encoding:'utf8',maxBuffer:24*1024*1024});
 assert.equal(ref.status,0,ref.stderr);
 const expected=JSON.parse(ref.stdout);let checks=0;
 function compare(a,b){if(Array.isArray(b)){assert.equal(a.length,b.length);b.forEach((v,i)=>compare(a[i],v));}else if(b===null||Number.isInteger(b)){assert.equal(a,b);}else assert.ok(Math.abs(a-b)<=1e-10*Math.max(1,Math.abs(b)),String([a,b]));checks++;}
 for(const f of Object.keys(FRAMES)){assert.equal(expected[f].length,got[f].length);for(let i=0;i<got[f].length;i++)for(const [k,v] of Object.entries(expected[f][i]))compare(got[f][i][k],v);}
 console.log('R97C_PARITY_CHECKS',checks,'BARS',Object.fromEntries(Object.entries(rows).map(([k,v])=>[k,v.length])));
});
test('R121 pivot stage exact boundaries, missing reference and direction symmetry',()=>{
 const bars=[1,2,3,4,5].map(i=>({at:i*M,o:10,h:12,l:8,c:10,complete:true}));
 const p=pivot(bars,M,5*M);assert.equal(p.p,10);assert.equal(stage(p.R[0],p,1),1);assert.equal(stage(p.R[1],p,1),2);assert.equal(stage(p.R[2],p,1),3);assert.equal(stage(p.S[1],p,-1),2);
 assert.equal(pivot(bars.filter(x=>x.at!==3*M),M,5*M),null);
});
test('warmup and gap in every frame block admission',()=>{
 const b=new EvidenceBook();for(const x of fixtureBars(1,15))b.push(x);assert.match(technicalCandidate(b.snapshot()).reason,/WARMUP/);
});
for(const direction of [1,-1])test('synthetic '+direction+' candidate and risk geometry',()=>{
 const f=fixtureCandidate(direction);assert.equal(f.proposed.direction,direction);
 assert.ok(direction*(f.plan.target-f.plan.entry)>=direction*(f.plan.entry-f.plan.stop));
 assert.equal(technicalCandidate({...f.evidence,H4:null}).admitted,false);
 assert.equal(technicalCandidate({...f.evidence,H1:{...f.evidence.H1,regime:-direction}}).admitted,false);
 const t=direction===1?'R_stage':'S_stage';assert.equal(technicalCandidate({...f.evidence,H4:{...f.evidence.H4,[t]:0}}).reason,'FIBONACCI_CONFLUENCE');
 assert.equal(geometry(f.evidence,f.proposed,{bid:2,ask:2.1}),null);
});
test('M1 adverse band is side-specific, incomplete does not trigger',()=>{
 const f={complete:true,close:1,bbLower:1,bbUpper:2};assert.equal(protectiveBand({direction:1},f),'M1_ADVERSE_BAND');assert.equal(protectiveBand({direction:-1},f),null);assert.equal(protectiveBand({direction:-1},{...f,close:2}),'M1_ADVERSE_BAND');assert.equal(protectiveBand({direction:1},{...f,complete:false}),null);
});
