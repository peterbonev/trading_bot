'use strict';
function mtf(e,h4,h1,m15,fold){
 const H=3600000,profiles=[240,60,15],reg=e.registry.filter(r=>r.profile.join(",")===profiles.join(",")&&!["S27","S28","S31"].includes(r.family));let counts=Object.fromEntries(reg.map(r=>[r.id,{signals:0,positive:0,negative:0,neutral:0,uncertain:0}])),rows=[];
 for(const [a,step] of [[h4,4*H],[h1,H],[m15,H/4]]){if(!Array.isArray(a)||a.length<403||a.some((x,i)=>x.length!==6||!x.every(Number.isFinite)||x[3]<=0||x[2]<Math.max(x[1],x[4])||x[3]>Math.min(x[1],x[4])||x[5]<0||(i&&x[0]-a[i-1][0]!==step)))throw Error("integrity");}
 const mean=x=>x.reduce((s,v)=>s+v,0)/x.length,sign=Math.sign;
 function completed(a,step,t){let j=Math.floor((t-a[0][0])/step);if(j<403||j>a.length||a[j-1][0]+step>t)throw Error("coverage");return a.slice(j-403,j);}
 function cube(i,atr){let out=[];for(let side of [1,-1])for(let n of [1,4,12,24])for(let sl of [.25,.5,.75,1])for(let tp of [.5,1,1.5,2]){if(tp/sl<1.1||!(atr>0)){out.push(null);continue;}let entry=h1[i+1][1],stop=entry-side*sl*atr,target=entry+side*tp*atr;if(stop<=0||target<=0){out.push(null);continue;}let net=x=>10000*side*(x-entry)/entry-10,cell=null;for(let j=i+1;j<=i+n;j++){let [_,o,hi,lo,c]=h1[j],adverse=side===1?lo:hi,favorable=side===1?hi:lo;if(side*(o-stop)<=0){cell=[net(o),net(o),j-i,"gap_stop"];break;}if(side*(o-target)>=0){cell=[net(target),net(target),j-i,"gap_target_assumed_limit"];break;}let hitS=side*(adverse-stop)<=0,hitT=side*(favorable-target)>=0;if(hitS&&hitT){cell=[net(stop),net(target),j-i,"ambiguous"];break;}if(hitS||hitT){let p=net(hitS?stop:target);cell=[p,p,j-i,hitS?"stop":"target"];break;}if(j===i+n){let p=net(c);cell=[p,p,j-i,"horizon"];}}out.push(cell);}return out;}
 for(let i=402;i<h1.length-24;i++){let t=h1[i][0]+H,high=completed(h4,4*H,t),mid=completed(h1,H,t),low=completed(m15,H/4,t),price=mid.at(-1)[4],hc=high.map(z=>z[4]),ht=sign(mean(hc.slice(-25))-mean(hc.slice(-100))),hm=sign(Math.log(hc.at(-1)/hc.at(-16))),hd=e.indicators(high,14),ld=sign(low.at(-1)[4]-low.at(-1)[1]),ind=new Map(),piv=new Map(),signals=[],cells=cube(i,e.indicators(mid,14).atr);
 for(const r of reg){let p=r.params,d=0,mode="trend",v;if(p.n){if(!ind.has(p.n))ind.set(p.n,e.indicators(mid,p.n));v=ind.get(p.n);}if(p.swing){if(!piv.has(p.swing))piv.set(p.swing,e.pivots(mid,p.swing));}
 switch(r.rule){
 case "wilder_rsi":mode="range";d=v.rsi<=p.threshold?1:v.rsi>=100-p.threshold?-1:0;break;
 case "wilder_dx_smooth_v1":d=v.adx>=p.threshold?sign(v.di):0;break;
 case "ema_wilder_atr_channel":d=Math.abs(v.atrDistance)>=p.k?sign(v.atrDistance):0;break;
 case "rolling_z":mode="range";d=Math.abs(v.z)>=p.k?-sign(v.z):0;break;
 case "donchian":d=v.don;break;
 case "fib_level":{let q=piv.get(p.swing);if(q.length>=2){let [a,b]=q.slice(-2),leg=b.v-a.v;if(leg!==0&&mid.length-1-b.confirmed<=24){let z=p.r<1?(b.v-price)/leg:(price-a.v)/leg;if(Math.abs(z-p.r)<=p.r*p.tol)d=sign(leg);}}break;}
 case "impulse_nontruncated":{mode="reversal";let q=piv.get(p.swing),w=e.waveHypotheses(q).filter(z=>z.indices.at(-1)===q.at(-1)?.i),s=new Set(w.map(z=>z.side));if(s.size===1&&mid.length-1-q.at(-1).confirmed<=24)d=-[...s][0];break;}
 default:{mode="reversal";let q=piv.get(p.swing),g=e.geometry(q.slice(-5).map(z=>z.v),p.tol);if(g?.matches.includes(r.rule)&&mid.length-1-q.at(-1).confirmed<=24)d=g.side;}}
 if(!d||ld!==d||!(mode==="trend"?ht===d&&hm===d:mode==="range"?hd.adx<25:ht===-d||!ht))continue;signals.push([r.id,d]);let c=counts[r.id];c.signals++;for(let j=d===1?0:64;j<(d===1?64:128);j++){let z=cells[j];if(z)c[e.disposition(z[0],z[1])]++;}}
 rows.push({origin:t,featureStart:Math.min(high[0][0],mid[0][0],low[0][0]),settled:h1[i+24][0]+H,signals,cells});}
 return {fold,profile:profiles,counts,rows};
}
module.exports={mtf};
