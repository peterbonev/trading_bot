import {FxcmDemo} from './adapter.mjs';
import {readFileSync} from 'node:fs';
function env(name){
 if(process.env[name])return process.env[name];
 try{const row=readFileSync('/home/user/.env','utf8').split(/\r?\n/).find(x=>x.startsWith(name+'='));return row?.slice(name.length+1).replace(/^(['"])(.*)\1$/,'$2');}catch{return undefined;}
}
const user=env('FXCM_DEMO_USERNAME'),pass=env('FXCM_DEMO_PASSWORD');
if(!user||!pass){console.log('FXCM_DEMO_CREDENTIALS_REQUIRED');process.exitCode=2;}
else{
 let client;
 try{const mod=await import('@gehtsoft/forex-connect-lite-node');const sdk=mod.FXConnectLiteSessionFactory?mod:mod.default;
 client=new FxcmDemo(sdk);await client.login(user,pass);
 console.log('DEMO_LOGIN_PASS');const accounts=await client.accountInfo();console.log('ACCOUNT_COUNT',accounts.length);
 for(const a of accounts){const {id,...safe}=a;console.log('ACCOUNT',JSON.stringify(safe));console.log('CONSTRAINTS',JSON.stringify(await client.instrumentConstraints(id)));}
 console.log('SNAPSHOTS',JSON.stringify(await client.snapshots()));
 }catch(e){console.log('DEMO_HOLD',e.code==='ERR_MODULE_NOT_FOUND'?'SDK_NOT_INSTALLED':/^[A-Z_]+$/.test(e.message)?e.message:'SDK_OR_TRANSPORT_ERROR');process.exitCode=2;}
 finally{if(client)try{client.close();}catch{}}
}
