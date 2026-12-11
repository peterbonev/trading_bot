/** R182H2: lossless sequencing and session quality; no broker or order access. */
import {createHash} from 'node:crypto';
const require=(ok,code)=>{if(!ok)throw Error(code);};
const exact=(x,keys)=>x&&typeof x==='object'&&!Array.isArray(x)&&Object.keys(x).length===keys.length&&keys.every(k=>Object.hasOwn(x,k));
const time=x=>Number.isSafeInteger(x)&&x>=0;
const hex=x=>typeof x==='string'&&/^[0-9a-f]{64}$/.test(x);
const decimal=x=>typeof x==='string'&&/^\d{1,10}(?:\.\d{1,9})?$/.test(x)&&Number(x)<=1e9;
const units=s=>{const [a,b='']=s.split('.');return BigInt(a)*1000000000n+BigInt(b.padEnd(9,'0'));};
const H=900000,DAY=86400000;
export const keys=['seq','at','receivedAt','brokerSeq','bid','ask'];
export function canonicalTick(t){
 require(exact(t,keys)&&time(t.seq)&&time(t.at)&&(t.receivedAt===null||time(t.receivedAt))&&(t.brokerSeq===null||time(t.brokerSeq))&&decimal(t.bid)&&decimal(t.ask)&&units(t.bid)>0n&&units(t.ask)>=units(t.bid),'TICK_SCHEMA');
 return JSON.stringify(Object.fromEntries(keys.map(k=>[k,t[k]])));
}
export class SourceQuality{
 #cfg;#session=0;#previous=null;#lastOpen=null;#stopped=false;#finished=false;#hash=createHash('sha256');#stats={ticks:0,sameMillisecond:0,outsideSession:0,gapCount:0,gapMillis:0,maxGapMillis:0,missingReceipt:0,missingBrokerSequence:0,brokerSequenceJumps:0,exactOpenBoundaries:0};#expected=0;
 constructor(c){
  require(exact(c,['source','symbol','start','end','sessions','calendarSha256','maxGapMs','brokerSequenceMode'])&&['SYNTHETIC','ICM_DEMO_CLAIMED'].includes(c.source)&&['EUR/USD','GBP/USD','XAU/USD'].includes(c.symbol)&&time(c.start)&&time(c.end)&&c.start%H===0&&c.end-c.start===120*DAY&&hex(c.calendarSha256)&&time(c.maxGapMs)&&c.maxGapMs>0&&c.maxGapMs<=2000&&['UNAVAILABLE','MONOTONIC','CONTIGUOUS'].includes(c.brokerSequenceMode)&&Array.isArray(c.sessions)&&c.sessions.length>0&&c.sessions.length<=10000,'CONFIG');
  let end=c.start;for(const s of c.sessions){require(exact(s,['start','end'])&&time(s.start)&&time(s.end)&&s.start>=end&&s.start<s.end&&s.end<=c.end,'SESSION');end=s.end;this.#expected+=Math.max(0,Math.ceil(s.end/H)-Math.ceil(s.start/H));}
  this.#cfg=structuredClone(c);Object.freeze(this);
 }
 #gap(n){if(n>this.#cfg.maxGapMs){this.#stats.gapCount++;this.#stats.gapMillis+=n;this.#stats.maxGapMillis=Math.max(this.#stats.maxGapMillis,n);}}
 #close(){const s=this.#cfg.sessions[this.#session];this.#gap(this.#lastOpen===null?s.end-s.start:s.end-this.#lastOpen);this.#lastOpen=null;this.#session++;}
 push(t){
  require(!this.#stopped&&!this.#finished,'STOPPED');
  try{
   const line=canonicalTick(t),p=this.#previous,c=this.#cfg;
   require(t.at>=c.start&&t.at<c.end,'OUTSIDE_WINDOW');
   require(p?t.seq===p.seq+1&&t.at>=p.at:t.seq===0,'CAPTURE_SEQUENCE');
   require(t.receivedAt===null||t.receivedAt>=t.at,'RECEIPT_BEFORE_SOURCE');
   if(p){require((p.receivedAt===null)===(t.receivedAt===null),'MIXED_RECEIPT_MODE');if(t.receivedAt!==null)require(t.receivedAt>=p.receivedAt,'RECEIPT_ORDER');}
   if(c.brokerSequenceMode==='UNAVAILABLE')require(t.brokerSeq===null,'UNDECLARED_BROKER_SEQUENCE');
   else {require(t.brokerSeq!==null,'BROKER_SEQUENCE_MISSING');if(p){require(t.brokerSeq>p.brokerSeq,'BROKER_SEQUENCE_ORDER');if(t.brokerSeq!==p.brokerSeq+1){this.#stats.brokerSequenceJumps++;require(c.brokerSequenceMode!=='CONTIGUOUS','BROKER_SEQUENCE_GAP');}}}
   this.#stats.ticks++;if(p&&t.at===p.at)this.#stats.sameMillisecond++;
   if(t.receivedAt===null)this.#stats.missingReceipt++;if(t.brokerSeq===null)this.#stats.missingBrokerSequence++;
   while(this.#session<c.sessions.length&&t.at>=c.sessions[this.#session].end)this.#close();
   const s=c.sessions[this.#session];
   if(!s||t.at<s.start)this.#stats.outsideSession++;
   else {this.#gap(t.at-(this.#lastOpen??s.start));if(t.at%H===0&&this.#lastOpen!==t.at)this.#stats.exactOpenBoundaries++;this.#lastOpen=t.at;}
   this.#hash.update(line+'\n');this.#previous={...t};return Object.freeze({...t});
  }catch(e){this.#stopped=true;throw e;}
 }
 finish(){
  require(!this.#stopped&&!this.#finished,'STOPPED');this.#finished=true;
  while(this.#session<this.#cfg.sessions.length)this.#close();
  const s=this.#stats,blockers=['SOURCE_PROVENANCE_UNVERIFIED','CALENDAR_PROVENANCE_UNVERIFIED'];
  if(!s.ticks)blockers.push('EMPTY_SOURCE');if(this.#expected!==s.exactOpenBoundaries)blockers.push('MISSING_EXACT_OPEN_BOUNDARIES');if(s.gapCount)blockers.push('OPEN_SESSION_GAPS');if(s.outsideSession)blockers.push('OUTSIDE_SESSION_QUOTES');if(s.missingReceipt)blockers.push('LATENCY_UNOBSERVED');if(s.missingBrokerSequence)blockers.push('BROKER_SEQUENCE_UNOBSERVED');if(s.brokerSequenceJumps)blockers.push('BROKER_SEQUENCE_JUMPS_UNVERIFIED');
  return {status:'HOLD',...s,expectedOpenBoundaries:this.#expected,missingOpenBoundaries:this.#expected-s.exactOpenBoundaries,calendarSha256:this.#cfg.calendarSha256,calendarIntervalsSha256:createHash('sha256').update(JSON.stringify(this.#cfg.sessions)).digest('hex'),configSha256:createHash('sha256').update(JSON.stringify(this.#cfg)).digest('hex'),normalizedSha256:this.#hash.digest('hex'),blockers,qualified:false,ordersAuthorized:false};
 }
}
