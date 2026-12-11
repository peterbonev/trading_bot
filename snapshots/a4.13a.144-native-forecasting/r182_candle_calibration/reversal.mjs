import fs from 'node:fs';
import {fixtureBars} from '../r180_technical/fixture.mjs';
import {evaluateCalibration} from './calibrate.mjs';
const T=Date.UTC(2025,0,1),M=60000,D=86400000,N=32280,K=1440;
const config={source:'SYNTHETIC',symbol:'XAU/USD',start:T,end:T+120*D,sessions:[{start:T,end:T+(N+K)*M+2000}],calendarSha256:'a'.repeat(64),maxGapMs:2000,brokerSequenceMode:'UNAVAILABLE'};
function* ticks(){let seq=0,last;const tick=(at,mid)=>({seq:seq++,at,receivedAt:null,brokerSeq:null,bid:(mid*1800-.01).toFixed(9),ask:(mid*1800+.01).toFixed(9)});for(const b of fixtureBars(1,N)){for(let i=0;i<30;i++)yield tick(b.at-M+i*2000,i===0?b.o:i===1?b.h:i===2?b.l:b.c);last=b;}let o=last.c;for(let j=1;j<=K;j++){const c=last.c+.000006*(j<=120?j:240-j)+.00003*Math.sin(j/9);for(let i=0;i<30;i++)yield tick(T+(N+j-1)*M+i*2000,i===0?o:i===1?Math.max(o,c)+.000008:i===2?Math.min(o,c)-.000008:c);o=c;}yield tick(T+(N+K)*M,o);}
const r=evaluateCalibration(config,ticks());fs.writeFileSync('r182_candle_calibration/XAUUSD.json',JSON.stringify(r,null,2)+'\n',{flag:'wx'});console.log(JSON.stringify({symbol:r.symbol,bars:r.bars,ticks:r.sourceAudit.ticks,patterns:r.eventRows.length,episodes:r.episodeRows.length,transitions:r.transitionCounts,matching:r.matching,selected:Object.values(r.patternResults).filter(v=>v.reason==='DEVELOPMENT_UTILITY_IMPROVED').length}));
