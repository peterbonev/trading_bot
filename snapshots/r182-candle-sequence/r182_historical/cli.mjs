/** Offline file interface: no network or order access. */
import {readFileSync,writeFileSync} from 'node:fs';
import {readTicks} from '../r182_offline/cli.mjs';
import {SYMBOLS} from '../r178_fxcm/core.mjs';
import {freezeHistorical,runHistorical,scenarioCheck} from './replay.mjs';
import {createHash} from 'node:crypto';
const check=(x,m)=>{if(!x)throw Error(m);};
const read=p=>JSON.parse(readFileSync(p,'utf8'));
const write=(p,x)=>writeFileSync(p,JSON.stringify(x,null,2)+'\n',{flag:'wx',mode:0o600});
function factory(f){check(f&&Object.keys(f).length===3&&SYMBOLS.every(s=>typeof f[s]==='string'),'FILES');return ()=>Object.fromEntries(SYMBOLS.map(s=>[s,readTicks(f[s])]));}
try{const [mode,configOrManifest,files,scenarioOrOutput,out]=process.argv.slice(2);const make=factory(read(files));
 if(mode==='freeze'&&process.argv.length===6)write(scenarioOrOutput,freezeHistorical(read(configOrManifest),make()));
 else if(mode==='run'&&process.argv.length===7){const m=read(configOrManifest),scenarios=read(scenarioOrOutput);check(Array.isArray(scenarios)&&scenarios.length>0&&scenarios.length<=20&&new Set(scenarios.map(s=>s.name)).size===scenarios.length,'SCENARIO_SET');for(const s of scenarios)scenarioCheck(s,m.config);const scenarioSetSha256=createHash('sha256').update(JSON.stringify(scenarios)).digest('hex');write(out,{manifestId:m.id,scenarioSetSha256,results:scenarios.map(s=>runHistorical(m,make(),s)),qualified:false,ordersAuthorized:false});}
 else throw Error('USAGE: freeze config files output | run manifest files scenarios output');
}catch(e){console.error('HOLD:',e.message);process.exitCode=2;}
