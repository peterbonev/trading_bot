import fs from 'node:fs';
import {readTicks} from '../r182_offline/cli.mjs';
import {diagnose} from './diagnose.mjs';
try{const [cfg,input,out,focus]=process.argv.slice(2);if(![5,6].includes(process.argv.length))throw Error('USAGE: config.json ticks.jsonl new-report.json [focus-utc-epoch-ms]');const r=diagnose(JSON.parse(fs.readFileSync(cfg,'utf8')),readTicks(input),{focusAt:focus===undefined?null:Number(focus)});fs.writeFileSync(out,JSON.stringify(r,null,2)+'\n',{flag:'wx',mode:0o600});}catch(e){console.error('HOLD:',e.message);process.exitCode=2;}
