/* NN.4A strategy corpus generator; offline OHLC research only. */
function run(folds, protection, teacher){
 const M=60000,day=1440*M,frames=[1,5,15,30,60,240],profiles=[[240,60,15],[60,15,5],[15,5,1]],highCut=17.17657584273166,margin=1,stress=5;
 const mean=a=>a.reduce((s,x)=>s+x,0)/a.length,sgn=x=>Math.sign(x),ratio=(a,b)=>b?a/b:0,ema=(a,n)=>a.reduce((p,x,i)=>i===0?x:p+(2/(n+1))*(x-p),0);
 const max=(a,k)=>Math.max(...a.map(b=>b[k])),min=(a,k)=>Math.min(...a.map(b=>b[k]));
 const keys=["atr","ma25","ma50","ma100","ma200","ema9","ema21","ema50","wma20","slope25","roc5","roc15","accel","macd","macdh","rsi","rsiPrev","stoch","cci","z","zPrev","bbWidth","bbWidthPrev","don20","don55","priorHigh","priorLow","trRatio","adx","di","eff","fib","fibDir","fibExtension","wickUp","wickDown","body","engulf","inside","rangePos","swing","double","head","triangle","abcd","div","cloud","tk","aroon","vortex","regSlope","regZ","volumeRatio","obv","mfi","vwap","volValid","prevDir","prevBody","breakRetest","atrExpansion","trend"];
 function snapshot(a){
  const n=a.length,b=a.at(-1),p=a.at(-2),c=b[4],cl=a.map(x=>x[4]),tr=a.slice(1).map((x,i)=>Math.max(x[2]-x[3],Math.abs(x[2]-a[i][4]),Math.abs(x[3]-a[i][4]))),atr=mean(tr.slice(-14));
  if(!(atr>0)||n!==201)throw Error("history");
  const sma=k=>mean(cl.slice(-k)),dist=x=>(c-x)/atr,roc=k=>Math.log(c/cl.at(-1-k)),stats=v=>{const u=mean(v);return [u,Math.sqrt(mean(v.map(x=>(x-u)**2)))];};
  const rsi=v=>{const d=v.slice(-15).slice(1).map((x,i)=>x-v.slice(-15)[i]),up=d.reduce((s,x)=>s+Math.max(0,x),0),dn=d.reduce((s,x)=>s+Math.max(0,-x),0);return up+dn?100*up/(up+dn):50;};
  const [mu,sd]=stats(cl.slice(-20)),[muP,sdP]=stats(cl.slice(-21,-1)),[hi,lo]=[max(a.slice(-21,-1),2),min(a.slice(-21,-1),3)],hi55=max(a.slice(-56,-1),2),lo55=min(a.slice(-56,-1),3);
  const mac=cl.map((_,i)=>i<26?0:ema(cl.slice(0,i+1),12)-ema(cl.slice(0,i+1),26)),macd=mac.at(-1),macdh=macd-ema(mac.slice(26),9);
  const dx=[],di=[];for(let i=n-28;i<n;i++){let pp=0,mm=0,tt=0;for(let j=i-13;j<=i;j++){const u=a[j][2]-a[j-1][2],v=a[j-1][3]-a[j][3];pp+=u>v&&u>0?u:0;mm+=v>u&&v>0?v:0;tt+=tr[j-1];}di.push(ratio(pp-mm,tt));dx.push(100*ratio(Math.abs(pp-mm),pp+mm));}
  const piv=[];for(let i=n-80;i<n-2;i++){let z=a[i],w=a.slice(i-2,i+3);const h=w.every((v,k)=>k===2||z[2]>v[2]),l=w.every((v,k)=>k===2||z[3]<v[3]);if(h===l)continue;const q={i,t:h?1:-1,v:h?z[2]:z[3]};if(piv.length&&piv.at(-1).t===q.t){if(q.t*q.v>q.t*piv.at(-1).v)piv[piv.length-1]=q;}else piv.push(q);}
  let fib=0,fibDir=0,fibExtension=0,swing=0,dbl=0,head=0,abcd=0,div=0,triangle=0;
  if(piv.length>=2){const [x,y]=piv.slice(-2);let d=y.v-x.v;if(Math.abs(d)>atr){fib=(y.v-c)/d;fibDir=sgn(d);fibExtension=(c-x.v)/d;}}
  if(piv.length>=4){const [x,y,z,t]=piv.slice(-4);if(x.t===z.t&&y.t===t.t){swing=sgn(z.v-x.v)===sgn(t.v-y.v)?sgn(z.v-x.v):0;const same=Math.abs(t.v-y.v)<=.45*atr,depth=Math.abs(z.v-y.v)>=atr;if(same&&depth&&t.t*(c-z.v)<0)dbl=-t.t;const ab=Math.abs(y.v-x.v),cd=Math.abs(t.v-z.v),bc=Math.abs(z.v-y.v);if(ab>atr&&Math.abs(cd/ab-1)<=.15&&bc/ab>=.382&&bc/ab<=.886&&t.t*(c-t.v)<0)abcd=-t.t;const r1=rsi(cl.slice(0,y.i+1)),r2=rsi(cl.slice(0,t.i+1));if(t.t*(t.v-y.v)>0&&t.t*(r2-r1)<-5)div=-t.t;const highs=piv.filter(q=>q.t===1).slice(-2),lows=piv.filter(q=>q.t===-1).slice(-2);if(highs.length===2&&lows.length===2&&highs[1].v<highs[0].v&&lows[1].v>lows[0].v)triangle=c>highs[1].v?1:c<lows[1].v?-1:0;}}
  if(piv.length>=5){const [x,y,z,t,u]=piv.slice(-5);if(x.t===z.t&&z.t===u.t&&Math.abs(x.v-u.v)<.6*atr&&z.t*(z.v-Math.max(x.t*x.v,u.t*u.v)*z.t)>.5*atr&&u.t*(c-(y.v+t.v)/2)<0)head=-u.t;}
  const typical=a.slice(-20).map(z=>(z[2]+z[3]+z[4])/3),tp=typical.at(-1),tm=mean(typical),md=mean(typical.map(x=>Math.abs(x-tm))),lo14=min(a.slice(-14),3),hi14=max(a.slice(-14),2);
  const ten=(max(a.slice(-9),2)+min(a.slice(-9),3))/2,kij=(max(a.slice(-26),2)+min(a.slice(-26),3))/2,spanA=(ten+kij)/2,spanB=(max(a.slice(-52),2)+min(a.slice(-52),3))/2;
  const reg=cl.slice(-25),center=12,rs=reg.reduce((s,z,i)=>s+(i-center)*(z-mean(reg)),0)/1300,fit=mean(reg)+rs*center,err=Math.sqrt(mean(reg.map((z,i)=>(z-mean(reg)-rs*(i-center))**2)));
  const recent=a.slice(-20),volValid=recent.every(z=>Number.isFinite(z[5])&&z[5]>0),vol=volValid?mean(recent.map(z=>z[5])):0;let obv=0,mfUp=0,mfDn=0,vw=0,vsum=0;
  if(volValid){for(let i=0;i<recent.length;i++){const z=recent[i],last=i?recent[i-1]:a.at(-21),t=(z[2]+z[3]+z[4])/3,old=(last[2]+last[3]+last[4])/3;obv+=sgn(z[4]-last[4])*z[5];if(t>old)mfUp+=t*z[5];if(t<old)mfDn+=t*z[5];vw+=t*z[5];vsum+=z[5];}}
  let vp=0,vm=0;for(let i=n-14;i<n;i++){vp+=Math.abs(a[i][2]-a[i-1][3]);vm+=Math.abs(a[i][3]-a[i-1][2]);}
  const ma25=sma(25),ma50=sma(50),ma100=sma(100),ma200=sma(200),prevDir=sgn(p[4]-p[1]),body=(c-b[1])/atr,prevBody=(p[4]-p[1])/atr;
  const trend=ma25>ma50&&ma50>ma100&&c>ma25?1:ma25<ma50&&ma50<ma100&&c<ma25?-1:0;
  const eng=body>0&&prevBody<0&&b[1]<=p[4]&&c>=p[1]?1:body<0&&prevBody>0&&b[1]>=p[4]&&c<=p[1]?-1:0;
  const highIdx=a.slice(-25).findLastIndex(z=>z[2]===max(a.slice(-25),2)),lowIdx=a.slice(-25).findLastIndex(z=>z[3]===min(a.slice(-25),3));
  const retestHi=max(a.slice(-23,-3),2),retestLo=min(a.slice(-23,-3),3),br=p[4]>retestHi&&b[3]<=retestHi+.15*atr&&c>retestHi?1:p[4]<retestLo&&b[2]>=retestLo-.15*atr&&c<retestLo?-1:0;
  return {atr:atr/c,ma25:dist(ma25),ma50:dist(ma50),ma100:dist(ma100),ma200:dist(ma200),ema9:dist(ema(cl,9)),ema21:dist(ema(cl,21)),ema50:dist(ema(cl,50)),wma20:dist(cl.slice(-20).reduce((s,z,i)=>s+z*(i+1),0)/210),slope25:(ma25-mean(cl.slice(-26,-1)))/atr,roc5:roc(5),roc15:roc(15),accel:roc(5)-Math.log(cl.at(-6)/cl.at(-11)),macd:macd/atr,macdh:macdh/atr,rsi:rsi(cl),rsiPrev:rsi(cl.slice(0,-1)),stoch:100*ratio(c-lo14,hi14-lo14),cci:ratio(tp-tm,.015*md),z:ratio(c-mu,sd),zPrev:ratio(p[4]-muP,sdP),bbWidth:4*sd/atr,bbWidthPrev:4*sdP/atr,don20:c>hi?1:c<lo?-1:0,don55:c>hi55?1:c<lo55?-1:0,priorHigh:dist(hi),priorLow:dist(lo),trRatio:tr.at(-1)/atr,adx:mean(dx.slice(-14)),di:di.at(-1),eff:ratio(Math.abs(c-cl.at(-21)),cl.slice(-21).slice(1).reduce((s,z,i)=>s+Math.abs(z-cl.slice(-21)[i]),0)),fib,fibDir,fibExtension,wickUp:(b[2]-Math.max(b[1],c))/atr,wickDown:(Math.min(b[1],c)-b[3])/atr,body,engulf:eng,inside:Number(b[2]<p[2]&&b[3]>p[3]),rangePos:ratio(c-lo,hi-lo),swing,double:dbl,head,triangle,abcd,div,cloud:c>Math.max(spanA,spanB)?1:c<Math.min(spanA,spanB)?-1:0,tk:sgn(ten-kij),aroon:(highIdx-lowIdx)/24,vortex:ratio(vp-vm,mean(tr.slice(-14))*14),regSlope:rs/atr,regZ:ratio(c-fit,err),volumeRatio:volValid?b[5]/vol:0,obv:volValid?obv/vsum:0,mfi:volValid?100*ratio(mfUp,mfUp+mfDn):0,vwap:volValid?dist(vw/vsum):0,volValid:Number(volValid),prevDir,prevBody,breakRetest:br,atrExpansion:atr/mean(tr.slice(-50)),trend};
 }
 const rules=[],add=(id,family,mode,fn)=>rules.push({id,family,mode,fn}),cross=(a,b)=>a>b?1:a<b?-1:0,osc=(x,low,hi)=>x<=low?1:x>=hi?-1:0;
 add("sma25_50","S01","trend",s=>cross(s.ma50,s.ma25));
 add("sma50_100","S01","trend",s=>cross(s.ma100,s.ma50));
 add("sma100_200","S01","trend",s=>cross(s.ma200,s.ma100));
 add("ema9_21","S01","trend",s=>cross(s.ema21,s.ema9));
 add("ema21_50","S01","trend",s=>cross(s.ema50,s.ema21));
 add("wma20_price","S01","trend",s=>sgn(s.wma20));
 add("hierarchy_25_50_100_200","S02","trend",s=>s.ma25>0&&s.ma25<s.ma50&&s.ma50<s.ma100&&s.ma100<s.ma200?1:s.ma25<0&&s.ma25>s.ma50&&s.ma50>s.ma100&&s.ma100>s.ma200?-1:0);
 add("ma25_pullback","S02","trend",s=>Math.abs(s.ma25)<.5?sgn(s.slope25):0);
 add("roc5","S03","trend",s=>sgn(s.roc5));
 add("roc15","S03","trend",s=>sgn(s.roc15));
 add("momentum_acceleration","S03","trend",s=>sgn(s.roc5)===sgn(s.accel)?sgn(s.roc5):0);
 add("macd_histogram","S04","trend",s=>sgn(s.macdh));
 add("macd_zero_confluence","S04","trend",s=>sgn(s.macd)===sgn(s.macdh)?sgn(s.macd):0);
 for(const a of [20,25,30])add("adx_di_"+a,"S05","trend",s=>s.adx>=a?sgn(s.di):0);
 for(const a of [20,30,40])add("rsi_"+a,"S06","range",s=>osc(s.rsi,a,100-a));
 add("rsi_reentry","S06","range",s=>s.rsiPrev<=30&&s.rsi>30?1:s.rsiPrev>=70&&s.rsi<70?-1:0);
 add("stochastic20_80","S06","range",s=>osc(s.stoch,20,80));
 add("cci100","S06","range",s=>osc(s.cci,-100,100));
 for(const a of [1.5,2,2.5])add("zscore_"+a,"S07","range",s=>osc(s.z,-a,a));
 add("bb_reentry","S08","range",s=>s.zPrev<=-2&&s.z>-2?1:s.zPrev>=2&&s.z<2?-1:0);
 add("bb_breakout","S08","trend",s=>Math.abs(s.z)>=2?sgn(s.z):0);
 add("keltner_breakout","S08","trend",s=>Math.abs(s.ema21)>=2?sgn(s.ema21):0);
 add("donchian20","S09","trend",s=>s.don20);
 add("donchian55","S09","trend",s=>s.don55);
 add("range_filter_atr","S10","trend",s=>s.trRatio>=1.5?sgn(s.body):0);
 add("atr_expansion","S10","trend",s=>s.atrExpansion>=1.25?sgn(s.roc5):0);
 add("bb_keltner_squeeze_proxy","S10","trend",s=>s.bbWidthPrev<3&&s.bbWidth>s.bbWidthPrev*1.1?sgn(s.body):0);
 for(const a of [.382,.5,.618,.786])add("fib_retrace_"+a,"S11","trend",s=>s.fibDir&&Math.abs(s.fib-a)<=.08?s.fibDir:0);
 add("fib_extension_1272","S11","trend",s=>s.fibDir&&s.fibExtension>=1.18&&s.fibExtension<=1.36?s.fibDir:0);
 add("fib_extension_1618","S11","trend",s=>s.fibDir&&s.fibExtension>=1.53&&s.fibExtension<=1.71?s.fibDir:0);
 add("prior_range_retest","S13","trend",s=>s.breakRetest);
 add("range_edge_bounce","S13","range",s=>s.rangePos<.1&&s.wickDown>.3?1:s.rangePos>.9&&s.wickUp>.3?-1:0);
 add("regression_trend","S14","trend",s=>Math.abs(s.regSlope)>.025?sgn(s.regSlope):0);
 add("regression_channel_revert","S14","range",s=>osc(s.regZ,-2,2));
 add("engulfing","S15","reversal",s=>s.engulf);
 add("pin_bar","S15","reversal",s=>s.wickDown>2*Math.abs(s.body)&&s.wickDown>.5&&s.wickUp<.25?1:s.wickUp>2*Math.abs(s.body)&&s.wickUp>.5&&s.wickDown<.25?-1:0);
 add("doji_rejection","S15","reversal",s=>Math.abs(s.body)<.1&&Math.max(s.wickDown,s.wickUp)>.5?sgn(s.wickDown-s.wickUp):0);
 add("triangle_break_proxy","S16","trend",s=>s.triangle);
 add("inside_bar_continuation_setup","S16","trend",s=>s.inside?s.prevDir:0);
 add("double_top_bottom_proxy","S17","reversal",s=>s.double);
 add("head_shoulders_proxy","S17","reversal",s=>s.head);
 add("abcd_ratio_proxy","S18","reversal",s=>s.abcd);
 add("rsi_swing_divergence","S19","reversal",s=>s.div);
 add("higher_high_low_structure","S20","trend",s=>s.swing);
 add("ichimoku_unshifted_cloud","S21","trend",s=>s.cloud===s.tk?s.cloud:0);
 add("aroon_recency","S22","trend",s=>Math.abs(s.aroon)>.5?sgn(s.aroon):0);
 add("vortex_differential","S22","trend",s=>Math.abs(s.vortex)>.1?sgn(s.vortex):0);
 add("obv_pressure","S23","trend",s=>s.volValid&&Math.abs(s.obv)>.2?sgn(s.obv):0);
 add("mfi20_80","S23","range",s=>s.volValid?osc(s.mfi,20,80):0);
 add("volume_breakout","S23","trend",s=>s.volValid&&s.volumeRatio>=1.5?s.don20:0);
 add("rolling_vwap_revert","S24","range",s=>s.volValid?osc(s.vwap,-1,1):0);
 add("rolling_vwap_trend","S24","trend",s=>s.volValid?sgn(s.vwap):0);
 add("efficiency_ratio_trend","S29","trend",s=>s.eff>.4?sgn(s.roc15):0);
 add("ma_macd_rsi_confluence","S30","trend",s=>s.trend&&sgn(s.macdh)===s.trend&&sgn(s.rsi-50)===s.trend?s.trend:0);
 add("bb_rsi_confluence","S30","range",s=>s.z<-1.5&&s.rsi<35?1:s.z>1.5&&s.rsi>65?-1:0);
 add("classic_daily_pivot","S12","trend",(s,ctx)=>ctx.prevDay?sgn(ctx.price-ctx.prevDay.p):0);
 add("fib_daily_r1_s1","S12","trend",(s,ctx)=>ctx.prevDay?ctx.price>ctx.prevDay.p+.382*ctx.prevDay.r?1:ctx.price<ctx.prevDay.p-.382*ctx.prevDay.r?-1:0:0);
 add("opening_range30_utc","S25","trend",(s,ctx)=>ctx.openRange?ctx.price>ctx.openRange[0]?1:ctx.price<ctx.openRange[1]?-1:0:0);
 const registry=profiles.flatMap((p,pi)=>rules.map(r=>({id:r.id+"__"+p.join("_"),family:r.family,rule:r.id,mode:r.mode,profile:p,profileIndex:pi})));
 function observations(f){
  const a=protection.build(f.raw,f.warm),b=teacher.build(f.raw,f.warm[240].slice(-50),true);
  if(a.origins.length!==b.rows.length)throw Error("origin count");
  const agg=frames.map(k=>{const q=[];for(let i=0;i+k<=f.raw.length;i+=k){const w=f.raw.slice(i,i+k);q.push([w[0][0],w[0][1],max(w,2),min(w,3),w.at(-1)[4],w.reduce((s,z)=>s+z[5],0)]);}return (f.warm[k]||[]).concat(q);});
  const first=f.raw[0][0],slice=(t,n)=>f.raw.slice((t-first)/M,(t-first)/M+n),cache=frames.map(()=>new Map()),observations=[],labels=[],members=Object.fromEntries(registry.map(r=>[r.id,[]]));let causality=0;
  for(let i=0;i<a.origins.length;i++){
   const r=a.origins[i],q=b.rows[i];if(r.origin!==q.origin_ms)throw Error("alignment");
   const s=frames.map((k,j)=>{let ix=Math.floor((r.origin-agg[j][0][0])/(k*M));if(ix<201||ix>agg[j].length||agg[j][ix-1][0]+k*M>r.origin||agg[j][ix]&&agg[j][ix][0]<r.origin&&agg[j][ix][0]+k*M<=r.origin)throw Error("causality");const h=agg[j].slice(ix-201,ix);if(h.length!==201||h[0][0]<r.start)throw Error("purge bound");causality++;if(!cache[j].has(ix)){const z=snapshot(h);if(keys.some(k=>!Number.isFinite(z[k])))throw Error("nonfinite");cache[j].set(ix,z);}return cache[j].get(ix);});
   const t=Math.floor(r.origin/day)*day,pd=t-day,prevDay=pd>=first?slice(pd,1440):[],op=t>=first&&r.origin>=t+30*M?slice(t,30):[];
   const price=agg[0][Math.floor((r.origin-agg[0][0][0])/M)-1][4],ctx={price,prevDay:prevDay.length===1440?{p:(max(prevDay,2)+min(prevDay,3)+prevDay.at(-1)[4])/3,r:max(prevDay,2)-min(prevDay,3)}:null,openRange:op.length===30?[max(op,2),min(op,3)]:null};
   observations.push([r.origin,r.start,r.settled,r.scale,r.x,s.map(z=>keys.map(k=>z[k]))]);
   const dict=[null],map=new Map(),indices=q.cube.map(c=>{if(c===null)return 0;if(!Number.isFinite(c[0])||!Number.isFinite(c[1])||c[0]>c[1])throw Error("label");const k=JSON.stringify(c);if(!map.has(k)){map.set(k,dict.length);dict.push(c);}return map.get(k);});
   if(indices.length!==128||indices.some((j,k)=>JSON.stringify(dict[j])!==JSON.stringify(q.cube[k])))throw Error("tensor");
   labels.push([r.origin,dict,indices]);
   for(const [pi,p] of profiles.entries()){
    const [h,m,l]=p.map(k=>s[frames.indexOf(k)]),ht=sgn(h.ma100-h.ma25),lt=sgn(l.body);
    for(const rule of rules){const d=rule.fn(m,ctx);if(d!==1&&d!==-1)continue;
     const pass=lt===d&&(rule.mode==="trend"?ht===d&&sgn(h.roc15)===d:rule.mode==="range"?h.adx<25||h.eff<.35:ht===-d||h.trend===0);
     if(pass)members[rule.id+"__"+p.join("_")].push([i,d]);}
   }
  }
  const metrics={};
  for(const reg of registry){const events=members[reg.id];let candidates=0,positive=0,negative=0,neutral=0,uncertain=0,stressPositive=0,noEligible=0,positiveOrigins=0,highOrigins=0,days=new Set(),last=-Infinity,nonoverlap=0;
   for(const [i,d] of events){const [origin,_,settled,scale]=observations[i],q=labels[i],cells=q[2].slice(d===1?0:64,d===1?64:128).map(k=>q[1][k]).filter(Boolean);if(!cells.length)noEligible++;if(scale>=highCut)highOrigins++;days.add(Math.floor(origin/day));if(origin>last){nonoverlap++;last=settled;}positiveOrigins+=Number(cells.some(c=>c[0]>margin));for(const c of cells){candidates++;if(c[0]>margin)positive++;else if(c[1]<-margin)negative++;else if(c[0]>=-margin&&c[1]<=margin)neutral++;else uncertain++;if(c[0]-stress>margin)stressPositive++;}}
   if(positive+negative+neutral+uncertain!==candidates)throw Error("label conservation");
   metrics[reg.id]={signals:events.length,highOrigins,days:days.size,nonoverlap,candidates,positive,negative,neutral,uncertain,stressPositive,noEligible,positiveOrigins};
  }
  return {observations,labels,members,metrics,causality,originCount:observations.length};
 }
 const train=observations(folds[0]),validation=observations(folds[1]);
 if(Math.max(...train.observations.map(r=>r[2]))>=Math.min(...validation.observations.map(r=>r[1])))throw Error("purge");
 const summary={templates:rules.length,variants:registry.length,coveredFamilies:[...new Set(rules.map(r=>r.family))].sort(),trainOrigins:train.originCount,validationOrigins:validation.originCount,causalityChecks:train.causality+validation.causality,trainSignals:Object.values(train.metrics).reduce((s,r)=>s+r.signals,0),validationSignals:Object.values(validation.metrics).reduce((s,r)=>s+r.signals,0),trainCandidateMemberships:Object.values(train.metrics).reduce((s,r)=>s+r.candidates,0),validationCandidateMemberships:Object.values(validation.metrics).reduce((s,r)=>s+r.candidates,0),nonemptyBoth:registry.filter(r=>train.metrics[r.id].signals>0&&validation.metrics[r.id].signals>0).length,both20:registry.filter(r=>train.metrics[r.id].nonoverlap>=20&&validation.metrics[r.id].nonoverlap>=20).length,trainNoSignals:registry.filter(r=>!train.metrics[r.id].signals).length,validationNoSignals:registry.filter(r=>!validation.metrics[r.id].signals).length,purge:true,testLoaded:false,qualified:false};
 return {registry,frames,keys,profiles,summary,train,validation,highCut,margin,stress};
}
module.exports={run};
