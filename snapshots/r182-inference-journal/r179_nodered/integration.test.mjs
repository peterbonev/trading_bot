import test from 'node:test';
import assert from 'node:assert/strict';
import {spawn} from 'node:child_process';
import {randomBytes} from 'node:crypto';
import {mkdtemp,cp,rm} from 'node:fs/promises';
import {tmpdir} from 'node:os';
import {join,dirname} from 'node:path';
import {fileURLToPath} from 'node:url';
import {setTimeout as delay} from 'node:timers/promises';
const here=dirname(fileURLToPath(import.meta.url));
const root=dirname(here);
const token=randomBytes(32).toString('hex');
const env={...process.env,R179_INTERNAL_TOKEN:token,R179_PORT:'17901',R179_NR_PORT:'17902',R179_FIXTURE:'1'};
const api='http://127.0.0.1:17901',nr='http://127.0.0.1:17902';
async function call(base,path,data,auth=true){
 const r=await fetch(base+path,{method:data===undefined?'GET':'POST',headers:{...(auth?{Authorization:'Bearer '+token}:{}),'Content-Type':'application/json'},body:data===undefined?undefined:JSON.stringify(data),signal:AbortSignal.timeout(6000)});
 return {code:r.status,body:await r.json()};
}
async function wait(base,path){for(let i=0;i<80;i++){try{const r=await call(base,path,base===nr?{}:undefined);if(r.code===200||r.code===400)return;}catch{}await delay(100);}throw Error('STARTUP_TIMEOUT');}
test('real Node-RED and FXCM shadow service HTTP integration',async()=>{
 const dir=await mkdtemp(join(tmpdir(),'r179-nr-'));let children=[];let logs='';
 try{
  for(const name of ['flows.json','settings.cjs'])await cp(join(here,name),join(dir,name));
  const launch=(args,e=env)=>{const p=spawn(process.execPath,args,{env:e,stdio:['ignore','pipe','pipe']});children.push(p);for(const stream of [p.stdout,p.stderr])stream.on('data',x=>{logs=(logs+x.toString()).slice(-4000);});return p;};
  launch([join(here,'service.mjs')]);await wait(api,'/status');
  launch([join(here,'node_modules/node-red/red.js'),'--userDir',dir,'--settings',join(dir,'settings.cjs')]);await wait(nr,'/candidate');
  let s=await call(api,'/status');assert.equal(s.body.mode,'FIXTURE');assert.equal(s.body.brokerConnected,false);assert.equal(s.body.ordersEnabled,false);
  assert.equal((await call(api,'/fixture/candidate',{},false)).code,401);
  assert.equal((await call(nr,'/candidate',{},false)).code,401);
  assert.equal((await call(nr,'/candidate',{})).code,400);
  const {body:{id}}=await call(api,'/fixture/candidate',{});
  assert.equal((await call(api,'/decision',{id})).code,409);
  const [a,b]=await Promise.all([call(nr,'/candidate',{id}),call(nr,'/candidate',{id})]);
  assert.deepEqual([a.code,b.code].sort(),[200,409]);
  const opened=a.code===200?a:b;
  assert.equal(opened.body.status,'FIXTURE_SHADOW_OPEN');assert.equal(opened.body.fixture,true);
  assert.equal(opened.body.plan.qty,200);assert.ok(opened.body.plan.riskUsd<=.25);assert.equal(opened.body.ordersEnabled,false);
  assert.equal((await call(nr,'/candidate',{id})).code,409);
  const exit=await call(api,'/fixture/exit',{});assert.equal(exit.body.reason,'TARGET');assert.ok(exit.body.pnl>0);assert.equal(exit.body.fixture,true);
  const {body:{id:second}}=await call(api,'/fixture/candidate',{});
  assert.equal((await call(api,'/kill-switch',{})).body.status,'DISABLED');
  assert.equal((await call(nr,'/candidate',{id:second})).code,409);
  assert.equal((await call(api,'/status')).body.disabled,true);
  console.log('REAL_NODE_RED_PASS: authorization, malformed event, unclaimed decision, duplicate concurrency, shadow admission, bid-side exit, kill switch');
  // Stop fixture service and independently start non-fixture service, proving no artificial trading admission.
  children[0].kill('SIGTERM');await new Promise(r=>children[0].once('exit',r));
  launch([join(here,'service.mjs')],{...env,R179_FIXTURE:'0'});await wait(api,'/status');
  s=await call(api,'/status');assert.equal(s.body.mode,'UNQUALIFIED');assert.equal(s.body.disabled,true);
  assert.equal((await call(api,'/fixture/candidate',{})).code,403);assert.equal((await call(nr,'/candidate',{id})).code,409);
  console.log('NON_FIXTURE_FAIL_CLOSED_PASS');
 }catch(e){console.error(logs);throw e;}
 finally{for(const p of children)if(p.exitCode===null&&p.signalCode===null)p.kill('SIGTERM');await Promise.all(children.map(p=>p.exitCode!==null||p.signalCode!==null?Promise.resolve():new Promise(r=>p.once('exit',r))));await rm(dir,{recursive:true,force:true});}
});
