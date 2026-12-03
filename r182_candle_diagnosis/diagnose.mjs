/** Read-only diagnosis of fixed candle sequence and independent higher-frame regime changes. */
import {SourceQuality} from '../r182_source/quality.mjs';
import {SequencedMinutes,GAP} from '../r182_offline/replay.mjs';
import {SequenceObserver} from '../r182_candle_sequence/scan.mjs';
import {target,alert,metrics} from '../r182_candle_common/common.mjs';
import {hash} from '../r182_candle_reliability/label.mjs';
const M=60000;
export const DESIGN=Object.freeze({version:'R182-CANDLE-DIAGNOSIS-1',pendingMinutes:2880,minCount:50,minContinuous:2,maxLagMs:4000,gridMinutes:15});
const check=(x,m)=>{if(!x)throw Error(m);};
const dir=x=>x===1||x===-1;
function ready(a,f,at){const step=(f==='H1'?60:240)*M;return a&&a.frame===f&&a.count>=DESIGN.minCount&&a.continuous>=DESIGN.minContinuous&&a.at===Math.floor(at/step)*step&&dir(a.regime)?a.regime:0;}
/** An anchor change is retrospective regime evidence, NOT a forecast or candle confirmation. */
export class AnchorTracker{
 #last=null;#clock=null;#session=null;#state={phase:'UNKNOWN',direction:0,since:null};
 snapshot(){return {...this.#state};}
 push(b){check(Number.isSafeInteger(b.at)&&b.at%M===0&&Number.isSafeInteger(b.observedAt)&&b.observedAt>=b.at&&Number.isSafeInteger(b.session)&&b.session>=0&&(!this.#last||b.at>this.#last&&b.observedAt>=this.#clock),'CLOCK');const prior=this.#state,h1=ready(b.anchors.H1,'H1',b.at),h4=ready(b.anchors.H4,'H4',b.at),aligned=dir(h1)&&h1===h4?h1:0;let phase=null,d=prior.direction,reason=null;const set=(p,v,r)=>{phase=p;d=v;reason=r;};
  if((this.#last!==null&&(b.at!==this.#last+M||b.session!==this.#session))||b.observedAt-b.at>DESIGN.maxLagMs){if(prior.phase!=='UNKNOWN')set('UNKNOWN',0,'RESET');}
  else if(prior.phase==='UNKNOWN'){if(aligned)set('ALIGNED',aligned,'INITIAL_ALIGNMENT');}
  else if(prior.phase==='PENDING'){
   if(b.at>=prior.since+DESIGN.pendingMinutes*M)set('UNKNOWN',0,'EXPIRED');
   else if(h1===d)set(aligned===d?'ALIGNED':'UNKNOWN',aligned===d?d:0,'H1_RECOVERED');
   else if(h1===-d&&h4===-d&&b.at>prior.since&&b.anchors.H4.at>prior.since)set('ALIGNED',-d,'ORDERED_ANCHOR_REVERSAL');
  }else if(aligned===-d)set('ALIGNED',-d,'UNSEQUENCED_REALIGNMENT');
  else if(h1===-d&&h4!==-d)set('PENDING',d,'H1_OPPOSES_OLD_TREND');
  this.#last=b.at;this.#clock=b.observedAt;this.#session=b.session;
  if(!phase)return null;const next={phase,direction:d,since:b.at};const record={at:b.at,from:prior,to:next,reason,h1,h4,ordersAuthorized:false};this.#state=next;return structuredClone({id:hash(record),...record});
 }
}
export function diagnose(config,ticks,{focusAt=null}={}){check(config.maxGapMs===GAP&&(focusAt===null||Number.isSafeInteger(focusAt)),'CONFIG');config=structuredClone(config);const quality=new SourceQuality(config),minutes=new SequencedMinutes(),tracker=new AnchorTracker(),bars=[],grid=[],trace=[],anchorTransitions=[],sequenceTransitions=[],counts={};let batch=null,index=0,segment=-1,previous=null;const observer=new SequenceObserver(config.symbol,b=>{batch=b;});
 for(const t of ticks){quality.push(t);check(t.receivedAt===null,'SOURCE_CLOCK_ONLY');while(index<config.sessions.length&&t.at>=config.sessions[index].end)index++;const s=config.sessions[index],session=s&&t.at>=s.start?index:null,b=minutes.push(t,session);if(!b)continue;if(!previous||previous.session!==session||b.at!==previous.at+M)segment++;previous={at:b.at,session};const r=observer.push(b,t.at,session),a=tracker.push(batch),state=tracker.snapshot();if(a)anchorTransitions.push(a);if(r.transition)sequenceTransitions.push(r.transition);for(const z of batch.signals){const k=z.frame+':'+z.kind;counts[k]=(counts[k]??0)+1;}
  const i=bars.length;bars.push({at:b.at,c:b.c,segment});const row={at:b.at,fixed:{state:r.state,alert:alert(r.state,b.at)},anchor:state};if(b.at%(15*M)===0)grid.push({i,...row});
  if(focusAt!==null&&b.at>=focusAt-120*M&&b.at<=focusAt+240*M)trace.push({...row,anchors:batch.anchors,signals:batch.signals.map(z=>({frame:z.frame,pattern:z.pattern,kind:z.kind,direction:z.direction,fibStage:z.fibStage??null,protectsAgainst:z.protectsAgainst??0})),sequenceTransition:r.transition?.reason??null,anchorTransition:a?.reason??null});
 }
 const rows=grid.map(({i,...r})=>({...r,target:target(bars,i)}));const missed=rows.filter(r=>r.target.label==='SUSTAINED_REVERSAL'&&r.fixed.alert!==r.target.direction);const sourceAudit=quality.finish();return {design:DESIGN,designSha256:hash(DESIGN),symbol:config.symbol,source:config.source,bars:bars.length,sourceAudit,metrics:metrics(rows,'fixed'),missed,counts,anchorTransitions,sequenceTransitions,trace,rowsSha256:hash(rows),rows,status:'HOLD',qualified:false,ordersAuthorized:false};}
