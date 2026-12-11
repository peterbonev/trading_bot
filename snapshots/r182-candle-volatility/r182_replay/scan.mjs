/** Local normalized tick file -> separate frozen candidate/evidence artifacts. */
import fs from 'node:fs';
import path from 'node:path';
import {createHash} from 'node:crypto';
import {createInterface} from 'node:readline';
import {pathToFileURL} from 'node:url';
import {CandidateReplay} from './replay.mjs';
export async function* normalizedTicks(input,digest){
 const stream=fs.createReadStream(input);stream.on('data',b=>digest.update(b));
 const lines=createInterface({input:stream,crlfDelay:Infinity});
 try{
  for await(const line of lines){
   if(line.length>256)throw Error('LINE_LIMIT');
   const t=JSON.parse(line);
   // Canonical normalized JSONL prevents ambiguous duplicate keys and hidden fields.
   if(JSON.stringify({at:t?.at,bid:t?.bid,ask:t?.ask})!==line)throw Error('NORMALIZED_JSONL_REQUIRED');
   yield t;
  }
 }finally{lines.close();stream.destroy();}
}
export async function scanFile(config,input){
 config=structuredClone(config);
 const r=new CandidateReplay(config),digest=createHash('sha256'),entries=[];
 for await(const t of normalizedTicks(input,digest)){
  const x=r.push(t);if(x){entries.push(x);if(entries.length>10000)throw Error('COHORT_LIMIT');}
 }
 if(!r.audit().ticks)throw Error('EMPTY_INPUT');
 return {cohort:entries.map(x=>x.row),evidence:entries.map(({row,...x})=>({id:row.id,...x})),audit:{...r.audit(),rawSha256:digest.digest('hex'),config,qualification:'HOLD_SOURCE_PROVENANCE'}};
}
function write(p,obj){fs.writeFileSync(p,JSON.stringify(obj,null,2)+'\n',{flag:'wx',mode:0o600});}
async function main(){
 const [config,input,output]=process.argv.slice(2);if(!config||!input||!output||process.argv.length!==5)throw Error('USAGE: node scan.mjs config.json ticks.jsonl new_output_dir');
 const r=await scanFile(JSON.parse(fs.readFileSync(config,'utf8')),input);
 fs.mkdirSync(output,{mode:0o700});
 write(path.join(output,'cohort.json'),r.cohort);write(path.join(output,'evidence.json'),r.evidence);write(path.join(output,'audit.json'),r.audit);
 // No COMPLETE marker until all output writes succeed.
 write(path.join(output,'COMPLETE.json'),{qualified:false,ordersAuthorized:false,rawSha256:r.audit.rawSha256});
 console.log(JSON.stringify({status:'SCAN_COMPLETE_UNQUALIFIED',...r.audit}));
}
if(process.argv[1]&&pathToFileURL(path.resolve(process.argv[1])).href===import.meta.url)main().catch(e=>{console.error('HOLD',e.message);process.exitCode=2;});
