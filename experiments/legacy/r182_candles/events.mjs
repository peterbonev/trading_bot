/** R182-CANDLE-EVENTS v1: causal, deterministic research events. No order authority. */
import {createHash} from 'node:crypto';
import {M,FRAMES,validBar,EvidenceBook} from '../r180_technical/indicators.mjs';
import {SYMBOLS} from '../r178_fxcm/core.mjs';
const check=(x,m)=>{if(!x)throw Error(m);};
const hash=x=>createHash('sha256').update(JSON.stringify(x)).digest('hex');
export const VERSION='R182-CANDLE-EVENTS-1';
export const POLICY=Object.freeze({longBodyFraction:.55,smallBodyRatio:.35,dojiFraction:.1,tweezerTolerance:.05,starPenetration:.5});
const body=b=>Math.abs(b.c-b.o),lo=b=>Math.min(b.o,b.c),hi=b=>Math.max(b.o,b.c),range=b=>b.h-b.l,dir=b=>Math.sign(b.c-b.o),mid=b=>(b.o+b.c)/2;
const long=b=>range(b)>0&&body(b)>=POLICY.longBodyFraction*range(b);
const small=(b,a)=>body(a)>0&&body(b)<=POLICY.smallBodyRatio*body(a);
const doji=b=>range(b)>0&&body(b)<=POLICY.dojiFraction*range(b);
const inside=(a,b)=>lo(b)>=lo(a)&&hi(b)<=hi(a)&&body(b)<body(a);
const engulf=(a,b)=>lo(b)<=lo(a)&&hi(b)>=hi(a)&&body(b)>body(a)&&dir(a)===-dir(b)&&dir(b)!==0;
const beyond=(x,y,d)=>d*(x-y)>0;
const extreme=(b,d)=>d===1?b.h:b.l;
const opposite=(b,d)=>d===1?b.l:b.h;
const trend=bs=>bs.length<3?0:bs.every((b,i)=>!i||b.c>bs[i-1].c)?1:bs.every((b,i)=>!i||b.c<bs[i-1].c)?-1:0;
function star(a,b,c,d){return dir(a)===-d&&long(a)&&small(b,a)&&dir(c)===d&&long(c)&&d*(mid(b)-a.c)<=0&&d*(c.c-a.c)>=POLICY.starPenetration*body(a);}
function classify(window,emit){
 const a=window.at(-2),b=window.at(-1);
 if(a){
  for(const d of [1,-1]){
   const side=d===1?'BULLISH':'BEARISH';
   const wick=d===1?lo(a)-a.l:a.h-hi(a),other=d===1?a.h-hi(a):lo(a)-a.l;
   if(range(a)>0&&body(a)>0&&wick>=2*body(a)&&other<=.5*body(a)&&dir(b)===d&&beyond(b.c,extreme(a,d),d))emit(d===1?'HAMMER_CONFIRMED':'SHOOTING_STAR_CONFIRMED',2,d,'REVERSAL_CONFIRMATION');
   if(dir(b)===d&&engulf(a,b))emit(side+'_ENGULFING',2,d,'REVERSAL');
   if(dir(a)===-d&&long(a)&&inside(a,b)&&small(b,a)&&(dir(b)===d||doji(b)))emit(side+(doji(b)?'_HARAMI_CROSS':'_HARAMI'),2,d,'REVERSAL');
   // FX-adapted: opening at/through prior close, not necessarily beyond the wick.
   if(dir(a)===-d&&long(a)&&dir(b)===d&&long(b)&&d*(b.o-a.c)<=0&&beyond(b.c,mid(a),d)&&beyond(a.o,b.c,d))emit(d===1?'PIERCING_FX':'DARK_CLOUD_COVER_FX',2,d,'REVERSAL');
   if(dir(a)===-d&&dir(b)===d&&Math.abs(opposite(a,d)-opposite(b,d))<=POLICY.tweezerTolerance*Math.max(range(a),range(b))&&beyond(b.c,a.c,d))emit(d===1?'TWEEZER_BOTTOM':'TWEEZER_TOP',2,d,'REVERSAL');
  }
  if(b.h<a.h&&b.l>a.l)emit('INSIDE_BAR',2,0,'COMPRESSION');
  if(b.h>a.h&&b.l<a.l)emit('OUTSIDE_BAR',2,0,'VOLATILITY');
 }
 if(window.length>=3){const [a,b,c]=window.slice(-3);
  for(const d of [1,-1]){
   if(star(a,b,c,d))emit((d===1?'MORNING':'EVENING')+(doji(b)?'_DOJI':'')+'_STAR_FX',3,d,'REVERSAL');
   if(dir(a)===-d&&long(a)&&inside(a,b)&&dir(c)===d&&beyond(c.c,a.o,d))emit(d===1?'THREE_INSIDE_UP':'THREE_INSIDE_DOWN',3,d,'REVERSAL');
   if(dir(b)===d&&engulf(a,b)&&dir(c)===d&&beyond(c.c,b.c,d))emit(d===1?'THREE_OUTSIDE_UP':'THREE_OUTSIDE_DOWN',3,d,'REVERSAL');
   if([a,b,c].every(x=>dir(x)===d&&long(x)&&Math.abs(extreme(x,d)-x.c)<=.25*range(x))&&[b,c].every((x,i)=>{const prev=[a,b][i];return x.o>=lo(prev)&&x.o<=hi(prev)&&beyond(x.c,prev.c,d);}))emit(d===1?'THREE_WHITE_SOLDIERS':'THREE_BLACK_CROWS',3,d,'DIRECTIONAL');
   if(b.h<a.h&&b.l>a.l&&dir(c)===d&&beyond(c.c,extreme(a,d),d))emit(d===1?'INSIDE_BREAKOUT_UP':'INSIDE_BREAKOUT_DOWN',3,d,'BREAKOUT');
  }
 }
 if(window.length>=4){const [a,b,c,e]=window.slice(-4);
  for(const d of [1,-1]){
   // Strike label describes the actual fourth-candle direction, not a forecast of the next candle.
   if([a,b,c].every(x=>dir(x)===-d&&long(x))&&beyond(a.c,b.c,d)&&beyond(b.c,c.c,d)&&dir(e)===d&&d*(e.o-c.c)<=0&&beyond(e.c,a.o,d))emit(d===1?'THREE_LINE_STRIKE_UP':'THREE_LINE_STRIKE_DOWN',4,d,'STRIKE');
   if(star(a,b,c,d)&&dir(e)===d&&beyond(e.c,Math.max(...[a,b,c].map(x=>d*extreme(x,d)))*d,d))emit(d===1?'MORNING_STAR_CONFIRMED_FX':'EVENING_STAR_CONFIRMED_FX',4,d,'REVERSAL_CONFIRMATION');
   if(b.h<a.h&&b.l>a.l&&c.h<b.h&&c.l>b.l&&dir(e)===d&&beyond(e.c,extreme(a,d),d))emit(d===1?'COMPRESSION_BREAKOUT_UP':'COMPRESSION_BREAKOUT_DOWN',4,d,'BREAKOUT');
  }
 }
}
export class CandleEvents{
 #bars=[];#last=0;#observed=0;#stopped=false;
 constructor(symbol,frame){check(SYMBOLS.includes(symbol)&&Object.hasOwn(FRAMES,frame),'STREAM');this.symbol=symbol;this.frame=frame;this.step=FRAMES[frame]*M;Object.freeze(this);}
 push(b,observedAt=b?.at){check(!this.#stopped,'STOPPED');try{
  check(Number.isSafeInteger(observedAt)&&observedAt>=this.#observed&&validBar(b,this.step,observedAt)&&b.at>this.#last,'BAR');
  if(this.#last&&b.at-this.#last!==this.step)this.#bars=[];
  this.#last=b.at;this.#observed=observedAt;this.#bars.push({at:b.at,o:b.o,h:b.h,l:b.l,c:b.c,complete:true});if(this.#bars.length>7)this.#bars.shift();
  const out=[];classify(this.#bars,(pattern,n,d,family)=>{const bars=this.#bars.slice(-n),priorTrend=trend(this.#bars.slice(0,-n).slice(-3)),context=d===0?'NEUTRAL':priorTrend===0?'UNKNOWN':priorTrend===d?'ALIGNED':'COUNTERTREND';const record={version:VERSION,symbol:this.symbol,frame:this.frame,pattern,family,direction:d,length:n,startAt:bars[0].at-this.step,at:b.at,observedAt,priorTrend,context,barSha256:hash(bars),ordersAuthorized:false};out.push(Object.freeze({id:hash(record),...record}));});return out;
 }catch(e){this.#stopped=true;throw e;}}
}
/** Drop-in observer of the unchanged R180 completed-bar aggregation; snapshots unchanged. */
export class EventEvidenceBook{
 #book=new EvidenceBook();#streams;#stopped=false;
 constructor(symbol){this.#streams=Object.fromEntries(Object.keys(FRAMES).map(f=>[f,new CandleEvents(symbol,f)]));}
 push(b,observedAt=b?.at){check(!this.#stopped,'STOPPED');try{const emitted=this.#book.push(b,observedAt),events=[];for(const [f,v] of Object.entries(emitted))events.push(...this.#streams[f].push(v,observedAt));return {emitted,events};}catch(e){this.#stopped=true;throw e;}}
 snapshot(at){return this.#book.snapshot(at);}
}
