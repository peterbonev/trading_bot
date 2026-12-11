import fs from 'node:fs';
import {readTicks} from '../r182_offline/cli.mjs';
import {evaluateCalibration} from './calibrate.mjs';
try{const [cfg,input,out]=process.argv.slice(2);if(process.argv.length!==5)throw Error('USAGE: config.json ticks.jsonl new-report.json');const r=evaluateCalibration(JSON.parse(fs.readFileSync(cfg,'utf8')),readTicks(input));fs.writeFileSync(out,JSON.stringify(r,null,2)+'\n',{flag:'wx',mode:0o600});}catch(e){console.error('HOLD:',e.message);process.exitCode=2;}
