/** Strict file audit; no timestamp synthesis, sorting, deduplication or orders. */
import fs from 'node:fs';
import path from 'node:path';
import {createHash} from 'node:crypto';
import {pathToFileURL} from 'node:url';
import {canonicalTick,SourceQuality} from './quality.mjs';
export async function auditFile(config,input){
 const quality=new SourceQuality(config),raw=createHash('sha256');let pending=Buffer.alloc(0);
 for await(const chunk of fs.createReadStream(input)){
  raw.update(chunk);const data=Buffer.concat([pending,chunk]);let start=0;
  for(let i=0;i<data.length;i++)if(data[i]===10){
   const b=data.subarray(start,i);if(b.length>512||!b.length)throw Error('LINE_LIMIT');
   const line=b.toString('utf8'),t=JSON.parse(line);if(!b.equals(Buffer.from(canonicalTick(t))))throw Error('NONCANONICAL_JSONL');
   quality.push(t);start=i+1;
  }
  pending=Buffer.from(data.subarray(start));if(pending.length>512)throw Error('LINE_LIMIT');
 }
 if(pending.length)throw Error('MISSING_FINAL_NEWLINE');
 return {...quality.finish(),rawSha256:raw.digest('hex')};
}
async function main(){
 const [cfg,input,out]=process.argv.slice(2);if(!cfg||!input||!out||process.argv.length!==5)throw Error('USAGE: node audit.mjs config.json ticks.jsonl new_audit.json');
 const r=await auditFile(JSON.parse(fs.readFileSync(cfg,'utf8')),input);fs.writeFileSync(out,JSON.stringify(r,null,2)+'\n',{flag:'wx',mode:0o600});console.log(JSON.stringify(r));
}
if(process.argv[1]&&pathToFileURL(path.resolve(process.argv[1])).href===import.meta.url)main().catch(e=>{console.error('HOLD',e.message);process.exitCode=2;});
