/** Canonical JSONL input; exclusive output file; no broker/network access. */
import {openSync,readSync,closeSync,readFileSync,writeFileSync} from 'node:fs';
import {canonicalTick} from '../r182_source/quality.mjs';
import {SYMBOLS} from '../r178_fxcm/core.mjs';
import {freeze} from './replay.mjs';
import {compare} from './compare.mjs';
const check=(x,m)=>{if(!x)throw Error(m);};
export function* readTicks(path){
 const fd=openSync(path,'r'),buf=Buffer.alloc(65536);let pending=Buffer.alloc(0);
 try{for(;;){const n=readSync(fd,buf,0,buf.length,null);if(!n)break;const all=Buffer.concat([pending,buf.subarray(0,n)]);let start=0;
  for(let i=0;i<all.length;i++)if(all[i]===10){const line=all.subarray(start,i);check(line.length>0&&line.length<=512,'LINE_SIZE');const t=JSON.parse(line.toString('utf8'));check(line.equals(Buffer.from(canonicalTick(t))),'NONCANONICAL_TICK');yield t;start=i+1;}
  pending=Buffer.from(all.subarray(start));check(pending.length<=512,'LINE_SIZE');
 }check(pending.length===0,'FINAL_NEWLINE');}finally{closeSync(fd);}
}
function json(p){return JSON.parse(readFileSync(p,'utf8'));}
function factory(files){check(Object.keys(files).length===3&&SYMBOLS.every(s=>typeof files[s]==='string'),'FILES');return ()=>Object.fromEntries(SYMBOLS.map(s=>[s,readTicks(files[s])]));}
function save(path,data){writeFileSync(path,JSON.stringify(data,null,2)+'\n',{flag:'wx',mode:0o600});}
if(process.argv[1]&&import.meta.url===new URL(process.argv[1],'file:').href){
 try{const [mode,configOrManifest,files,decisionsOrOut,out,delay]=process.argv.slice(2);check(['freeze','compare'].includes(mode),'USAGE: freeze config files out | compare manifest files decisions out [delayMs]');
 const make=factory(json(files));if(mode==='freeze'){check(!out,'ARGS');save(decisionsOrOut,freeze(json(configOrManifest),make()));}else{check(out,'ARGS');save(out,compare(json(configOrManifest),make,json(decisionsOrOut),{executionDelayMs:delay===undefined?0:Number(delay)}));}
 }catch(e){console.error('HOLD:',e.message);process.exitCode=2;}
}
