import {readFileSync} from 'node:fs';
import {config,probe} from './fix.mjs';
const e={...process.env};
try{for(const l of readFileSync('/home/user/.env','utf8').split(/\r?\n/)){const i=l.indexOf('=');if(i>0&&l.startsWith('ICM_FIX_PRICE_')){const k=l.slice(0,i);if(!e[k])e[k]=l.slice(i+1).replace(/^(['"])(.*)\1$/,'$2');}}}catch{}
try{console.log(await probe(config(e)));}catch(err){console.log('HOLD',/^[A-Z_]+$/.test(err.message)?err.message:'PROBE_ERROR');process.exitCode=2;}
