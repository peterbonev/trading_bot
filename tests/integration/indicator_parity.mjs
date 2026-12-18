import {spawn} from 'node:child_process';
import assert from 'node:assert/strict';
import {EvidenceBook} from '../../experiments/legacy/r180_technical/indicators.mjs';
const book=new EvidenceBook(), expected=[], lines=[];
const frames=['M1','M5','M15',null,'H1','H4'], steps=[1,5,15,30,60,240];
for(let t=1;t<=14400;t++){
 const c=100+.0003*t+Math.sin(t/19)*.4+Math.sin(t/173)*.7, o=c+Math.cos(t/31)*.07;
 const b={at:t*60000,o,h:Math.max(o,c)+.05,l:Math.min(o,c)-.04,c,complete:true};
 lines.push([t,b.o,b.h,b.l,b.c].join(' '));book.push(b);const s=book.snapshot();
 for(let f=0;f<6;f++){if(!frames[f]||t%steps[f])continue;const x=s[frames[f]];if(!x)continue;const p=x.pivot;expected.push([t,f,x.count,x.regime,x.di,p?1:0,x.close,x.atr,x.rsi,x.macd,x.roc,x.adx,x.bbMean,x.bbSd,x.bbLower,x.bbUpper,...(x.momentum??[null,null,null]),...(p?[p.p,...p.R,...p.S]:Array(7).fill(0))]);}
}
const child=spawn(process.argv[2]??'./dump',[],{stdio:['pipe','pipe','pipe']});
const stdout=[],stderr=[];child.stdout.setEncoding('utf8');child.stderr.setEncoding('utf8');child.stdout.on('data',d=>stdout.push(d));child.stderr.on('data',d=>stderr.push(d));child.stdin.end(lines.join('\n')+'\n');
const status=await new Promise((resolve,reject)=>{child.on('error',reject);child.on('close',(code,signal)=>resolve({code,signal}));});
assert.equal(status.code,0,stderr.join('')||status.signal||'native process failed');const rows=stdout.join('').trim().split('\n');assert.equal(rows.length,expected.length);let compared=0,max=0;for(let i=0;i<rows.length;i++){const got=rows[i].split(' ').map(Number);assert.equal(got.length,expected[i].length);for(let j=0;j<got.length;j++){let v=expected[i][j];if(v===null)assert.ok(Number.isNaN(got[j]),`${i}/${j} ${got[j]}`);else {let d=Math.abs(got[j]-v);max=Math.max(max,d);assert.ok(d<=1e-10*Math.max(1,Math.abs(v)),`${i}/${j}: ${got[j]} != ${v}`);}compared++;}}
console.log(`R180 parity PASS: ${rows.length} snapshots, ${compared} comparisons, max abs difference ${max}`);
