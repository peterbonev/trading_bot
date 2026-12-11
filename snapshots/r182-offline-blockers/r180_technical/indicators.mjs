/** Causal, completed-bar indicator port of R97C and R121. No broker or AI I/O. */
export const M=60000;
export const FRAMES=Object.freeze({M1:1,M5:5,M15:15,H1:60,H4:240});
const finite=x=>typeof x==='number'&&Number.isFinite(x);
const positive=x=>finite(x)&&x>0;
const mean=a=>a.reduce((s,v)=>s+v,0)/a.length;
const sign=x=>Math.sign(x);
export function validBar(b,step,asOf){
 return !!b&&Number.isSafeInteger(b.at)&&b.at>0&&b.at%step===0&&b.at<=asOf&&b.complete===true&&[b.o,b.h,b.l,b.c].every(positive)&&b.l<=Math.min(b.o,b.c)&&Math.max(b.o,b.c)<=b.h;
}
function wilder(n=14){
 let seed=[],value=null;
 return x=>{if(value===null){seed.push(x);if(seed.length===n){value=mean(seed);seed=[];}}else value+=(x-value)/n;return value;};
}
export function pivot(bars,step,at){
 const end=Math.floor(at/(5*step))*5*step;
 const block=bars.filter(x=>x.at>end-5*step&&x.at<=end);
 if(block.length!==5||block.some((b,i)=>b.at!==end-(4-i)*step))return null;
 const h=Math.max(...block.map(b=>b.h)),l=Math.min(...block.map(b=>b.l)),c=block[4].c;
 if(h<=l)return null;
 const p=(h+l+c)/3,d=h-l;
 return {p,R:[.382,.618,1].map(r=>p+r*d),S:[.382,.618,1].map(r=>p-r*d),at:end};
}
export function stage(price,p,d){
 if(!p||![1,-1].includes(d)||!positive(price))return null;
 return (d===1?p.R:p.S).filter(v=>d*(price-v)>=0).length;
}
export class Indicators{
 constructor(frame){
  if(!(frame in FRAMES))throw Error('FRAME');
  this.step=FRAMES[frame]*M;this.n=0;this.ema=null;this.signal=null;this.macdN=0;this.bars=[];this.last=null;this.prev=null;
  [this.tr,this.up,this.down,this.gain,this.loss,this.adx]=Array.from({length:6},()=>wilder());
 }
 push(b,asOf=b.at){
  if(!validBar(b,this.step,asOf)||(this.last&&b.at<=this.last.at))throw Error('BAR_TIME_OR_OHLC');
  this.n++;this.bars.push({...b});if(this.bars.length>20)this.bars.shift();
  const c=b.c;
  this.ema=this.ema===null?[c,c,c]:this.ema.map((x,i)=>x+2/([12,26,50][i]+1)*(c-x));
  let macd=null,rsi=null,roc=null,atr=null,adx=null,di=0;
  if(this.n>=26){const v=this.ema[0]-this.ema[1];this.macdN++;this.signal=this.signal===null?v:this.signal+.2*(v-this.signal);if(this.macdN>=9)macd=v-this.signal;}
  if(this.bars.length>=13)roc=100*(c/this.bars.at(-13).c-1);
  if(this.prev){
   const {h:ph,l:pl,c:pc}=this.prev,delta=c-pc,u=b.h-ph,v=pl-b.l;
   atr=this.tr(Math.max(b.h-b.l,Math.abs(b.h-pc),Math.abs(b.l-pc)));
   const plus=this.up(u>Math.max(v,0)?u:0),minus=this.down(v>Math.max(u,0)?v:0);
   const g=this.gain(Math.max(delta,0)),loss=this.loss(Math.max(-delta,0));
   if(g!==null)rsi=g===0&&loss===0?50:loss===0?100:100-100/(1+g/loss);
   if(plus!==null){di=sign(plus-minus);adx=this.adx(plus+minus?100*Math.abs(plus-minus)/(plus+minus):0);}
  }
  const regime=this.n<50?0:this.ema[0]>this.ema[1]&&c>this.ema[2]?1:this.ema[0]<this.ema[1]&&c<this.ema[2]?-1:0;
  const closes=this.bars.map(x=>x.c),bbMean=closes.length===20?mean(closes):null,bbSd=bbMean===null?null:Math.sqrt(mean(closes.map(x=>(x-bbMean)**2)));
  let momentum=null;
  if(this.last&&b.at-this.last.at===this.step&&[macd,rsi,roc,this.last.macd,this.last.rsi,this.last.roc].every(finite))momentum=[macd-this.last.macd,rsi-this.last.rsi,roc-this.last.roc];
  this.prev={...b};this.last={complete:true,at:b.at,close:c,atr,rsi,macd,roc,adx,di,regime,bbMean,bbSd,bbLower:bbMean===null?null:bbMean-2*bbSd,bbUpper:bbMean===null?null:bbMean+2*bbSd,momentum,pivot:pivot(this.bars,this.step,b.at),count:this.n};
  return this.last;
 }
}
/** Feed exact full UTC M1 intervals. Missing or partial higher buckets never emit a bar. */
export class EvidenceBook{
 constructor(){this.states=Object.fromEntries(Object.keys(FRAMES).map(f=>[f,new Indicators(f)]));this.buckets=new Map();this.last=0;this.lastClose=null;}
 push(b,asOf=b.at){
  if(!validBar(b,M,asOf)||b.at<=this.last)throw Error('M1_TIME_OR_OHLC');
  this.last=b.at;this.lastClose=b.c;const emitted={M1:{...b}};
  this.states.M1.push(b,asOf);
  for(const [f,n] of Object.entries(FRAMES)){
   if(n===1)continue;
   const step=n*M,end=Math.ceil(b.at/step)*step;
   let a=this.buckets.get(f);
   if(!a||a.at!==end){a={at:end,o:b.o,h:b.h,l:b.l,c:b.c,count:1,first:b.at,last:b.at,valid:true};this.buckets.set(f,a);}
   else{a.valid&&=b.at===a.last+M;a.last=b.at;a.count++;a.h=Math.max(a.h,b.h);a.l=Math.min(a.l,b.l);a.c=b.c;}
   if(b.at===end){
    if(a.valid&&a.count===n&&a.first===end-step+M){const x={at:end,o:a.o,h:a.h,l:a.l,c:a.c,complete:true};this.states[f].push(x,asOf);emitted[f]=x;}
    this.buckets.delete(f);
   }
  }
  return emitted;
 }
 snapshot(at=this.last){
  if(at!==this.last||!positive(this.lastClose))return null;
  const e={at,price:this.lastClose};
  for(const [f,n] of Object.entries(FRAMES)){
   const x=this.states[f].last;
   e[f]=x&&x.at===Math.floor(at/(n*M))*n*M?{...x,R_stage:stage(e.price,x.pivot,1),S_stage:stage(e.price,x.pivot,-1)}:null;
  }
  return e;
 }
}
