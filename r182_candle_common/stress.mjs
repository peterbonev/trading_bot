import fs from 'node:fs';
import {fixtureBars} from '../r180_technical/fixture.mjs';
import {evaluateCommon} from './common.mjs';
const T=Date.UTC(2025,0,1),M=60000,D=86400000,N=32280;
const config={source:'SYNTHETIC',symbol:'EUR/USD',start:T,end:T+120*D,sessions:[{start:T,end:T+N*M+2000}],calendarSha256:'a'.repeat(64),maxGapMs:2000,brokerSequenceMode:'UNAVAILABLE'};
function* ticks(){let seq=0,last,j=0;const tick=(at,mid)=>({seq:seq++,at,receivedAt:null,brokerSeq:null,bid:(mid-.000005).toFixed(9),ask:(mid+.000005).toFixed(9)});for(const b of fixtureBars(1,N)){const multiplier=[.2,1,6,1][Math.floor(j++/120)%4];const top=Math.max(b.o,b.c)+(b.h-Math.max(b.o,b.c))*multiplier,low=Math.min(b.o,b.c)-(Math.min(b.o,b.c)-b.l)*multiplier;for(let i=0;i<30;i++)yield tick(b.at-M+i*2000,i===0?b.o:i===1?top:i===2?low:b.c);last=b;}yield tick(T+N*M,last.c);}
const r=evaluateCommon(config,ticks());fs.writeFileSync('r182_candle_common/stress.json',JSON.stringify(r,null,2)+'\n',{flag:'wx'});console.log(JSON.stringify({groups:r.groups,regimes:r.regimes,transitionCounts:r.transitionCounts}));
