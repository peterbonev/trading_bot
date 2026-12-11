import test from 'node:test';
import assert from 'node:assert/strict';
import {spawn} from 'node:child_process';
import {randomBytes} from 'node:crypto';
import {mkdtemp,cp,rm} from 'node:fs/promises';
import {tmpdir} from 'node:os';
import {join,dirname} from 'node:path';
import {fileURLToPath} from 'node:url';
import {setTimeout as delay} from 'node:timers/promises';
const here=dirname(fileURLToPath(import.meta.url)),nrDir=join(here,'../r179_nodered');
const token=randomBytes(32).toString('hex');
const env={...process.env,R179_INTERNAL_TOKEN:token,R179_PORT:'17901',R179_NR_PORT:'17902',R179_FIXTURE:'1'};
const api='http://127.0.0.1:17901',nr='http://127.0.0.1:17902';
async function call(base,path,data){
 const r=await fetch(base+path,{method:data===undefined?'GET':'POST',headers:{Authorization:'Bearer '+token,'Content-Type':'application/json'},body:data===undefined?undefined:JSON.stringify(data),signal:AbortSignal.timeout(6000)});
 return {code:r.status,body:await r.json()};
}
async function wait(base,path){for(let i=0;i<80;i++){try{const r=await call(base,path,base===nr?{}:undefined);if([200,400].includes(r.code))return;}catch{}await delay(100);}throw Error('STARTUP_TIMEOUT');}
test('real Node-RED: calculated technical evidence through long and short risk admissions',async()=>{
 const dir=await mkdtemp(join(tmpdir(),'r180-nr-')),children=[];let logs='';
 try{
  for(const name of ['flows.json','settings.cjs'])await cp(join(nrDir,name),join(dir,name));
  const launch=(args,e=env)=>{const p=spawn(process.execPath,args,{env:e,stdio:['ignore','pipe','pipe']});children.push(p);for(const stream of [p.stdout,p.stderr])stream.on('data',x=>{logs=(logs+x.toString()).slice(-4000);});return p;};
  launch([join(here,'service.mjs')]);await wait(api,'/status');
  launch([join(nrDir,'node_modules/node-red/red.js'),'--userDir',dir,'--settings',join(dir,'settings.cjs')]);await wait(nr,'/candidate');
  for(const direction of [1,-1]){
   const c=await call(api,'/fixture/candidate',{direction});assert.equal(c.code,200);assert.equal(c.body.source,'SYNTHETIC_CALCULATED_INDICATORS');assert.equal(c.body.direction,direction);
   const id=c.body.id;
   const [a,b]=await Promise.all([call(nr,'/candidate',{id}),call(nr,'/candidate',{id})]);assert.deepEqual([a.code,b.code].sort(),[200,409]);
   const p=(a.code===200?a:b).body;assert.equal(p.status,'FIXTURE_SHADOW_OPEN');assert.equal(p.plan.direction,direction);assert.ok(p.plan.riskUsd<=.25);assert.ok(p.plan.marginUsd<=25);assert.equal(p.ordersEnabled,false);
   const x=await call(api,'/fixture/exit',{});assert.equal(x.code,200);assert.equal(x.body.reason,'TARGET');assert.ok(x.body.pnl>0);assert.equal(x.body.fixture,true);
   console.log('CALCULATED_FIXTURE_FLOW',direction,'TIERS',c.body.tiers.join('/'),'RISK',p.plan.riskUsd,'MARGIN',p.plan.marginUsd);
  }
  assert.equal((await call(api,'/status')).body.brokerConnected,false);
  assert.equal((await call(api,'/kill-switch',{})).body.status,'DISABLED');
  children[0].kill('SIGTERM');await new Promise(r=>children[0].once('exit',r));
  launch([join(here,'service.mjs')],{...env,R179_FIXTURE:'0'});await wait(api,'/status');
  assert.equal((await call(api,'/fixture/candidate',{direction:1})).code,403);assert.equal((await call(api,'/status')).body.disabled,true);
 }catch(e){console.error(logs);throw e;}
 finally{for(const p of children)if(p.exitCode===null&&p.signalCode===null)p.kill('SIGTERM');await Promise.all(children.map(p=>p.exitCode!==null||p.signalCode!==null?Promise.resolve():new Promise(r=>p.once('exit',r))));await rm(dir,{recursive:true,force:true});}
});
