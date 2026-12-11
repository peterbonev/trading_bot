/** R180: calculated technical evidence, fixture-only orchestration. HyperROOT deferred. */
import http from 'node:http';
import {randomUUID,timingSafeEqual} from 'node:crypto';
import {admitSol,MODEL} from '../r178_fxcm/strategy.mjs';
import {SessionGate,shadowExit} from '../r178_fxcm/core.mjs';
import {fixtureCandidate} from './fixture.mjs';
const token=process.env.R179_INTERNAL_TOKEN;
if(!token||token.length<32)throw Error('INTERNAL_TOKEN_REQUIRED');
const fixture=process.env.R179_FIXTURE==='1';
const port=Number(process.env.R179_PORT||17901);
const gate=new SessionGate(), pending=new Map(), terminal=new Map();
let virtualEquity=100,position=null,disabled=true;
const MAX_PENDING=64, TTL=15000;
function authorized(req){
 const a=Buffer.from(req.headers.authorization||''),b=Buffer.from('Bearer '+token);
 return a.length===b.length&&timingSafeEqual(a,b);
}
function send(res,status,value){res.writeHead(status,{'Content-Type':'application/json','Cache-Control':'no-store'});res.end(JSON.stringify(value));}
async function body(req){
 let chunks=[],n=0;
 for await(const c of req){n+=c.length;if(n>32768)throw Error('BODY_LIMIT');chunks.push(c);}
 const x=JSON.parse(Buffer.concat(chunks).toString());if(!x||typeof x!=='object'||Array.isArray(x))throw Error('BODY_SCHEMA');return x;
}
function finish(id,result){
 pending.delete(id);terminal.set(id,result);
 if(terminal.size>4096)terminal.delete(terminal.keys().next().value);
 return result;
}
function expire(now){for(const [id,p] of pending)if(now>=p.expiresAt)finish(id,{status:'EXPIRED'});}
function seedFixture(direction){
 const f=fixtureCandidate(direction);
 // Historical synthetic bars are never represented as fresh broker data.
 // The virtual session uses an explicitly synthetic receipt-time quote.
 const now=Date.now(),epoch=gate.transition('CONNECTED');
 gate.accountUpdate({currency:'USD',equity:100,usableMargin:100},epoch);
 const q={...f.quote,at:now,synthetic:true};
 gate.quoteUpdate(q,epoch,now);
 return {q,evidence:f.evidence,proposed:f.proposed,instrument:{symbol:q.symbol,minQty:100,stepQty:100,maxQty:10000,usdPerPriceUnit:1,marginUsdPerQty:.04,roundTripFeeUsdPerQty:.000005},stop:f.plan.stop,target:f.plan.target};
}
const server=http.createServer(async(req,res)=>{
 if(!authorized(req))return send(res,401,{error:'UNAUTHORIZED'});
 try{
  const path=new URL(req.url,'http://127.0.0.1').pathname,now=Date.now();
  expire(now);
  if(req.method==='GET'&&path==='/status')return send(res,200,{mode:fixture?'FIXTURE':'UNQUALIFIED',brokerConnected:fixture?false:gate.state==='CONNECTED',fixtureSession:fixture&&gate.state==='CONNECTED',disabled,pending:pending.size,position:!!position,virtualEquity,model:MODEL,ordersEnabled:false});
  if(req.method!=='POST')return send(res,404,{error:'NOT_FOUND'});
  const data=await body(req);
  if(path==='/kill-switch'){disabled=true;gate.transition('DISCONNECTED');for(const id of pending.keys())finish(id,{status:'DISABLED'});return send(res,200,{status:'DISABLED',ordersEnabled:false});}
  if(path==='/fixture/candidate'){
   if(!fixture)return send(res,403,{error:'FIXTURE_DISABLED'});
   if(position||pending.size)return send(res,409,{error:'BUSY'});
   const direction=data.direction??1;if(![1,-1].includes(direction))return send(res,400,{error:'INVALID_DIRECTION'});
   const f=seedFixture(direction),proposed=f.proposed;
   disabled=false;const id=randomUUID();pending.set(id,{...f,proposed,epoch:gate.epoch,expiresAt:Date.now()+TTL,claimed:false});
   return send(res,200,{id,source:'SYNTHETIC_CALCULATED_INDICATORS',direction:proposed.direction,tiers:proposed.tiers});
  }
  if(path==='/fixture/exit'){
   if(!fixture||!position)return send(res,409,{error:'NO_FIXTURE_POSITION'});
   const q={symbol:position.symbol,bid:position.direction===1?position.target:position.target-.00001,ask:position.direction===1?position.target+.00001:position.target,at:Date.now()};
   const exit=shadowExit(position,q,Date.now());if(!exit)throw Error('FIXTURE_EXIT');
   virtualEquity+=exit.pnl;position=null;return send(res,200,{...exit,virtualEquity,fixture:true});
  }
  if(!['/candidate/claim','/candidate/evaluate','/decision'].includes(path))return send(res,404,{error:'NOT_FOUND'});
  if(typeof data.id!=='string')return send(res,400,{error:'ID_REQUIRED'});
  if(terminal.has(data.id))return send(res,409,{error:'ALREADY_TERMINAL',result:terminal.get(data.id)});
  const p=pending.get(data.id);
  if(!p||disabled||p.epoch!==gate.epoch||Date.now()>=p.expiresAt||!gate.ready(p.q.symbol,Date.now()))return send(res,409,{error:'NOT_ADMISSIBLE'});
  if(path==='/candidate/claim'){
   if(p.claimed)return send(res,409,{error:'ALREADY_CLAIMED'});
   p.claimed=true;return send(res,200,{id:data.id,model:MODEL,expiresAt:p.expiresAt,fixture});
  }
  if(!p.claimed)return send(res,409,{error:'NOT_CLAIMED'});
  if(path==='/candidate/evaluate'){
   if(p.evaluated)return send(res,409,{error:'ALREADY_EVALUATED'});
   if(!fixture)return send(res,503,{error:'SOL_AND_BROKER_NOT_QUALIFIED'});
   // Deliberately fake inference, never call OpenAI. Decision cannot be supplied by Node-RED.
   p.evaluated={model:MODEL,decision:'APPROVE',decisionAt:Date.now(),fixture:true};
   return send(res,200,{id:data.id,...p.evaluated});
  }
  if(!p.evaluated)return send(res,409,{error:'NOT_EVALUATED'});
  if(position)return send(res,409,{error:'POSITION_BUSY'});
  const plan=admitSol({candidate:p.proposed,model:p.evaluated.model,decision:p.evaluated.decision,decisionAt:p.evaluated.decisionAt,now:Date.now(),qualified:fixture,planInput:{account:gate.account,instrument:p.instrument,quote:gate.quotes.get(p.q.symbol),stop:p.stop,target:p.target,virtualEquity}});
  if(plan.admitted)position=plan;
  return send(res,200,finish(data.id,{status:plan.admitted?'FIXTURE_SHADOW_OPEN':'REJECTED',plan,fixture,ordersEnabled:false}));
 }catch(e){return send(res,400,{error:'INVALID_REQUEST'});}
});
server.listen(port,'127.0.0.1',()=>console.log('R180_READY',port,fixture?'FIXTURE':'UNQUALIFIED'));
