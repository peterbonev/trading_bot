/* Offline OHLC-only research teacher. Not an executable quote model.
   Input bars: [open_ms,open,high,low,close,volume]; UTC-aligned, contiguous.
   No assumed bid/ask, no funding, no exchange execution qualification.
   Node: node training/argmax_ohlc_research.js <fold-folder> <output.json>
   The optional output contains complete candidate surfaces; manifest labels
   are compact summaries. No network or broker calls. */
function build(raw,h4,full=false) {
 const M=60000, FOUR=240*M, frames=[1,5,15,30,60,240], horizons=[5,15,30,60], stops=[.25,.5,.75,1], targets=[.5,1,1.5,2], costBps=10;
 function need(ok,msg){if(!ok)throw Error(msg)}
 function validate(a,step){
  need(Array.isArray(a)&&a.length>0&&a[0][0]%step===0,'unaligned or empty bars');
  for(let i=0;i<a.length;i++){let b=a[i];need(b.length===6&&b[0]===a[0][0]+i*step&&b.every(Number.isFinite)&&b.slice(1,5).every(x=>x>0)&&b[5]>=0&&b[3]<=Math.min(b[1],b[4])&&b[2]>=Math.max(b[1],b[4]),'invalid or missing bar')}
 }
 function aggregate(a,k){
  const out=[]; for(let i=0;i+k<=a.length;i+=k){const q=a.slice(i,i+k);out.push([q[0][0],q[0][1],Math.max(...q.map(r=>r[2])),Math.min(...q.map(r=>r[3])),q[q.length-1][4],q.reduce((s,r)=>s+r[5],0)])} return out;
 }
 validate(raw,M);validate(h4,FOUR);need(h4.length===50&&h4[0][0]+50*FOUR===raw[0][0]&&raw[0][0]%FOUR===0&&raw.length>=3060,'warmup');
 const barsBy=frames.map(k=>k===240?h4.concat(aggregate(raw,240)):aggregate(raw,k));
 const rows=[], stats={buy:0,sell:0,hold:0,unresolved:0,eligible:0,ambiguous:0,rejected:0,candidates:0,origins_no_eligible:0};
 for(let i=3000;i+60<=raw.length;i+=15){
  const origin=raw[i][0],entry=raw[i][1],histories=barsBy.map((a,f)=>a.filter(b=>b[0]+frames[f]*M<=origin).slice(-50));
  need(histories.every(h=>h.length===50),'50 closed bars per timeframe');
  const hourly=histories[4],tr=hourly.slice(-14).map((b,j)=>{const prev=hourly[hourly.length-15+j][4];return Math.max(b[2]-b[3],Math.abs(b[2]-prev),Math.abs(b[3]-prev))});
  const atr=tr.reduce((s,x)=>s+x,0)/14;need(Number.isFinite(atr)&&atr>0,'ATR');
  const starts=histories.map(h=>h[0][0]),future=raw.slice(i,i+60),cube=[];let best=0,winner=null,maxAmb=-Infinity,eligible=0,ambiguous=0;
  for(let side=0;side<2;side++)for(let h=0;h<4;h++)for(let si=0;si<4;si++)for(let ti=0;ti<4;ti++){
   const d=side===0?1:-1,s=stops[si]*atr,t=targets[ti]*atr,cost=entry*costBps/10000;
   stats.candidates++;
   if((t-cost)/(s+cost)<1.1){cube.push(null);stats.rejected++;continue}
   stats.eligible++;eligible++;const sl=entry-d*s,tp=entry+d*t;let lo,hi,why='TIME',offset=horizons[h]-1;
   const net=p=>10000*d*(p-entry)/entry-costBps;
   for(let j=0;j<horizons[h];j++){
    const b=future[j],o=b[1],high=b[2],low=b[3];
    if(d*(o-sl)<=0){lo=hi=net(o);why='STOP_OPEN';offset=j;break}
    if(d*(o-tp)>=0){lo=hi=net(tp);why='TARGET_OPEN';offset=j;break}
    const stopHit=d===1?low<=sl:high>=sl, targetHit=d===1?high>=tp:low<=tp;
    if(stopHit&&targetHit){lo=net(sl);hi=net(tp);why='AMBIGUOUS';offset=j;stats.ambiguous++;ambiguous++;break}
    if(stopHit){lo=hi=net(sl);why='STOP_TOUCH';offset=j;break}
    if(targetHit){lo=hi=net(tp);why='TARGET_TOUCH';offset=j;break}
    if(j===horizons[h]-1)lo=hi=net(b[4]);
   }
   const index=cube.length;need(Number.isFinite(lo)&&Number.isFinite(hi)&&lo<=hi,'candidate result');cube.push([lo,hi,offset,why]);
   if(why==='AMBIGUOUS')maxAmb=Math.max(maxAmb,hi);
   else if(lo>best){best=lo;winner=index}
  }
  let action=null,label=null;
  if(!eligible)stats.origins_no_eligible++;
  if(maxAmb<=0&&winner===null){action=0;stats.hold++}
  else if(winner!==null&&best>maxAmb){const side=Math.floor(winner/64),h=Math.floor(winner/16)%4,si=Math.floor(winner/4)%4,ti=winner%4;action=side+1;label=[h,si,ti,best];stats[side===0?'buy':'sell']++}
  else stats.unresolved++;
  const row={origin_ms:origin,feature_start_ms:Math.min(...starts),label_end_ms:origin+60*M-1,entry_trade_open:entry,atr_h1_sma14:atr,feature_window_starts:starts,action,label,eligible,ambiguous,best_ambiguous_upper_bps:Number.isFinite(maxAmb)?maxAmb:null};
  if(full)row.cube=cube;
  rows.push(row);
 }
 need(stats.candidates===128*rows.length&&stats.eligible+stats.rejected===stats.candidates&&stats.buy+stats.sell+stats.hold+stats.unresolved===rows.length,'count conservation');
 return {schema:'TBARGMAXOHLC_RESEARCH01',venue:'binance_usdm',symbol:'XAUUSDT',frames,feature_bars_per_frame:50,horizons,stops_atr:stops,targets_atr:targets,cost_scenario_bps:costBps,min_scenario_reward_risk:1.1,decision_cadence_minutes:15,source_m1:raw.length,source_h4_warmup:h4.length,first_m1_ms:raw[0][0],end_ms:raw.at(-1)[0]+M,eligible_for_executable_training:false,cube_axis_order:['side_BUY_SELL','horizon','stop','target'],cube_cell:['lower_net_bps','upper_net_bps','exit_minute_offset','reason'],label:['horizon_index','stop_index','target_index','known_scenario_net_bps'],stats,rows};
}
if(typeof module!=='undefined'){
 module.exports={build};
 if(require.main===module){
  const fs=require('node:fs'),path=require('node:path'),dir=process.argv[2],out=process.argv[3];
  if(!dir||!out)throw Error('usage: node argmax_ohlc_research.js fold-folder output.json');
  const read=p=>JSON.parse(fs.readFileSync(path.join(dir,p),'utf8'));
  const m=read('manifest.json'),raw=m.m1_files.flatMap(read),h4=read(m.h4_file);
  const c=build(raw,h4,true);
  fs.writeFileSync(out,JSON.stringify(c),{flag:'wx'});
 }
}
