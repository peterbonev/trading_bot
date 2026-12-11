import fs from 'node:fs';
import {fixtureBars} from '../r180_technical/fixture.mjs';
import {evaluateCalibration} from './calibrate.mjs';
const T=Date.UTC(2025,0,1),M=60000,D=86400000;
export const config=(symbol,end=T+32280*M+2000,start=T)=>({source:'SYNTHETIC',symbol,start:T,end:T+120*D,sessions:[{start,end}],calendarSha256:'a'.repeat(64),maxGapMs:2000,brokerSequenceMode:'UNAVAILABLE'});
export const tick=(seq,at,mid)=>({seq,at,receivedAt:null,brokerSeq:null,bid:(mid-.000005).toFixed(9),ask:(mid+.000005).toFixed(9)});
export function* ticks(d){let seq=0,last;for(const b of fixtureBars(d,32280)){for(let i=0;i<30;i++)yield tick(seq++,b.at-M+i*2000,i===0?b.o:i===1?b.h:i===2?b.l:b.c);last=b;}yield tick(seq++,T+32280*M,last.c);}
if(process.argv[2]){const symbol=process.argv[2],d=symbol==='EUR/USD'?1:-1,r=evaluateCalibration(config(symbol),ticks(d));fs.writeFileSync('r182_candle_calibration/'+symbol.replace('/','')+'.json',JSON.stringify(r,null,2)+'\n',{flag:'wx'});console.log(JSON.stringify({symbol,bars:r.bars,ticks:r.sourceAudit.ticks,patterns:r.eventRows.length,episodes:r.episodeRows.length,matching:r.matching,selected:Object.entries(r.patternResults).filter(([k,v])=>v.reason==='DEVELOPMENT_UTILITY_IMPROVED').map(([k,v])=>[k,v.selected]),episodeResults:r.episodeResults}));}
