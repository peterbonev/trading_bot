/** R182-CANDLE-EVENTS-4: causal, bounded cross-frame state machine. Research only. */
import {FRAMES,M} from '../r180_technical/indicators.mjs';
import {SYMBOLS} from '../r178_fxcm/core.mjs';
import {hash} from '../r182_candle_context/context.mjs';
export const VERSION='R182-CANDLE-SEQUENCE-1';
export const POLICY=Object.freeze({correctionMs:30*M,exhaustionMs:60*M,pendingMs:240*M,confirmedMs:240*M,maxObservationLagMs:4000,minAnchorCount:50,minAnchorContinuous:2});
const check=(x,m)=>{if(!x)throw Error(m);};
const time=x=>Number.isSafeInteger(x)&&x>=0;
const dir=x=>x===1||x===-1;
const hex=x=>typeof x==='string'&&/^[a-f0-9]{64}$/.test(x);
const confirmed=new Set(['CONFIRMED_REVERSAL','TREND_CONTINUATION','BREAKOUT_CONFIRMED','DIRECTIONAL_CONFIRMATION']);
const actionable=s=>confirmed.has(s.kind)||s.kind==='EARLY_WARNING'||s.kind==='TREND_EXHAUSTION';
const active=new Set(['CORRECTION','EXHAUSTION','REVERSAL_PENDING']);
const initial=()=>({phase:'UNKNOWN',direction:0,since:null,expiresAt:null});
function validateSignals(xs,at,observedAt){
 check(Array.isArray(xs)&&xs.length<=256,'SIGNALS');const ids=new Set();
 for(const s of xs){const {id,...body}=s;check(hex(id)&&id===hash(body)&&!ids.has(id)&&s.ordersAuthorized===false&&Object.hasOwn(FRAMES,s.frame)&&s.at===at&&s.observedAt===observedAt&&at%(FRAMES[s.frame]*M)===0&&[-1,0,1].includes(s.direction)&&typeof s.kind==='string'&&hex(s.eventId),'SIGNAL_BINDING');ids.add(id);}
 return xs.filter(actionable).sort((a,b)=>a.id.localeCompare(b.id));
}
function anchor(x,f,at){if(x===null||x===undefined)return null;check(x.frame===f&&time(x.at)&&x.at===Math.floor(at/(FRAMES[f]*M))*FRAMES[f]*M&&[-1,0,1].includes(x.regime)&&time(x.count)&&time(x.continuous),'ANCHOR');return x.count>=POLICY.minAnchorCount&&x.continuous>=POLICY.minAnchorContinuous?{frame:f,at:x.at,regime:x.regime,count:x.count,continuous:x.continuous}:null;}
export class EventSequence{
 #state=initial();#last=null;#observed=null;#session=null;#previousId=null;#stopped=false;
 constructor(symbol,mode='FIXED'){check(SYMBOLS.includes(symbol)&&['FIXED','ADAPTIVE'].includes(mode),'SYMBOL_OR_MODE');this.symbol=symbol;this.mode=mode;Object.freeze(this);}
 snapshot(){return {...this.#state};}
 /** Internal observer input: one batch per completed M1 close, only freshly generated signals. */
 push({at,observedAt,session,anchors,signals,volatilityRegime=null}){check(!this.#stopped,'STOPPED');try{
  check(time(at)&&at>0&&at%M===0&&time(observedAt)&&observedAt>=at&&(this.#last===null||at>this.#last&&observedAt>=this.#observed)&&time(session),'CLOCK_OR_SESSION');
  check([null,'LOW','NORMAL','HIGH'].includes(volatilityRegime),'VOLATILITY_REGIME');
  check(anchors&&Object.keys(anchors).length===2&&Object.hasOwn(anchors,'H1')&&Object.hasOwn(anchors,'H4'),'ANCHORS');
  const h1=anchor(anchors.H1,'H1',at),h4=anchor(anchors.H4,'H4',at),xs=validateSignals(signals,at,observedAt),a=h1&&h4&&h1.regime===h4.regime&&dir(h1.regime)?h1.regime:0;
  const prev=this.#state,discontinuous=this.#last!==null&&(at!==this.#last+M||session!==this.#session),stale=observedAt-at>POLICY.maxObservationLagMs;
  this.#last=at;this.#observed=observedAt;this.#session=session;
  let next=null,reason=null,evidence=[];
  const set=(phase,d,why,ms=null,signals=[])=>{const factor=this.mode==='ADAPTIVE'&&['CORRECTION','EXHAUSTION'].includes(phase)?volatilityRegime==='LOW'?2:volatilityRegime==='HIGH'?.5:1:1;next={phase,direction:d,since:at,expiresAt:ms===null?null:at+ms*factor};reason=why;evidence=signals.map(s=>s.id).sort();};
  const opposing=(d,frames,kinds)=>xs.filter(s=>frames.includes(s.frame)&&s.direction===-d&&kinds(s));
  const aligned=(d,frames,kinds)=>opposing(-d,frames,kinds);
  const isConfirmed=s=>confirmed.has(s.kind),isWarn=s=>s.kind==='EARLY_WARNING'||isConfirmed(s),isExhaust=s=>s.kind==='TREND_EXHAUSTION';
  const clash=Object.keys(FRAMES).some(f=>{const ds=new Set(xs.filter(s=>s.frame===f).map(s=>s.direction));return ds.has(1)&&ds.has(-1);});
  if(discontinuous||stale){if(prev.phase!=='UNKNOWN')set('UNKNOWN',0,discontinuous?'SESSION_OR_CANDLE_GAP':'STALE_OBSERVATION');}
  else if(clash){if(prev.phase!=='CONFLICT')set('CONFLICT',prev.direction,'SAME_FRAME_CONFLICT',null,xs);}
  else if(prev.expiresAt!==null&&at>=prev.expiresAt)set('UNKNOWN',0,'SEQUENCE_EXPIRED');
  else if(prev.phase==='UNKNOWN'||prev.phase==='CONFLICT'){if(a)set('TREND',a,'H1_H4_ALIGNED');}
  else {
   const d=prev.direction,lower=['M1','M5'],ex=opposing(d,lower,isExhaust),warn=opposing(d,lower,isWarn),mid=opposing(d,['M15'],isConfirmed),recover=aligned(d,['M15'],isConfirmed),higher=opposing(d,['H1'],s=>s.kind==='CONFIRMED_REVERSAL'||s.kind==='DIRECTIONAL_CONFIRMATION'||s.kind==='BREAKOUT_CONFIRMED');
   if(active.has(prev.phase)&&a===d&&recover.length)set('CONTINUATION',d,'CORRECTION_RECOVERED',null,recover);
   else if(prev.phase==='REVERSAL_PENDING'){
    if(at>prev.since&&a===-d&&higher.length)set('REVERSAL_CONFIRMED',-d,'H1_CONFIRMATION_H4_ALIGNMENT',POLICY.confirmedMs,higher);
   }else if(prev.phase==='CORRECTION'||prev.phase==='EXHAUSTION'){
    if(at>prev.since&&mid.length)set('REVERSAL_PENDING',d,'M15_OPPOSITION_CONFIRMED',POLICY.pendingMs,mid);
    else if(prev.phase==='CORRECTION'&&ex.length)set('EXHAUSTION',d,'LOWER_FRAME_EXHAUSTION',POLICY.exhaustionMs,ex);
   }else if(prev.phase==='REVERSAL_CONFIRMED'){
    if(a!==d)set('CONFLICT',d,'HIGHER_ALIGNMENT_LOST');
    else if(at>prev.since&&recover.length)set('CONTINUATION',d,'NEW_TREND_CONTINUATION',null,recover);
   }else if(prev.phase==='TREND'||prev.phase==='CONTINUATION'){
    if(a!==d)set('CONFLICT',d,'HIGHER_ALIGNMENT_LOST');
    else if(ex.length)set('EXHAUSTION',d,'LOWER_FRAME_EXHAUSTION',POLICY.exhaustionMs,ex);
    else if(warn.length)set('CORRECTION',d,'LOWER_FRAME_OPPOSITION',POLICY.correctionMs,warn);
    else if(mid.length)set('CONFLICT',d,'UNSEQUENCED_M15_OPPOSITION',null,mid);
   }
  }
  if(!next)return null;
  const record={version:VERSION,...(this.mode==='ADAPTIVE'?{deadlineMode:this.mode,volatilityRegime}:{}),symbol:this.symbol,session,at,observedAt,previousId:this.#previousId,from:prev,to:next,reason,anchor:{H1:h1,H4:h4},evidence,ordersAuthorized:false};const id=hash(record);this.#state=next;this.#previousId=id;return structuredClone({id,...record});
 }catch(e){this.#stopped=true;throw e;}}
}
