/** Offline file interface; outputs are exclusive. */
import {readFileSync,writeFileSync} from 'node:fs';
import {SYMBOLS} from '../r178_fxcm/core.mjs';
import {readTicks} from '../r182_offline/cli.mjs';
import {freezeContext,scoreContext} from './screen.mjs';
const read=p=>JSON.parse(readFileSync(p,'utf8'));
try{const [mode,mp,fp,input,out]=process.argv.slice(2);if(!(mode==='freeze'&&process.argv.length===6||mode==='score'&&process.argv.length===7))throw Error('USAGE: freeze manifest files output | score manifest files context output');const m=read(mp),files=read(fp);if(Object.keys(files).length!==3||!SYMBOLS.every(s=>typeof files[s]==='string'))throw Error('FILES');const streams=Object.fromEntries(SYMBOLS.map(s=>[s,readTicks(files[s])]));const result=mode==='freeze'?freezeContext(m,streams):scoreContext(m,read(input),streams);writeFileSync(mode==='freeze'?input:out,JSON.stringify(result,null,2)+'\n',{flag:'wx',mode:0o600});}catch(e){console.error('HOLD:',e.message);process.exitCode=2;}
