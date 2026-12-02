/** R182-CANDLE-EVENTS-2: causal interpretation, no trade authority. */
import {createHash} from 'node:crypto';
import {M,FRAMES} from '../r180_technical/indicators.mjs';
import {EventEvidenceBook,VERSION} from '../r182_candles/events.mjs';
export const hash=x=>createHash('sha256').update(JSON.stringify(x)).digest('hex');
export const POLICY=Object.freeze({version:'R182-CANDLE-CONTEXT-1',minCount:50,minContinuous:20,adx:20,rsiMid:50});
const F=Object.keys(FRAMES),check=(x,m)=>{if(!x)throw Error(m);},finite=Number.isFinite;
const supported=x=>['CONFIRMED_REVERSAL','TREND_CONTINUATION','BREAKOUT_CONFIRMED','DIRECTIONAL_CONFIRMATION'].includes(x.kind);
function ready(e,f,runs){const x=e[f];return x?.complete===true&&x.at===Math.floor(e.at/(FRAMES[f]*M))*FRAMES[f]*M&&x.count>=POLICY.minCount&&runs[f]>=POLICY.minContinuous;}
export function interpret(event,e,runs){
 const {id,...record}=event;check(event.version===VERSION&&id===hash(record)&&event.ordersAuthorized===false&&F.includes(event.frame)&&[-1,0,1].includes(event.direction)&&event.at===e.at&&event.observedAt>=e.at,'EVENT_BINDING');
 const f=event.frame,d=event.direction,x=e[f],higher=F[F.indexOf(f)+1]??null;
 const base={eventId:id,pattern:event.pattern,frame:f,at:event.at,observedAt:event.observedAt,direction:d,priorTrend:event.priorTrend,context:event.context};
 let kind='WARMUP',protectsAgainst=0,fibStage=null,momentumVotes=null,higherRegime=null;
 if(d===0)kind=event.family==='COMPRESSION'?'NEUTRAL_COMPRESSION':'NEUTRAL_VOLATILITY';
 else if(event.family==='STRIKE')kind='STRIKE_OBSERVATION';
 else if(ready(e,f,runs)&&x.at===event.at&&[x.macd,x.roc,x.rsi,x.adx,x.bbLower,x.bbUpper,x.close].every(finite)&&x.bbLower>0&&x.bbUpper>x.bbLower&&x.momentum?.length===3&&x.momentum.every(finite)&&Number.isInteger(d===1?x.R_stage:x.S_stage)){
  fibStage=d===1?x.R_stage:x.S_stage;momentumVotes=x.momentum.filter(v=>v*d>0).length;
  if(higher&&ready(e,higher,runs))higherRegime=e[higher].regime;
  const directional=x.macd*d>0&&x.roc*d>0&&(x.rsi-50)*d>0&&x.di===d&&x.adx>=POLICY.adx&&momentumVotes>=2&&x.momentum[0]*d>0;
  const adverseBand=d===1?x.close>=x.bbUpper:x.close<=x.bbLower;
  if(f==='M1'&&directional&&(adverseBand||fibStage>=1))protectsAgainst=-d;
  if(higherRegime===-d)kind='HIGHER_FRAME_CONFLICT';
  else if(directional&&fibStage>=2&&x.regime===d&&!adverseBand){
   if(event.priorTrend===-d&&['REVERSAL','REVERSAL_CONFIRMATION'].includes(event.family))kind='CONFIRMED_REVERSAL';
   else if(event.family==='BREAKOUT')kind='BREAKOUT_CONFIRMED';
   else if(event.priorTrend===d)kind='TREND_CONTINUATION';
   else kind='DIRECTIONAL_CONFIRMATION';
  }else if(directional&&fibStage>=1)kind='EARLY_WARNING';
  else kind='PATTERN_ONLY';
 }
 const body={...base,kind,fibStage,momentumVotes,higherRegime,protectsAgainst,ordersAuthorized:false};return {...body,id:hash(body)};
}
export class ContextBook{
 #book;#last=0;#clock=0;#runs={};#ends={};#latest={};#stopped=false;
 constructor(symbol){this.#book=new EventEvidenceBook(symbol);}
 push(b,observedAt=b?.at){check(!this.#stopped,'STOPPED');try{
  check(Number.isSafeInteger(observedAt)&&observedAt>=this.#clock,'OBSERVATION_CLOCK');
  if(this.#last&&b.at!==this.#last+M){this.#runs={};this.#ends={};this.#latest={};}
  const r=this.#book.push(b,observedAt),e=this.#book.snapshot(b.at);this.#last=b.at;this.#clock=observedAt;
  for(const [f,v] of Object.entries(r.emitted)){this.#runs[f]=this.#ends[f]===v.at-FRAMES[f]*M?(this.#runs[f]??0)+1:1;this.#ends[f]=v.at;this.#latest[f]=[];}
  const signals=r.events.map(x=>interpret(x,e,this.#runs));for(const s of signals)this.#latest[s.frame].push(s);
  return {emitted:r.emitted,events:r.events,signals};
 }catch(err){this.#stopped=true;throw err;}}
 snapshot(at){return this.#book.snapshot(at);}
 evidence(at,observedAt){check(at===this.#last&&observedAt===this.#clock,'AS_OF');const e=this.snapshot(at);return F.flatMap(f=>e[f]?.at===this.#ends[f]?(this.#latest[f]??[]).filter(s=>s.observedAt<=observedAt):[]).map(s=>({...s}));}
}
/** Research-only alternative screens; overlapping events collapse to one direction per frame. */
export function overlay(direction,signals){check([1,-1].includes(direction),'DIRECTION');const frames={};for(const f of F){const ss=signals.filter(s=>s.frame===f),dirs=new Set(ss.filter(supported).map(s=>s.direction));frames[f]={support:dirs.has(direction),opposition:dirs.has(-direction),conflict:dirs.size===2,patterns:[...new Set(ss.map(s=>s.pattern))].sort()};}
 const opposing=['M15','H1','H4'].some(f=>frames[f].opposition),m15=frames.M15.support&&!frames.M15.conflict;
 return {frames,rules:{BASELINE:true,REQUIRE_M15_CONFIRMATION:m15&&!opposing,VETO_CONFIRMED_OPPOSITION:!opposing},protectiveWarning:signals.some(s=>s.frame==='M1'&&s.protectsAgainst===direction),ordersAuthorized:false};}
