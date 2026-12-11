/** R182C offline Sol contract. No network, broker calls, or order authority. */
import {createHash} from 'node:crypto';
export const MODEL='gpt-6-sol'; // Historical project model ID; live availability unverified.
const SYMBOLS=['EUR/USD','GBP/USD','XAU/USD'];
const FRAMES={M5:300000,M15:900000,H1:3600000,H4:14400000};
const DECISIONS=Object.freeze(['APPROVE','REDUCE','REJECT']);
const REASONS=Object.freeze(['CONFLUENCE','UNCERTAIN','CONTRADICTION','INSUFFICIENT_EVIDENCE']);
const MAX_INPUT_BYTES=4096, MAX_OUTPUT=2048, TTL=15000;
const finite=x=>typeof x==='number'&&Number.isFinite(x);
const int=x=>Number.isSafeInteger(x)&&x>=0;
const exact=(x,keys)=>x&&typeof x==='object'&&!Array.isArray(x)&&Object.keys(x).length===keys.length&&keys.every(k=>Object.hasOwn(x,k));
const hold=reason=>({status:'HOLD',reason,qualified:false,ordersAuthorized:false});
function evidence(c,now){
 if(!exact(c,['source','symbol','asOf','direction','price','frames','m1'])||c.source!=='SYNTHETIC'||!SYMBOLS.includes(c.symbol)||![1,-1].includes(c.direction)||!int(now)||!int(c.asOf)||c.asOf%FRAMES.M15!==0||c.asOf>now||now-c.asOf>=TTL||!finite(c.price)||c.price<=0||!exact(c.frames,Object.keys(FRAMES)))throw Error('CANDIDATE');
 const m=c.m1;
 if(!exact(m,['at','close','bbLower','bbUpper'])||m.at!==c.asOf||m.close!==c.price||![m.close,m.bbLower,m.bbUpper].every(finite)||m.bbLower<=0||m.close<=m.bbLower||m.close>=m.bbUpper)throw Error('M1_BAND');
 const frames={};
 for(const [f,step] of Object.entries(FRAMES)){
  const x=c.frames[f];
  if(!exact(x,['at','regime','macd','roc','rsi','adx','di','momentum','R_stage','S_stage','bbLower','bbUpper'])||x.at!==Math.floor(c.asOf/step)*step||![-1,0,1].includes(x.regime)||![-1,0,1].includes(x.di)||![x.macd,x.roc,x.rsi,x.adx,x.momentum,x.bbLower,x.bbUpper].every(finite)||x.rsi<0||x.rsi>100||x.adx<0||x.adx>100||x.bbLower<=0||x.bbUpper<=x.bbLower||![x.R_stage,x.S_stage].every(v=>int(v)&&v<=3))throw Error('FRAME');
  if(f!=='M5'&&x.regime!==c.direction)throw Error('TREND');
  if(f!=='H4'&&(x.macd*c.direction<=0||x.roc*c.direction<=0||x.di!==c.direction||x.adx<20||x.momentum*c.direction<=0))throw Error('MOMENTUM');
  const tier=c.direction===1?x.R_stage:x.S_stage;
  if((f==='H4'||f==='H1')&&tier<1||f==='M15'&&tier<2)throw Error('FIBONACCI');
  frames[f]=Object.fromEntries(['at','regime','macd','roc','rsi','adx','di','momentum','R_stage','S_stage','bbLower','bbUpper'].map(k=>[k,x[k]]));
 }
 if(c.price<=frames.H1.bbLower||c.price>=frames.H1.bbUpper)throw Error('BAND');
 return {source:c.source,symbol:c.symbol,asOf:c.asOf,direction:c.direction,price:c.price,frames,m1:{at:m.at,close:m.close,bbLower:m.bbLower,bbUpper:m.bbUpper}};
}
const idFor=c=>createHash('sha256').update(JSON.stringify(c)).digest('hex');
export function requestFor(c,now){
 const data=evidence(c,now),candidateId=idFor(data);
 const input=JSON.stringify({candidateId,...data});
 if(Buffer.byteLength(input)>MAX_INPUT_BYTES)throw Error('INPUT_BYTES');
 const schema={type:'object',properties:{candidateId:{type:'string',enum:[candidateId]},decision:{type:'string',enum:DECISIONS},reason:{type:'string',enum:REASONS}},required:['candidateId','decision','reason'],additionalProperties:false};
 return {candidateId,asOf:data.asOf,key:data.symbol+':'+data.asOf,body:{model:MODEL,store:false,instructions:'Assess the supplied synthetic technical evidence only. APPROVE means no additional objection, REDUCE means uncertainty, REJECT means contradiction or insufficient evidence. No orders, sizing, price forecasts or tools. Return the bound candidate ID, decision and reason enum. When uncertain, do not approve.',input,max_output_tokens:MAX_OUTPUT,reasoning:{effort:'medium'},text:{format:{type:'json_schema',name:'sol_decision',strict:true,schema}}}};
}
function parseResponse(r,id,inputLimit){
 if(!r||r.status!=='completed'||r.model!==MODEL||r.error||r.incomplete_details||!Array.isArray(r.output))throw Error('RESPONSE');
 if(r.output.some(x=>!x||!['reasoning','message'].includes(x.type)))throw Error('OUTPUT_TYPE');
 const msgs=r.output.filter(x=>x.type==='message');
 if(msgs.length!==1||msgs[0].role!=='assistant'||msgs[0].status!=='completed'||!Array.isArray(msgs[0].content)||msgs[0].content.length!==1||msgs[0].content[0]?.type!=='output_text')throw Error('MESSAGE');
 const raw=msgs[0].content[0].text;
 if(typeof raw!=='string'||Buffer.byteLength(raw)>512)throw Error('TEXT');
 // Canonical simple object: disallow duplicate keys, escaped keys and nested values.
 const pairs=raw.match(/"(?:candidateId|decision|reason)"\s*:/g)||[];
 if(pairs.length!==3||new Set(pairs.map(x=>x.match(/"([^"]+)"/)[1])).size!==3||raw.includes('\\'))throw Error('JSON_KEYS');
 const d=JSON.parse(raw);
 if(!exact(d,['candidateId','decision','reason'])||d.candidateId!==id||!DECISIONS.includes(d.decision)||!REASONS.includes(d.reason)||d.decision==='APPROVE'&&d.reason!=='CONFLUENCE')throw Error('DECISION');
 const u=r.usage;
 if(!u||![u.input_tokens,u.output_tokens,u.total_tokens].every(int)||u.input_tokens>inputLimit||u.output_tokens>MAX_OUTPUT||u.total_tokens!==u.input_tokens+u.output_tokens)throw Error('USAGE');
 const rt=u.output_tokens_details?.reasoning_tokens;
 if(rt!==undefined&&(!int(rt)||rt>u.output_tokens))throw Error('REASONING_USAGE');
 return {decision:d.decision,reason:d.reason,usage:{input:u.input_tokens,output:u.output_tokens,total:u.total_tokens}};
}
/** Trusted test transport only. Reservations are never refunded; no automatic retries. */
export class OfflineSol{
 #seen=new Set();#busy=false;#used=0;#reserved=0;#stopped=false;
 constructor({transport,clock=Date.now,maxCalls=0,maxReservedTokens=0,inputReserve=8192,timeoutMs=5000}={}){
  if(typeof transport!=='function'||typeof clock!=='function'||![maxCalls,maxReservedTokens,inputReserve,timeoutMs].every(int)||maxCalls>100||inputReserve<1||inputReserve>100000||timeoutMs<1||timeoutMs>10000)throw Error('CONFIG');
  this.transport=transport;this.clock=clock;this.maxCalls=maxCalls;this.maxReservedTokens=maxReservedTokens;this.inputReserve=inputReserve;this.timeoutMs=timeoutMs;Object.freeze(this);
 }
 status(){return {attempts:this.#used,reservedTokens:this.#reserved,stopped:this.#stopped,busy:this.#busy,qualified:false,ordersAuthorized:false};}
 async evaluate(c){
  let req,started;try{started=this.clock();req=requestFor(c,started);}catch{return hold('INVALID_CANDIDATE');}
  if(this.#stopped||this.#busy)return hold('STOPPED_OR_BUSY');
  if(this.#seen.has(req.key))return hold('DUPLICATE');
  const reserve=this.inputReserve+MAX_OUTPUT;
  if(this.#used>=this.maxCalls||this.#reserved+reserve>this.maxReservedTokens)return hold('BUDGET');
  this.#seen.add(req.key);this.#used++;this.#reserved+=reserve;this.#busy=true;
  let timer;const controller=new AbortController();
  try{
   const response=await Promise.race([Promise.resolve().then(()=>this.transport(req.body,controller.signal)),new Promise((_,reject)=>{timer=setTimeout(()=>{controller.abort();reject(Error('TIMEOUT'));},this.timeoutMs);})]);
   const d=parseResponse(response,req.candidateId,this.inputReserve);
   const now=this.clock();if(!int(now)||now<started||now-req.asOf>=TTL)return hold('EXPIRED');
   return {status:'OFFLINE_DECISION',candidateId:req.candidateId,...d,qualified:false,ordersAuthorized:false};
  }catch{this.#stopped=true;return hold('TRANSPORT_OR_RESPONSE');}
  finally{clearTimeout(timer);this.#busy=false;}
 }
}
