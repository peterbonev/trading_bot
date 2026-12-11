/** Read-only offline journal handoff. No external service or API. */
import fs from 'node:fs';
import path from 'node:path';
import {createHash} from 'node:crypto';
import {prepareBinding,reconcileBound} from './journal_bridge.mjs';
const read=p=>JSON.parse(fs.readFileSync(p,'utf8'));
const write=(p,x)=>fs.writeFileSync(p,JSON.stringify(x,null,2)+'\n',{flag:'wx',mode:0o600});
const hashFile=p=>createHash('sha256').update(fs.readFileSync(p)).digest('hex');
async function main(){
 const [mode,manifest,binding,seals,out]=process.argv.slice(2);
 if(mode==='prepare'&&process.argv.length===5){write(binding,prepareBinding(read(manifest)));return;}
 if(mode!=='reconcile'||process.argv.length!==7)throw Error('USAGE: prepare manifest.json new-binding.json | reconcile manifest.json binding.json seals.json new-output-dir');
 const s=read(seals);if(!s||Object.keys(s).length!==3||!['journals','receipts','receiptsSha256'].every(k=>Object.hasOwn(s,k)))throw Error('SEALS_SCHEMA');
 const r=await reconcileBound({manifest:read(manifest),binding:read(binding),...s});
 fs.mkdirSync(out,{mode:0o700});const bundle=path.join(out,'bundle.json'),audit=path.join(out,'audit.json');write(bundle,r.bundle);write(audit,r.audit);
 write(path.join(out,'COMPLETE.json'),{bundleSha256:hashFile(bundle),auditSha256:hashFile(audit),qualified:false,ordersAuthorized:false});
}
main().catch(e=>{console.error('HOLD:',e.message);process.exitCode=2;});
