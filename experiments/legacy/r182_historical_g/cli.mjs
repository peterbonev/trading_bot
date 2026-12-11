/** Offline H2G execution policy and paired research CLI. */
import {readFileSync,writeFileSync} from 'node:fs';
import {SYMBOLS} from '../r178_fxcm/core.mjs';
import {readTicks} from '../r182_offline/cli.mjs';
import {runHistorical} from '../r182_historical/replay.mjs';
import {compareHistorical} from './compare.mjs';
const read=p=>JSON.parse(readFileSync(p,'utf8'));
try{const [mode,mp,fp,sp,pp,out]=process.argv.slice(2);if(process.argv.length!==8||!['run','compare'].includes(mode))throw Error('USAGE: run|compare manifest files scenario policy output');const m=read(mp),files=read(fp),s=read(sp),p=read(pp);if(Object.keys(files).length!==3||!SYMBOLS.every(k=>typeof files[k]==='string'))throw Error('FILES');const make=()=>Object.fromEntries(SYMBOLS.map(k=>[k,readTicks(files[k])]));
 if(mode==='compare'&&(!p||Object.keys(p).length!==2||!Object.hasOwn(p,'liquidity')||!Object.hasOwn(p,'decisions')))throw Error('EXECUTION_POLICY');const report=mode==='run'?runHistorical(m,make(),s,p):compareHistorical(m,make,s,p.liquidity,p.decisions);writeFileSync(out,JSON.stringify(report,null,2)+'\n',{flag:'wx',mode:0o600});
}catch(e){console.error('HOLD:',e.message);process.exitCode=2;}
