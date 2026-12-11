/** Exclusive output directory; COMPLETE marker only after successful full scan. */
import fs from 'node:fs';
import path from 'node:path';
import {readTicks} from '../r182_offline/cli.mjs';
import {scanEvents} from './scan.mjs';
try{
 const [cfg,input,out]=process.argv.slice(2);if(process.argv.length!==5)throw Error('USAGE: node r182_candles/cli.mjs source-config.json ticks.jsonl new-output-directory');
 const config=JSON.parse(fs.readFileSync(cfg,'utf8'));fs.mkdirSync(out,{mode:0o700});
 const fd=fs.openSync(path.join(out,'events.jsonl'),'wx',0o600);let report;
 try{report=scanEvents(config,readTicks(input),e=>fs.writeFileSync(fd,JSON.stringify(e)+'\n'));fs.fsyncSync(fd);}finally{fs.closeSync(fd);}
 fs.writeFileSync(path.join(out,'audit.json'),JSON.stringify(report,null,2)+'\n',{flag:'wx',mode:0o600});
 fs.writeFileSync(path.join(out,'COMPLETE.json'),JSON.stringify({eventSha256:report.eventSha256,sourceSha256:report.sourceAudit.normalizedSha256,qualified:false,ordersAuthorized:false})+'\n',{flag:'wx',mode:0o600});
}catch(e){console.error('HOLD:',e.message);process.exitCode=2;}
