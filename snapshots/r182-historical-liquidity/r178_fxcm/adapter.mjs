/** Read-only FCLite adapter. SDK method names from FXCM FCLite documentation; runtime qualification pending. */
import {EventEmitter} from 'node:events';
import {SYMBOLS} from './core.mjs';
const HOST='https://www.fxcorporate.com/Hosts.jsp';
const read=(obj,name)=>{if(typeof obj?.[name]!=='function')throw Error('SDK_CONTRACT_'+name);return obj[name]();};
export class FxcmDemo extends EventEmitter{
 constructor(sdk,{timeout=30000}={}){super();this.sdk=sdk;this.timeout=timeout;this.session=sdk.FXConnectLiteSessionFactory.create('R178-FXCM-READONLY');this.epoch=0;this.connected=false;this.cleanups=[];}
 async login(username,password){
  if(!username||!password)throw Error('FXCM_DEMO_CREDENTIALS_REQUIRED');
  if(this.connected)throw Error('ALREADY_CONNECTED');
  const s=this.session;
  return new Promise((resolve,reject)=>{
   let done=false;
   const finish=err=>{if(done)return;done=true;clearTimeout(timer);err?reject(err):resolve();};
   const listener={onConnectionStatusChange:status=>{
    const connected=status.isConnected();
    if(connected!==this.connected){this.epoch++;this.connected=connected;}
    this.emit('status',{connected,epoch:this.epoch});
    if(connected)finish();
    else if(status.isDisconnected())finish(Error('FXCM_DISCONNECTED'));
   }};
   const timer=setTimeout(()=>finish(Error('FXCM_LOGIN_TIMEOUT')),this.timeout);
   s.subscribeConnectionStatusChange(listener);this.cleanups.push(()=>s.unsubscribeConnectionStatusChange(listener));
   try{s.login(username,password,HOST,'Demo',{onSuccess:()=>{},onError:()=>finish(Error('FXCM_LOGIN_REJECTED'))});}catch{finish(Error('FXCM_LOGIN_EXCEPTION'));}
  });
 }
 assertConnected(){if(!this.connected)throw Error('NOT_CONNECTED');}
 async load(manager){
  this.assertConnected();
  if(manager.getState().isLoaded())return;
  return new Promise((resolve,reject)=>{
   let done=false;const finish=err=>{if(done)return;done=true;clearTimeout(timer);manager.unsubscribeStateChange(listener);err?reject(err):resolve();};
   const listener={onStateChange:state=>{if(state.isLoaded())finish();}};
   const timer=setTimeout(()=>finish(Error('FXCM_MANAGER_TIMEOUT')),this.timeout);
   manager.subscribeStateChange(listener);try{manager.refresh();}catch{finish(Error('FXCM_MANAGER_REFRESH_FAILED'));}
  });
 }
 async accountInfo(){
  const m=this.session.getAccountsManager();await this.load(m);
  // Return account identifiers only to caller; CLI redacts them.
  return Array.from(m.getAccountsInfo(),x=>{
   const id=x.getId(),a=m.getAccountById(id);
   if(!a)throw Error('ACCOUNT_NOT_LOADED');
   return {id,currency:read(a,'getBaseCurrency'),balance:read(a,'getBalance'),equity:read(a,'getEquity'),usableMargin:read(a,'getUsableMargin')};
  });
 }
 async snapshots(){
  const im=this.session.getInstrumentsManager(),om=this.session.getOffersManager();
  await this.load(im);await this.load(om);this.assertConnected();
  return Array.from(im.getAllInstruments()).filter(x=>SYMBOLS.includes(x.getSymbol())).map(x=>{
   const offer=om.getOfferById(x.getOfferId());return {symbol:x.getSymbol(),bid:offer?read(offer,'getBid'):null,ask:offer?read(offer,'getAsk'):null,source:'FXCM_DEMO_SNAPSHOT_UNTIMED'};
  });
 }
 async instrumentConstraints(accountId){
  const am=this.session.getAccountsManager(),im=this.session.getInstrumentsManager();
  await this.load(am);await this.load(im);const a=am.getAccountById(accountId);
  if(!a)throw Error('ACCOUNT_NOT_LOADED');
  const tp=this.session.getTradingSettingsProvider(),mp=this.session.getMarginProvider();
  return Array.from(im.getAllInstruments()).filter(x=>SYMBOLS.includes(x.getSymbol())).map(x=>({
   symbol:x.getSymbol(),minQty:tp.getMinQuantity(x,a),maxQty:tp.getMaxQuantity(x,a),baseUnitSize:tp.getBaseUnitSize(x,a),rawMMR:mp.getMMR(x,a),
   // Do not assume units, increments, round-trip commissions or FX conversion.
   qualified:false,reason:'BROKER_AMOUNT_MARGIN_AND_FEE_UNITS_UNVERIFIED'
  }));
 }
 async subscribeQuotes(handler){
  const im=this.session.getInstrumentsManager(),om=this.session.getOffersManager();await this.load(im);await this.load(om);
  const index=new Map(Array.from(im.getAllInstruments()).filter(x=>SYMBOLS.includes(x.getSymbol())).map(x=>[x.getOfferId(),x.getSymbol()]));
  const emit=info=>{if(!this.connected)return;const id=info.getOfferId(),symbol=index.get(id);if(!symbol)return;const o=om.getOfferById(id);if(o)handler({symbol,bid:o.getBid(),ask:o.getAsk(),receivedAt:Date.now(),epoch:this.epoch,source:'FXCM_DEMO_EVENT',qualified:false});};
  const listener={onChange:emit,onAdd:emit};om.subscribeOfferChange(listener);this.cleanups.push(()=>om.unsubscribeOfferChange(listener));
 }
 async history(symbol,minutes,from,to,count=300){
  this.assertConnected();if(!SYMBOLS.includes(symbol)||![1,5,15,60,240].includes(minutes)||!(from instanceof Date)||!(to instanceof Date)||!(from<to)||!Number.isInteger(count)||count<1||count>1000)throw Error('HISTORY_INPUT');
  const m=this.session.getPriceHistoryManager(),tf=this.sdk.Timeframe.create(this.sdk.TimeframeUnit.Minute,minutes);
  return new Promise((resolve,reject)=>{
   let done=false;const finish=(err,data)=>{if(done)return;done=true;clearTimeout(timer);err?reject(err):resolve(data);};
   const timer=setTimeout(()=>finish(Error('FXCM_HISTORY_TIMEOUT')),this.timeout);
   try{m.getPrices(symbol,tf,from,to,count,{onSuccess:r=>{try{
    if(!r.isBar())throw Error('EXPECTED_BARS');const rows=[];
    for(let i=0;i<r.getCount();i++){const at=new Date(r.getDate(i)).getTime();if(at+minutes*60000>to.getTime())continue;const bid=['Open','High','Low','Close'].map(k=>r['getBid'+k](i)),ask=['Open','High','Low','Close'].map(k=>r['getAsk'+k](i));if(!Number.isFinite(at)||![...bid,...ask].every(x=>Number.isFinite(x)&&x>0))throw Error('HISTORY_SCHEMA');rows.push({at,bid,ask});}finish(null,rows);
   }catch{finish(Error('FXCM_HISTORY_SCHEMA'));}},onError:()=>finish(Error('FXCM_HISTORY_REJECTED')),onCancel:()=>finish(Error('FXCM_HISTORY_CANCELLED'))});}catch{finish(Error('FXCM_HISTORY_EXCEPTION'));}
  });
 }
 close(){this.connected=false;this.epoch++;for(const f of this.cleanups.splice(0)){try{f();}catch{}}this.session.logout();}
}
