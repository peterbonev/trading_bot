/** Completed raw quotes -> context, exhaustion and causal sequence diagnostics. */
import {createHash} from 'node:crypto';
import {SourceQuality} from '../r182_source/quality.mjs';
import {SequencedMinutes,GAP} from '../r182_offline/replay.mjs';
import {ContextBook} from '../r182_candle_context/context.mjs';
import {exhaustion} from '../r182_candle_portfolio/policy.mjs';
import {FRAMES,M} from '../r180_technical/indicators.mjs';
import {EventSequence,VERSION,POLICY} from './sequence.mjs';
export class SequenceObserver{
 #book;#machine;#symbol;#session=null;#last=null;#previous={};#runs={};#ends={};#stopped=false;#onBatch;
 constructor(symbol,onBatch=null){if(onBatch!==null&&typeof onBatch!=='function')throw Error('BATCH_OBSERVER');this.#onBatch=onBatch;this.#symbol=symbol;this.#book=new ContextBook(symbol);this.#machine=new EventSequence(symbol);}
 push(b,observedAt,session){if(this.#stopped)throw Error('STOPPED');try{
  // Reset formations across adjacent declared sessions; otherwise ContextBook handles gaps,
  // retaining historical indicator state while consecutive readiness restarts.
  const change=this.#session!==null&&session!==this.#session;
  if(change&&b.at===this.#last+M)this.#book=new ContextBook(this.#symbol);
  if(change||this.#last!==null&&b.at!==this.#last+M){this.#previous={};this.#runs={};this.#ends={};}
  const r=this.#book.push(b,observedAt),e=this.#book.snapshot(b.at),extra=[];
  for(const [f,v] of Object.entries(r.emitted)){const x=e[f],prev=this.#previous[f];this.#runs[f]=this.#ends[f]===v.at-FRAMES[f]*M?(this.#runs[f]??0)+1:1;this.#ends[f]=v.at;
   for(const event of r.events.filter(z=>z.frame===f)){const z=exhaustion(event,x,prev,this.#runs[f]);if(z)extra.push(z);}this.#previous[f]=x;
  }
  const anchors=Object.fromEntries(['H1','H4'].map(f=>{const x=e[f];return [f,x&&x.at===this.#ends[f]?{frame:f,at:x.at,regime:x.regime,count:x.count,continuous:this.#runs[f]}:null];}));
  const batch={at:b.at,observedAt,session,anchors,signals:[...r.signals,...extra]};const transition=this.#machine.push(batch);if(this.#onBatch)this.#onBatch(structuredClone(batch));this.#last=b.at;this.#session=session;
  return {transition,state:this.#machine.snapshot(),signals:r.signals,exhaustion:extra};
 }catch(e){this.#stopped=true;throw e;}}
 snapshot(){return this.#machine.snapshot();}
}
export function scanSequences(config,ticks,onTransition=()=>{}){
 if(config.maxGapMs!==GAP||typeof onTransition!=='function')throw Error('SCAN_CONFIG');config=structuredClone(config);
 const quality=new SourceQuality(config),minutes=new SequencedMinutes(),observer=new SequenceObserver(config.symbol),digest=createHash('sha256');let i=0,bars=0,transitions=0,signals=0,last=null,lastBarAt=null,lastObservedAt=null;const counts={},reasons={};
 for(const t of ticks){quality.push(t);while(i<config.sessions.length&&t.at>=config.sessions[i].end)i++;const s=config.sessions[i],session=s&&t.at>=s.start?i:null;
  const b=minutes.push(t,session);if(!b)continue;const r=observer.push(b,t.receivedAt??t.at,session);bars++;lastBarAt=b.at;lastObservedAt=t.receivedAt??t.at;signals+=r.signals.length+r.exhaustion.length;
  if(r.transition){const x=r.transition;transitions++;counts[x.to.phase]=(counts[x.to.phase]??0)+1;reasons[x.reason]=(reasons[x.reason]??0)+1;digest.update(JSON.stringify(x)+'\n');last=x.id;onTransition(x);}
 }
 const sourceAudit=quality.finish();return {version:VERSION,policy:POLICY,source:config.source,symbol:config.symbol,clockBasis:sourceAudit.ticks===0?'NO_OBSERVATIONS':sourceAudit.missingReceipt?'SOURCE_ONLY':'RECORDED_RECEIPT_UNVERIFIED',bars,signals,transitions,counts,reasons,lastBarAt,lastObservedAt,lastTransitionId:last,lastState:observer.snapshot(),transitionSha256:digest.digest('hex'),sourceAudit,status:'HOLD',qualified:false,ordersAuthorized:false};
}
