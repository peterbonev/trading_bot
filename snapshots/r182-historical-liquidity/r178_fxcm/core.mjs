/** FXCM demo shadow core. No broker order API. USD accounts only until conversion is qualified. */
export const SYMBOLS=Object.freeze(['EUR/USD','GBP/USD','XAU/USD']);
const ok=(x)=>typeof x==='number'&&Number.isFinite(x);
const positive=x=>ok(x)&&x>0;
export function validateQuote(q,now,maxAge=15000){
 return !!q&&SYMBOLS.includes(q.symbol)&&positive(q.bid)&&positive(q.ask)&&q.ask>=q.bid&&Number.isSafeInteger(q.at)&&q.at<=now&&now-q.at<=maxAge;
}
export class CandleBook{
 constructor(){this.current=new Map();this.last=new Map();this.completed=[];}
 push(q){
  if(!validateQuote(q,q.at))throw Error('BAD_QUOTE');
  if(this.last.has(q.symbol)&&q.at<=this.last.get(q.symbol))return [];
  this.last.set(q.symbol,q.at);
  const out=[];
  for(const minutes of [1,5,15,60,240]){
   const step=minutes*60000,start=Math.floor(q.at/step)*step,key=q.symbol+':'+minutes,old=this.current.get(key),v=(q.bid+q.ask)/2;
   if(!old||start>old.start){
    if(old){out.push({...old,end:old.start+step,gap:start!==old.start+step});}
    this.current.set(key,{symbol:q.symbol,minutes,start,open:v,high:v,low:v,close:v,count:1});
   }else{old.high=Math.max(old.high,v);old.low=Math.min(old.low,v);old.close=v;old.count++;}
  }
  this.completed.push(...out);return out;
 }
 reset(){this.current.clear();this.last.clear();}
}
export function riskPlan({account,instrument,quote,direction,stop,target,now,riskFraction=.0025,virtualEquity=100}){
 const fail=reason=>({admitted:false,reason});
 if(!account||account.currency!=='USD'||!positive(account.equity)||!positive(account.usableMargin))return fail('ACCOUNT_OR_CURRENCY');
 if(!instrument||instrument.symbol!==quote?.symbol||!validateQuote(quote,now))return fail('STALE_OR_INVALID_QUOTE');
 if(![1,-1].includes(direction)||!positive(stop)||!positive(target)||!positive(virtualEquity)||!positive(riskFraction)||riskFraction>.0025)return fail('INVALID_PLAN');
 const {minQty,stepQty,maxQty,usdPerPriceUnit,marginUsdPerQty,roundTripFeeUsdPerQty}=instrument;
 if(![minQty,stepQty,maxQty,usdPerPriceUnit,marginUsdPerQty].every(positive)||!ok(roundTripFeeUsdPerQty)||roundTripFeeUsdPerQty<0||maxQty<minQty)return fail('UNVERIFIED_INSTRUMENT');
 const entry=direction===1?quote.ask:quote.bid,exitSide=direction===1?quote.bid:quote.ask;
 if(direction*(exitSide-stop)<=0||direction*(target-entry)<=0)return fail('STOP_OR_TARGET');
 const riskPerQty=direction*(entry-stop)*usdPerPriceUnit+roundTripFeeUsdPerQty;
 const rewardPerQty=direction*(target-entry)*usdPerPriceUnit-roundTripFeeUsdPerQty;
 if(rewardPerQty<riskPerQty)return fail('NET_RR');
 const eq=Math.min(account.equity,virtualEquity), budget=eq*riskFraction;
 const marginBudget=Math.min(account.usableMargin,eq*.25);
 const raw=Math.min(maxQty,budget/riskPerQty,marginBudget/marginUsdPerQty);
 const qty=Math.floor(raw/stepQty+1e-10)*stepQty;
 if(qty<minQty||qty*riskPerQty>budget+1e-9||qty*marginUsdPerQty>marginBudget+1e-9)return fail('MINIMUM_SIZE_OR_MARGIN');
 return {admitted:true,symbol:quote.symbol,direction,qty,entry,stop,target,riskUsd:qty*riskPerQty,marginUsd:qty*marginUsdPerQty,feeUsd:qty*roundTripFeeUsdPerQty,usdPerPriceUnit};
}
export function shadowExit(position,q,now){
 if(!validateQuote(q,now)||position.symbol!==q.symbol)return null;
 const px=position.direction===1?q.bid:q.ask;
 const stop=position.direction*(px-position.stop)<=0,target=position.direction*(px-position.target)>=0;
 if(!stop&&!target)return null;
 return {reason:stop?'STOP':'TARGET',price:px,pnl:position.direction*(px-position.entry)*position.qty*position.usdPerPriceUnit-position.feeUsd};
}
export class SessionGate{
 constructor(){this.epoch=0;this.state='DISCONNECTED';this.account=null;this.quotes=new Map();}
 transition(state){if(state!=='CONNECTED'||this.state!==state){this.epoch++;this.account=null;this.quotes.clear();}this.state=state;return this.epoch;}
 accountUpdate(a,epoch){if(this.state==='CONNECTED'&&epoch===this.epoch)this.account=a;}
 quoteUpdate(q,epoch,now){if(this.state==='CONNECTED'&&epoch===this.epoch&&validateQuote(q,now)&&(!this.quotes.has(q.symbol)||q.at>this.quotes.get(q.symbol).at))this.quotes.set(q.symbol,q);}
 ready(symbol,now){return this.state==='CONNECTED'&&!!this.account&&validateQuote(this.quotes.get(symbol),now);}
}
