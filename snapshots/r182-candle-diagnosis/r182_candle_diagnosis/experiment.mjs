import fs from 'node:fs';
import {fixtureBars} from '../r180_technical/fixture.mjs';
import {diagnose} from './diagnose.mjs';
const T=Date.UTC(2025,0,1),M=60000,D=86400000,N=32280;
const mode=process.argv[2];if(!['original','long','short'].includes(mode))throw Error('MODE');const d=mode==='short'?-1:1,K=mode==='original'?1440:7200,focusAt=T+(N+120)*M;
const config={source:'SYNTHETIC',symbol:'XAU/USD',start:T,end:T+120*D,sessions:[{start:T,end:T+(N+K)*M+2000}],calendarSha256:'a'.repeat(64),maxGapMs:2000,brokerSequenceMode:'UNAVAILABLE'};
function* ticks(){let seq=0,last;const tick=(at,mid)=>({seq:seq++,at,receivedAt:null,brokerSeq:null,bid:(mid*1800-.01).toFixed(9),ask:(mid*1800+.01).toFixed(9)});for(const b of fixtureBars(d,N)){for(let i=0;i<30;i++)yield tick(b.at-M+i*2000,i===0?b.o:i===1?b.h:i===2?b.l:b.c);last=b;}let o=last.c;for(let j=1;j<=K;j++){const c=last.c+d*(.000006*(j<=120?j:240-j)+.00003*Math.sin(j/9));for(let i=0;i<30;i++)yield tick(T+(N+j-1)*M+i*2000,i===0?o:i===1?Math.max(o,c)+.000008:i===2?Math.min(o,c)-.000008:c);o=c;}yield tick(T+(N+K)*M,o);}
const r=diagnose(config,ticks(),{focusAt});fs.writeFileSync('r182_candle_diagnosis/'+mode+'.json',JSON.stringify(r,null,2)+'\n',{flag:'wx'});console.log(JSON.stringify({mode,bars:r.bars,ticks:r.sourceAudit.ticks,metrics:r.metrics,missed:r.missed,anchorTail:r.anchorTransitions.filter(x=>x.at>=focusAt-120*M),sequenceTail:r.sequenceTransitions.filter(x=>x.at>=focusAt-120*M)}));
