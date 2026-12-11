/** R181: bounded read-only cTrader FIX 4.4 Logon probe; not a full session engine. */
import tls from 'node:tls';
export const SOH='\x01';
const prefix=Buffer.from('8=FIX.4.4\x019=');
const MAX=65536;
const val=v=>{if(typeof v!=='string'||!v.length||!/^[\x20-\x7e]+$/.test(v))throw Error('INVALID_FIELD');return v;};
const sum=b=>[...b].reduce((s,x)=>(s+x)%256,0).toString().padStart(3,'0');
export function encode(fields){
 const body=Buffer.from(fields.map(([k,v])=>{if(!Number.isInteger(k)||k<=0||[8,9,10].includes(k))throw Error('INVALID_TAG');return k+'='+val(String(v))+SOH;}).join(''),'ascii');
 const data=Buffer.concat([prefix,Buffer.from(String(body.length)+SOH),body]);
 return Buffer.concat([data,Buffer.from('10='+sum(data)+SOH)]);
}
export function decode(buffer){
 if(buffer.length>MAX)throw Error('FRAME_LIMIT');
 if(buffer.length<prefix.length)return null;
 if(!buffer.subarray(0,prefix.length).equals(prefix))throw Error('BEGIN_STRING');
 const sep=buffer.indexOf(1,prefix.length);if(sep<0)return null;
 const n=buffer.subarray(prefix.length,sep).toString('ascii');
 if(!/^\d{1,5}$/.test(n)||Number(n)<1)throw Error('BODY_LENGTH');
 const end=sep+1+Number(n),total=end+7;
 if(total>MAX)throw Error('FRAME_LIMIT');if(buffer.length<total)return null;
 const trailer=buffer.subarray(end,total).toString('ascii');
 if(!/^10=\d{3}\x01$/.test(trailer)||trailer.slice(3,6)!==sum(buffer.subarray(0,end)))throw Error('CHECKSUM');
 const body=buffer.subarray(sep+1,end).toString('ascii');
 if(!body.endsWith(SOH))throw Error('BODY_BOUNDARY');
 const fields=body.slice(0,-1).split(SOH).map(s=>{const i=s.indexOf('=');if(i<1||!/^\d+$/.test(s.slice(0,i)))throw Error('BAD_TAG');return [Number(s.slice(0,i)),s.slice(i+1)];});
 return {fields,rest:buffer.subarray(total)};
}
export function config(e){
 const names=['HOST','PORT','SENDER_COMP_ID','TARGET_COMP_ID','USERNAME','PASSWORD'];
 if(names.some(k=>!e['ICM_FIX_PRICE_'+k]))throw Error('PRICE_CREDENTIALS_REQUIRED');
 const get=k=>val(e['ICM_FIX_PRICE_'+k]);
 const host=get('HOST'),port=Number(get('PORT')),sender=get('SENDER_COMP_ID'),target=get('TARGET_COMP_ID'),username=get('USERNAME'),password=get('PASSWORD');
 const senderSub=e.ICM_FIX_PRICE_SENDER_SUB_ID||'R181PROBE',targetSub=e.ICM_FIX_PRICE_TARGET_SUB_ID||'QUOTE';
 if(!/^[a-zA-Z0-9.-]+$/.test(host)||!Number.isInteger(port)||port<1||port>65535||!/^demo\.[^.]+\.\d+$/.test(sender)||sender.split('.').at(-1)!==username||target!=='CSERVER'||targetSub!=='QUOTE')throw Error('DEMO_PRICE_ONLY');
 return {host,port,sender,target,username,password,senderSub:val(senderSub),targetSub};
}
const utc=()=>new Date().toISOString().replace(/-/g,'').replace('T','-').replace('Z','');
export function logon(c){return encode([[35,'A'],[49,c.sender],[56,c.target],[34,1],[52,utc()],[57,c.targetSub],[50,c.senderSub],[98,0],[108,30],[141,'Y'],[553,c.username],[554,c.password]]);}
export function verifyLogon(fields,c){
 const m=new Map(fields);
 for(const tag of [35,49,56,34,50,57])if(fields.filter(x=>x[0]===tag).length!==1)throw Error('SESSION_HEADER');
 if(m.get(49)!==c.target||m.get(56)!==c.sender||m.get(50)!==c.targetSub||m.get(57)!==c.senderSub||m.get(34)!=='1')throw Error('SESSION_IDENTITY');
 if(m.get(35)!=='A')throw Error('LOGON_REJECTED');
 return true;
}
export async function probe(c){
 return new Promise((resolve,reject)=>{
  let bytes=Buffer.alloc(0),settled=false;
  const s=tls.connect({host:c.host,port:c.port,servername:c.host,rejectUnauthorized:true,minVersion:'TLSv1.2'});
  const timer=setTimeout(()=>finish(Error('PROBE_TIMEOUT')),12000);
  function finish(err){if(settled)return;settled=true;clearTimeout(timer);s.destroy();err?reject(err):resolve('DEMO_PRICE_LOGON_PASS');}
  s.once('secureConnect',()=>{try{s.write(logon(c));}catch{finish(Error('LOGON_BUILD'));}});
  s.on('data',chunk=>{try{bytes=Buffer.concat([bytes,chunk]);const x=decode(bytes);if(!x)return;verifyLogon(x.fields,c);s.end(encode([[35,'5'],[49,c.sender],[56,c.target],[34,2],[52,utc()],[57,c.targetSub],[50,c.senderSub]]),()=>finish());}catch(e){finish(e);}});
  s.once('error',()=>finish(Error('TLS_OR_SOCKET_FAILURE')));
  s.once('close',()=>finish(Error('SESSION_CLOSED')));
 });
}
