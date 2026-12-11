import {SourceQuality} from '../r182_source/quality.mjs';
import {SequencedMinutes,GAP} from '../r182_offline/replay.mjs';
import {SequenceObserver} from '../r182_candle_sequence/scan.mjs';
import {hash} from '../r182_candle_reliability/label.mjs';
import {Volatility,outcomes,partition,summarize,DESIGN,designSha256} from './volatility.mjs';
const M=60000,DAY=86400000;
export function evaluateVolatility(config,ticks){if(config.maxGapMs!==GAP)throw Error('CONFIG');config=structuredClone(config);const quality=new SourceQuality(config),minutes=new SequencedMinutes(),observer=new SequenceObserver(config.symbol),vol=new Volatility(),bars=[],events=[],episodes=[],grid=[];let sessionIndex=0,segment=-1,previous=null,active=false;const cutoff=config.start+60*DAY;
 for(const t of ticks){quality.push(t);if(t.receivedAt!==null)throw Error('SOURCE_CLOCK_ONLY');while(sessionIndex<config.sessions.length&&t.at>=config.sessions[sessionIndex].end)sessionIndex++;const s=config.sessions[sessionIndex],session=s&&t.at>=s.start?sessionIndex:null,b=minutes.push(t,session);if(!b)continue;if(!previous||previous.session!==session||b.at!==previous.at+M){segment++;active=false;}previous={at:b.at,session};const v=vol.push(b,session),i=bars.length;bars.push({at:b.at,c:b.c,segment});const r=observer.push(b,t.at,session);
  const add=(arr,id,key,d)=>arr.push({id,key,direction:d,at:b.at,i,volatility:v});
  for(const z of r.signals)if(z.direction)add(events,z.eventId,z.frame+':'+z.pattern,z.direction);
  if(r.transition){const phase=r.transition.to.phase;if(['UNKNOWN','CONFLICT','CONTINUATION','REVERSAL_CONFIRMED','TREND'].includes(phase))active=false;if(!active&&['CORRECTION','EXHAUSTION'].includes(phase)){add(episodes,r.transition.id,phase,-r.transition.to.direction);active=true;}}
  if(b.at%(60*M)===0&&i>=60&&bars[i-60].segment===segment){const delta=b.c-bars[i-60].c;if(Math.abs(delta)>=b.c*DESIGN.fixedBps/10000)add(grid,hash({at:b.at,segment}), 'OPPOSING_PRIOR_MOVE',-Math.sign(delta));}
 }
 const score=rs=>rs.map(({i,...r})=>({...r,partition:partition(r.at,cutoff),outcome:outcomes(bars,i,r.direction,r.volatility)}));const rows={events:score(events),episodes:score(episodes),grid:score(grid)};
 const byRegime=Object.fromEntries(['LOW','NORMAL','HIGH','UNKNOWN'].map(k=>[k,summarize(rows.events.filter(r=>(r.volatility?.regime??'UNKNOWN')===k))]));
 return {design:DESIGN,designSha256,symbol:config.symbol,source:config.source,cutoff,bars:bars.length,sourceAudit:quality.finish(),summary:Object.fromEntries(Object.entries(rows).map(([k,v])=>[k,summarize(v)])),byRegime,rowsSha256:hash(rows),rows,status:'HOLD',qualified:false,ordersAuthorized:false};}
