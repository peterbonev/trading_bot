import test from 'node:test';
import assert from 'node:assert/strict';
import {FxcmDemo} from './adapter.mjs';
function fixture({reject=false}={}){
 const state={isLoaded:()=>true};
 const a={getBaseCurrency:()=> 'USD',getBalance:()=>100,getEquity:()=>100,getUsableMargin:()=>100};
 const instrument={getSymbol:()=> 'EUR/USD',getOfferId:()=> '1'};
 const offer={getBid:()=>1.1,getAsk:()=>1.1001};
 const am={getState:()=>state,getAccountsInfo:()=>[{getId:()=> 'mock-id'}],getAccountById:()=>a};
 const im={getState:()=>state,getAllInstruments:()=>[instrument]};
 let listener,quotes,called,logout=0;
 const om={getState:()=>state,getOfferById:()=>offer,subscribeOfferChange:l=>quotes=l,unsubscribeOfferChange:()=>quotes=null};
 const s={subscribeConnectionStatusChange:l=>listener=l,unsubscribeConnectionStatusChange:()=>listener=null,
 login:(u,p,url,mode,cb)=>{called={url,mode};if(reject)cb.onError();else listener.onConnectionStatusChange({isConnected:()=>true,isDisconnected:()=>false});},
 logout:()=>logout++,getAccountsManager:()=>am,getInstrumentsManager:()=>im,getOffersManager:()=>om,
 getTradingSettingsProvider:()=>({getMinQuantity:()=>1000,getMaxQuantity:()=>10000,getBaseUnitSize:()=>1000}),getMarginProvider:()=>({getMMR:()=>35})};
 return {sdk:{FXConnectLiteSessionFactory:{create:()=>s}},emit:()=>quotes?.onChange({getOfferId:()=> '1'}),status:connected=>listener?.onConnectionStatusChange({isConnected:()=>connected,isDisconnected:()=>!connected}),called:()=>called,logout:()=>logout};
}
test('demo-only login, account and constraints snapshot',async()=>{
 const f=fixture(),c=new FxcmDemo(f.sdk);await c.login('mock-user','mock-pass');assert.equal(f.called().mode,'Demo');assert.equal((await c.accountInfo())[0].balance,100);assert.equal((await c.instrumentConstraints('mock-id'))[0].qualified,false);assert.equal((await c.snapshots())[0].ask,1.1001);c.close();assert.equal(f.logout(),1);
});
test('failed login is rejected',async()=>{const f=fixture({reject:true}),c=new FxcmDemo(f.sdk);await assert.rejects(c.login('x','y'),/FXCM_LOGIN_REJECTED/);c.close();});
test('events remain unqualified and disconnected session stops emission',async()=>{
 const f=fixture(),c=new FxcmDemo(f.sdk);await c.login('x','y');const events=[];await c.subscribeQuotes(q=>events.push(q));f.emit();assert.equal(events.length,1);assert.equal(events[0].qualified,false);f.status(false);f.emit();assert.equal(events.length,1);await assert.rejects(c.snapshots(),/NOT_CONNECTED/);c.close();
});
test('missing credentials never attempt login',async()=>{const f=fixture(),c=new FxcmDemo(f.sdk);await assert.rejects(c.login('',''),/CREDENTIALS_REQUIRED/);assert.equal(f.called(),undefined);c.close();});
