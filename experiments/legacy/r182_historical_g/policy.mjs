/** Explicit assumed liquidity and mock gate. No depth or broker fills are inferred. */
import {createHash} from 'node:crypto';
import {SYMBOLS} from '../r178_fxcm/core.mjs';
const check=(x,m)=>{if(!x)throw Error(m);};
const exact=(x,ks)=>x&&typeof x==='object'&&!Array.isArray(x)&&Object.keys(x).length===ks.length&&ks.every(k=>Object.hasOwn(x,k));
const safe=x=>Number.isSafeInteger(x)&&x>=0;
export const hash=x=>createHash('sha256').update(JSON.stringify(x)).digest('hex');
export function preparePolicy(m,p){
 if(p===undefined)return null;
 p=structuredClone(p);check(exact(p,['liquidity','decisions'])&&exact(p.liquidity,SYMBOLS),'EXECUTION_POLICY');
 for(const s of SYMBOLS){const l=p.liquidity[s];check(exact(l,['entryQty','exitQty'])&&[l.entryQty,l.exitQty].every(x=>Number.isFinite(x)&&x>=0&&x<=1e9),'LIQUIDITY');}
 const decisions=new Map();let cost=0;
 if(p.decisions!==null){check(m.config.sources['EUR/USD'].source==='SYNTHETIC'&&exact(p.decisions,['manifestId','rows'])&&p.decisions.manifestId===m.id&&Array.isArray(p.decisions.rows),'MOCK_ONLY');const ids=new Set(m.candidates.map(c=>c.id));
  for(const d of p.decisions.rows){check(exact(d,['id','verdict','reservedNanoUsd'])&&ids.has(d.id)&&!decisions.has(d.id)&&['APPROVE','REDUCE','REJECT','HOLD'].includes(d.verdict)&&safe(d.reservedNanoUsd)&&(d.reservedNanoUsd>=40960000||d.verdict==='HOLD'&&d.reservedNanoUsd===0),'MOCK_DECISION');decisions.set(d.id,d);cost+=d.reservedNanoUsd;check(safe(cost),'COST_OVERFLOW');}check(decisions.size===ids.size,'DECISION_COVERAGE');}
 return {p,decisions,cost,digest:hash(p)};
}
export function slicePosition(p,qty){check(Number.isFinite(qty)&&qty>0&&qty<=p.qty,'SLICE');const f=qty/p.qty;return {...p,qty,feeUsd:p.feeUsd*f,marginUsd:p.marginUsd*f,riskUsd:p.riskUsd*f};}
export function entryCap(p,cap,i){if(!p)return null;const qty=Math.min(p.qty,Math.floor(cap/i.stepQty+1e-10)*i.stepQty);return qty>=i.minQty?slicePosition(p,qty):null;}
export function exitCap(p,cap,i){const qty=cap>=p.qty?p.qty:Math.floor(cap/i.stepQty+1e-10)*i.stepQty;return qty>0?slicePosition(p,qty):null;}
export function remaining(p,filled){const qty=p.qty-filled.qty;return qty>1e-9?slicePosition(p,qty):null;}
