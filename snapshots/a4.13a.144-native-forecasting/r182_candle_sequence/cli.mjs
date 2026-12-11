/** Offline exclusive output; completion marker binds source and transition bytes. */
import fs from 'node:fs';
import path from 'node:path';
import {readTicks} from '../r182_offline/cli.mjs';
import {scanSequences} from './scan.mjs';
try{const [cfg,input,out]=process.argv.slice(2);if(process.argv.length!==5)throw Error('USAGE: config.json ticks.jsonl new-output-dir');const config=JSON.parse(fs.readFileSync(cfg,'utf8'));fs.mkdirSync(out,{mode:0o700});const fd=fs.openSync(path.join(out,'transitions.jsonl'),'wx',0o600);let report;try{report=scanSequences(config,readTicks(input),x=>fs.writeFileSync(fd,JSON.stringify(x)+'\n'));fs.fsyncSync(fd);}finally{fs.closeSync(fd);}fs.writeFileSync(path.join(out,'audit.json'),JSON.stringify(report,null,2)+'\n',{flag:'wx',mode:0o600});fs.writeFileSync(path.join(out,'COMPLETE.json'),JSON.stringify({transitionSha256:report.transitionSha256,sourceSha256:report.sourceAudit.normalizedSha256,qualified:false,ordersAuthorized:false})+'\n',{flag:'wx',mode:0o600});}catch(e){console.error('HOLD:',e.message);process.exitCode=2;}
