/** Independent volatility-normalized, sustained price outcomes. Research only. */
import {hash} from '../r182_candle_reliability/label.mjs';
const M=60000;
export const DESIGN=Object.freeze({version:'R182-CANDLE-VOLATILITY-1',short:14,long:120,lowRatio:.75,highRatio:1.25,atrMultiple:8,floorBps:.5,fixedBps:2,sustainMinutes:15,retention:.5,horizons:Object.freeze({LOW:120,NORMAL:60,HIGH:30}),commonHorizon:120,lookback:60});
const check=(x,m)=>{if(!x)throw Error(m);};
export class Volatility{
 #tr=[];#last=null;#session=null;
 push(b,session){check(Number.isSafeInteger(b?.at)&&b.at>0&&b.at%M===0&&b.complete===true&&[b.h,b.l,b.c].every(x=>Number.isFinite(x)&&x>0)&&b.l<=b.c&&b.c<=b.h&&Number.isSafeInteger(session)&&session>=0&&(!this.#last||b.at>this.#last.at),'BAR');
  if(this.#last&&(b.at!==this.#last.at+M||session!==this.#session)){this.#tr=[];this.#last=null;}
  if(this.#last){const tr=Math.max(b.h-b.l,Math.abs(b.h-this.#last.c),Math.abs(b.l-this.#last.c));this.#tr.push(tr);if(this.#tr.length>DESIGN.long)this.#tr.shift();}
  this.#last={at:b.at,c:b.c};this.#session=session;
  if(this.#tr.length<DESIGN.long)return null;
  const mean=a=>a.reduce((s,x)=>s+x,0)/a.length,atr=mean(this.#tr.slice(-DESIGN.short)),reference=mean(this.#tr);
  if(!(atr>0&&reference>0))return null;
  const ratio=atr/reference,regime=ratio<DESIGN.lowRatio?'LOW':ratio>DESIGN.highRatio?'HIGH':'NORMAL';
  return {at:b.at,atr,reference,ratio,regime,barrier:Math.max(DESIGN.atrMultiple*atr,b.c*DESIGN.floorBps/10000),horizon:DESIGN.horizons[regime]};
 }
}
/** Same complete future path for both methods; a first hit must persist, not merely touch. */
export function outcomes(bars,i,d,vol){check([1,-1].includes(d)&&Number.isSafeInteger(i)&&i>=0&&i<bars.length,'PATH');const a=bars[i];if(!vol)return null;check(vol.at===a.at&&Number.isFinite(vol.barrier)&&vol.barrier>0&&[30,60,120].includes(vol.horizon),'VOLATILITY_BINDING');
 const changes=[];for(let j=1;j<=DESIGN.commonHorizon;j++){const b=bars[i+j];if(!b||b.segment!==a.segment||b.at!==a.at+j*M)return null;changes.push(d*(b.c-a.c));}
 function classify(barrier,horizon){const j=changes.slice(0,horizon).findIndex(x=>Math.abs(x)>=barrier);if(j<0)return {label:'NO_BARRIER',hitMinute:null};const sign=Math.sign(changes[j]);const held=j+DESIGN.sustainMinutes<=horizon&&changes.slice(j,j+DESIGN.sustainMinutes).every(x=>sign*x>=barrier*DESIGN.retention)&&sign*changes[horizon-1]>=barrier*DESIGN.retention;return {label:(held?'SUSTAINED_':'TRANSIENT_')+(sign===1?'FAVORABLE':'ADVERSE'),hitMinute:j+1};}
 return {fixed:classify(a.c*DESIGN.fixedBps/10000,60),normalized:classify(vol.barrier,60),adaptive:classify(vol.barrier,vol.horizon)};
}
export function partition(at,cutoff){return at+120*M<cutoff?'DEVELOPMENT':at-120*M>=cutoff?'HOLDOUT':'PURGED';}
export const ARMS=Object.freeze(['fixed','normalized','adaptive']);
export function metrics(rows,arm){const counts={SUSTAINED_FAVORABLE:0,SUSTAINED_ADVERSE:0,TRANSIENT_FAVORABLE:0,TRANSIENT_ADVERSE:0,NO_BARRIER:0,MISSING:0};for(const r of rows)counts[r.outcome?.[arm]?.label??'MISSING']++;const n=rows.length-counts.MISSING;return {observations:rows.length,eligible:n,counts,sustainedFavorableRate:n?counts.SUSTAINED_FAVORABLE/n:null,utility:n?(counts.SUSTAINED_FAVORABLE-counts.SUSTAINED_ADVERSE-.25*(counts.TRANSIENT_FAVORABLE+counts.TRANSIENT_ADVERSE+counts.NO_BARRIER))/n:null};}
export function summarize(rows){return Object.fromEntries(['ALL','DEVELOPMENT','HOLDOUT','PURGED'].map(p=>[p,Object.fromEntries(ARMS.map(a=>[a,metrics(rows.filter(r=>p==='ALL'||r.partition===p),a)]))]));}
export const designSha256=hash(DESIGN);
