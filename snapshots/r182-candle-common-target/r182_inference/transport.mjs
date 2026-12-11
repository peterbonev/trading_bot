/** R182E: durable reservation journal + single-request Responses transport. Linux only. */
import fs from 'node:fs';
import path from 'node:path';
import http from 'node:http';
import https from 'node:https';
import {isDeepStrictEqual} from 'node:util';
import {requestFor,OfflineSol,MODEL} from '../r182_sol/sol_boundary.mjs';
const {O_NOFOLLOW,O_RDONLY,O_WRONLY,O_APPEND,O_CREAT,O_EXCL,O_DIRECTORY}=fs.constants;
export const INPUT=8192, OUTPUT=2048, TOKENS=INPUT+OUTPUT;
const MAX=1024*1024, int=x=>Number.isSafeInteger(x)&&x>=0;
const exact=(x,keys)=>x&&typeof x==='object'&&!Array.isArray(x)&&Object.keys(x).length===keys.length&&keys.every(k=>Object.hasOwn(x,k));
function policyCheck(p){
 if(!exact(p,['mode','model','maxCalls','maxTokens','maxNanoUsd','inputNanoUsd','outputNanoUsd','expiresAt'])||!['MOCK','PAID_SYNTHETIC'].includes(p.mode)||p.model!==MODEL||![p.maxCalls,p.maxTokens,p.maxNanoUsd,p.inputNanoUsd,p.outputNanoUsd,p.expiresAt].every(int)||p.maxCalls>100||p.maxTokens>100*TOKENS||p.maxNanoUsd>1e11||p.inputNanoUsd<2500||p.inputNanoUsd>1e6||p.outputNanoUsd<10000||p.outputNanoUsd>1e6)throw Error('POLICY');
 return p;
}
const cost=(p,i=INPUT,o=OUTPUT)=>i*p.inputNanoUsd+o*p.outputNanoUsd;
function privateStat(s,dir){if(!(dir?s.isDirectory():s.isFile())||s.uid!==process.getuid()||(s.mode&0o077)!==0||(!dir&&s.nlink!==1))throw Error('PRIVATE_STATE');}
function directory(d){if(!path.isAbsolute(d)||path.resolve(d)!==d||fs.realpathSync(d)!==d)throw Error('DIRECTORY');privateStat(fs.lstatSync(d),true);}
function syncDir(d){const fd=fs.openSync(d,O_RDONLY|O_DIRECTORY|O_NOFOLLOW);try{fs.fsyncSync(fd);}finally{fs.closeSync(fd);}}
function write(fd,x){fs.writeFileSync(fd,JSON.stringify(x)+'\n');fs.fsyncSync(fd);}
// Explicit, one-time creation. Never silently recreates missing state.
export function initializeJournal(d,p){policyCheck(p);if(!path.isAbsolute(d)||path.resolve(d)!==d||fs.realpathSync(path.dirname(d))!==path.dirname(d))throw Error('DIRECTORY');fs.mkdirSync(d,{mode:0o700});directory(d);const fd=fs.openSync(path.join(d,'journal.jsonl'),O_WRONLY|O_CREAT|O_EXCL|O_NOFOLLOW,0o600);try{write(fd,{kind:'POLICY',policy:p});}finally{fs.closeSync(fd);}syncDir(d);syncDir(path.dirname(d));}
function read(d){
 directory(d);const fd=fs.openSync(path.join(d,'journal.jsonl'),O_RDONLY|O_NOFOLLOW);let raw;
 try{const s=fs.fstatSync(fd);privateStat(s,false);if(s.size>MAX)throw Error('JOURNAL_LIMIT');raw=fs.readFileSync(fd,'utf8');}finally{fs.closeSync(fd);}
 if(!raw.endsWith('\n'))throw Error('JOURNAL_TORN');const rows=raw.slice(0,-1).split('\n').map(l=>JSON.parse(l));
 if(!exact(rows[0],['kind','policy'])||rows[0].kind!=='POLICY')throw Error('JOURNAL_HEADER');const p=policyCheck(rows[0].policy);
 let pending=null,attempts=0,reserved=0,stopped=false,observed=0;const keys=new Set();
 for(const row of rows.slice(1)){
  if(stopped)throw Error('AFTER_STOP');
  if(row.kind==='RESERVE'){
   if(pending||!exact(row,['kind','key','id'])||typeof row.key!=='string'||! /^(EUR\/USD|GBP\/USD|XAU\/USD):\d+$/.test(row.key)||typeof row.id!=='string'||! /^[0-9a-f]{64}$/.test(row.id)||keys.has(row.key))throw Error('RESERVATION');
   keys.add(row.key);pending=row;attempts++;reserved+=cost(p);if(attempts>p.maxCalls||attempts*TOKENS>p.maxTokens||reserved>p.maxNanoUsd)throw Error('JOURNAL_BUDGET');
  }else if(row.kind==='RESULT'){
   if(!pending||!exact(row,['kind','id','result','input','output'])||row.id!==pending.id||!['OK','FAILED'].includes(row.result)||![row.input,row.output].every(int)||row.input>INPUT||row.output>OUTPUT||row.result==='FAILED'&&(row.input!==0||row.output!==0))throw Error('RESULT');
   if(row.result==='FAILED')stopped=true;else observed+=cost(p,row.input,row.output);pending=null;
  }else throw Error('JOURNAL_RECORD');
 }
 return {p,keys,pending,attempts,reserved,observed,stopped};
}
function append(d,row){const fd=fs.openSync(path.join(d,'journal.jsonl'),O_WRONLY|O_APPEND|O_NOFOLLOW);try{privateStat(fs.fstatSync(fd),false);write(fd,row);}finally{fs.closeSync(fd);}}
export function journalStatus(d){const s=read(d);return {mode:s.p.mode,attempts:s.attempts,reservedTokens:s.attempts*TOKENS,reservedNanoUsd:s.reserved,estimatedReportedNanoUsd:s.observed,stopped:s.stopped||!!s.pending||fs.existsSync(path.join(d,'inflight.lock')),unresolved:!!s.pending,qualified:false,ordersAuthorized:false};}
function lock(d){directory(d);const f=path.join(d,'inflight.lock');const fd=fs.openSync(f,O_WRONLY|O_CREAT|O_EXCL|O_NOFOLLOW,0o600);try{fs.fsyncSync(fd);}finally{fs.closeSync(fd);}syncDir(d);return ()=>{fs.unlinkSync(f);syncDir(d);};}
function singlePost(mode,port,key,body,signal,timeoutMs){
 const payload=Buffer.from(JSON.stringify({...body,service_tier:'default'}));
 return new Promise((resolve,reject)=>{
  const client=mode==='MOCK'?http:https;
  const req=client.request({hostname:mode==='MOCK'?'127.0.0.1':'api.openai.com',port:mode==='MOCK'?port:443,path:'/v1/responses',method:'POST',agent:false,signal,headers:{'Content-Type':'application/json','Accept':'application/json','Content-Length':payload.length,...(mode==='PAID_SYNTHETIC'?{'Authorization':'Bearer '+key}:{})},...(mode==='PAID_SYNTHETIC'?{minVersion:'TLSv1.2',rejectUnauthorized:true}:{})},res=>{
   if(res.statusCode!==200||!/^application\/json(?:;|$)/i.test(res.headers['content-type']||'')){res.destroy();reject(Error('HTTP_RESPONSE'));return;}
   let size=0;const chunks=[];res.on('data',b=>{size+=b.length;if(size>MAX){res.destroy(Error('BODY_LIMIT'));return;}chunks.push(b);});res.on('error',reject);res.on('aborted',()=>reject(Error('RESPONSE_ABORT')));res.on('end',()=>{try{resolve(JSON.parse(Buffer.concat(chunks).toString('utf8')));}catch{reject(Error('JSON'));}});
  });
  const timer=setTimeout(()=>req.destroy(Error('TIMEOUT')),timeoutMs);req.once('close',()=>clearTimeout(timer));req.on('error',reject);req.end(payload);
 });
}
/** Caller must explicitly opt in, with separate immutable budget journal. */
export function makeTransport({dir,mode='DISABLED',approval,port,clock=Date.now,timeoutMs=4000}={}){
 if(mode==='DISABLED')return async()=>{throw Error('TRANSPORT_DISABLED');};
 if(!['MOCK','PAID_SYNTHETIC'].includes(mode)||typeof clock!=='function'||!int(timeoutMs)||timeoutMs<1||timeoutMs>4000||mode==='MOCK'&&(!int(port)||port<1||port>65535)||mode==='PAID_SYNTHETIC'&&(approval!=='AUTHORIZE_PAID_SYNTHETIC_INFERENCE'||port!==undefined))throw Error('TRANSPORT_CONFIG');
 return async(body,signal)=>{
  const now=clock();if(!body||typeof body.input!=='string'||Buffer.byteLength(body.input)>4096)throw Error('REQUEST');
  const {candidateId,...candidate}=JSON.parse(body.input);const canonical=requestFor(candidate,now);
  if(candidateId!==canonical.candidateId||!isDeepStrictEqual(body,canonical.body))throw Error('REQUEST_BINDING');
  if(signal?.aborted)throw Error('ABORTED');
  const key=mode==='PAID_SYNTHETIC'?process.env.OPENAI_API_KEY:undefined;
  if(mode==='PAID_SYNTHETIC'&&(!key||!/^\S+$/.test(key)))throw Error('API_KEY_REQUIRED');
  const unlock=lock(dir);let release=true;
  try{
   const s=read(dir),p=s.p;if(p.mode!==mode||s.stopped||s.pending||p.expiresAt<=Date.now()||s.keys.has(canonical.key)||s.attempts>=p.maxCalls||(s.attempts+1)*TOKENS>p.maxTokens||s.reserved+cost(p)>p.maxNanoUsd)throw Error('BUDGET_OR_STATE');
   if(signal?.aborted)throw Error('ABORTED');
   release=false;append(dir,{kind:'RESERVE',key:canonical.key,id:candidateId});
   let response;
   try{
    response=await singlePost(mode,port,key,canonical.body,signal,timeoutMs);
    if(mode==='PAID_SYNTHETIC'&&response.service_tier!=='default')throw Error('SERVICE_TIER');
    // Reuse the original strict response validator, with no second network call.
    const check=new OfflineSol({transport:()=>response,clock:()=>now,maxCalls:1,maxReservedTokens:TOKENS});const result=await check.evaluate(candidate);
    if(result.status!=='OFFLINE_DECISION')throw Error('RESPONSE_CONTRACT');
    append(dir,{kind:'RESULT',id:candidateId,result:'OK',input:result.usage.input,output:result.usage.output});
   }catch{append(dir,{kind:'RESULT',id:candidateId,result:'FAILED',input:0,output:0});release=true;throw Error('INFERENCE_HOLD');}
   release=true;return response;
  }finally{if(release)unlock();}
 };
}
