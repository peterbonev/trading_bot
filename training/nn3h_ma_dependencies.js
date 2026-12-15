/* NN.3H: research-only, continuous UTC bars; session-aware FX adapter remains HOLD. No padding or incomplete candles. */
function maDependencies(raw,origin,intervalMs){
 if(!Number.isSafeInteger(origin)||!Number.isSafeInteger(intervalMs)||intervalMs<=0)throw Error("time");
 const end=origin-origin%intervalMs;
 let lo=0,hi=raw.length;while(lo<hi){const m=Math.floor((lo+hi)/2);if(raw[m][0]<end)lo=m+1;else hi=m}
 if(lo<200)return {ok:false,reason:"warmup",available:lo};
 let sums=[0,0,0,0],periods=[25,50,100,200];
 for(let k=1;k<=200;k++){const a=raw[lo-k];if(a[0]!==end-k*intervalMs||!Number.isFinite(a[4])||a[4]<=0)return {ok:false,reason:"gap_or_price"};for(let j=0;j<4;j++)if(k<=periods[j])sums[j]+=a[4]}
 const ma=sums.map((s,i)=>s/periods[i]);if(!ma.every(v=>Number.isFinite(v)&&v>0))return {ok:false,reason:"overflow"};
 return {ok:true,periods,ma,ratios:ma.map(v=>raw[lo-1][4]/v-1)};
}
function selftest(){
 let checks=0;const ck=v=>{if(!v)throw Error("test "+checks);checks++};
 for(const dt of [60000,300000,900000,1800000,3600000,14400000]){
 const raw=Array.from({length:201},(_,i)=>[i*dt,1,1,1,i+1]);const origin=200*dt;
 const a=maDependencies(raw,origin,dt);ck(a.ok);ck(a.ma.every((v,i)=>v===200-(a.periods[i]-1)/2));
 ck(JSON.stringify(a)===JSON.stringify(maDependencies(raw.slice(0,200),origin,dt)));
 ck(!maDependencies(raw.slice(0,199),199*dt,dt).ok);
 ck(!maDependencies(raw.filter((_,i)=>i!==150),origin+dt,dt).ok);
 ck(JSON.stringify(a)===JSON.stringify(maDependencies(raw,origin+dt-1,dt)));
 }return checks;
}
if(typeof module!=='undefined')module.exports={maDependencies,selftest};
