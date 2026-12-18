/** Offline comparison on one frozen historical cohort and explicit scenario. */
import {readFileSync,writeFileSync} from 'node:fs';
import {SYMBOLS} from '../r178_fxcm/core.mjs';
import {readTicks} from '../r182_offline/cli.mjs';
import {compareEvents} from './compare.mjs';
const read=p=>JSON.parse(readFileSync(p,'utf8'));
try{const [mp,fp,sp,dp,out]=process.argv.slice(2);if(process.argv.length!==7)throw Error('USAGE: manifest files scenario design output');const m=read(mp),files=read(fp),s=read(sp),d=read(dp);if(Object.keys(files).length!==3||!SYMBOLS.every(k=>typeof files[k]==='string'))throw Error('FILES');if(!d||Object.keys(d).length!==2||!Object.hasOwn(d,'liquidity')||!Array.isArray(d.rules))throw Error('DESIGN');const make=()=>Object.fromEntries(SYMBOLS.map(k=>[k,readTicks(files[k])]));const report=compareEvents(m,make,s,d.liquidity,d.rules);writeFileSync(out,JSON.stringify(report,null,2)+'\n',{flag:'wx',mode:0o600});}catch(e){console.error('HOLD:',e.message);process.exitCode=2;}
