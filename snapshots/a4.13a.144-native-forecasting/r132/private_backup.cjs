'use strict';
// ProductOS project-scoped private object storage. Never publishes files.
const fs=require('node:fs');
const path=require('node:path');
const crypto=require('node:crypto');
const {parseEnv}=require('node:util');
const dns=require('node:dns');dns.setDefaultResultOrder('ipv6first');
const sha=bytes=>crypto.createHash('sha256').update(bytes).digest('hex');
function config(file){
  const fd=fs.openSync(file,fs.constants.O_RDONLY|fs.constants.O_NOFOLLOW|fs.constants.O_NONBLOCK);
  try{
    const st=fs.fstatSync(fd);
    if(!st.isFile()||st.uid!==process.getuid()||(st.mode&0o077)||st.nlink!==1||st.size>65536)throw Error('private configuration required');
    const e=parseEnv(fs.readFileSync(fd,'utf8'));
    const endpoint=new URL(e.PRODUCTOS_STORAGE_ENDPOINT);
    if(endpoint.protocol!=='https:'||!e.PRODUCTOS_STORAGE_TOKEN||!e.PRODUCTOS_STORAGE_PROJECT_ID)throw Error('storage config');
    return {endpoint:endpoint.href,token:e.PRODUCTOS_STORAGE_TOKEN,projectId:e.PRODUCTOS_STORAGE_PROJECT_ID};
  }finally{fs.closeSync(fd);}
}
function keyFor(bytes){return 'trading-research/sha256/'+sha(bytes)+'.bin';}
async function rpc(c,op,key){
  const r=await fetch(c.endpoint,{method:'POST',headers:{Authorization:'Bearer '+c.token,'Content-Type':'application/json'},body:JSON.stringify({projectId:c.projectId,op,path:key,contentType:'application/octet-stream',visibility:'private'}),redirect:'error',signal:AbortSignal.timeout(20000)});
  if(!r.ok)throw Error('storage RPC '+r.status);
  const x=await r.json();const u=new URL(x.url);
  if(u.protocol!=='https:')throw Error('non-HTTPS object URL');
  return u.href;
}
async function upload(c,bytes){
  const key=keyFor(bytes),url=await rpc(c,'put',key);
  const r=await fetch(url,{method:'PUT',headers:{'Content-Type':'application/octet-stream'},body:bytes,redirect:'error',signal:AbortSignal.timeout(30000)});
  if(!r.ok)throw Error('upload '+r.status);
  return key;
}
async function download(c,key){
  if(!/^trading-research\/sha256\/[a-f0-9]{64}\.bin$/.test(key))throw Error('invalid content address');
  const r=await fetch(await rpc(c,'get',key),{redirect:'error',signal:AbortSignal.timeout(30000)});
  if(!r.ok)throw Error('download '+r.status);
  const reader=r.body.getReader(), chunks=[];let total=0;
  try{for(;;){const {done,value}=await reader.read();if(done)break;total+=value.length;if(total>64*1024*1024)throw Error('object too large');chunks.push(Buffer.from(value));}}finally{await reader.cancel();}
  const b=Buffer.concat(chunks);
  if(keyFor(b)!==key)throw Error('object digest mismatch');
  return b;
}
async function main(){
  const [op,arg,dest]=process.argv.slice(2);
  const c=config(path.resolve(__dirname,'../.env'));
  if(op==='backup'&&arg&&!dest){
    const fd=fs.openSync(arg,fs.constants.O_RDONLY|fs.constants.O_NOFOLLOW|fs.constants.O_NONBLOCK);
    let bytes;try{const st=fs.fstatSync(fd);if(!st.isFile()||st.size>64*1024*1024)throw Error('unsupported file');bytes=fs.readFileSync(fd);}finally{fs.closeSync(fd);}
    const key=await upload(c,bytes),copy=await download(c,key);
    if(!bytes.equals(copy))throw Error('round trip mismatch');
    console.log('PRIVATE_BACKUP_VERIFIED',key,'bytes='+bytes.length);
  }else if(op==='restore'&&arg&&dest){
    const b=await download(c,arg);
    fs.writeFileSync(dest,b,{flag:'wx',mode:0o600});
    console.log('PRIVATE_RESTORE_VERIFIED',arg,'bytes='+b.length);
  }else throw Error('usage backup FILE | restore KEY NEWFILE');
}
module.exports={keyFor,sha,config,upload,download};
if(require.main===module)main().catch(e=>{console.error('PRIVATE_STORAGE_HOLD',e.message.match(/^(storage RPC|upload|download) \d+$/)?e.message:'verification or configuration failed');process.exitCode=2;});
