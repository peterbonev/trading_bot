'use strict';
function corpus(e,a,b,fold){
 const n=a.length;if(n!==b.length||n<450)throw Error("coverage");for(let i=0;i<n;i++)for(const x of [a,b]){let z=x[i];if(z.length!==6||!z.every(Number.isFinite)||z[0]!==a[i][0]||(i&&z[0]-x[i-1][0]!==3600000)||z[3]<=0||z[2]<Math.max(z[1],z[4])||z[3]>Math.min(z[1],z[4])||z[5]<0)throw Error("bar integrity");}
 const rows=[],counts={positive:0,negative:0,neutral:0,uncertain:0};let memberships=0;
 for(let i=402;i<n-24;i++){let h=a.slice(i-402,i+1),g=b.slice(i-402,i+1),features={},signals=[],t=a[i][0]+3600000;
 for(const p of [30,60,120,240]){let z=e.pair(h,g,p);features[p]=z;if(!z)continue;for(const k of [1.5,2,2.5]){if(z.ratioZ!==null&&Math.abs(z.ratioZ)>=k)signals.push({rule:"log_ratio_reversion",n:p,k,side:-Math.sign(z.ratioZ),beta:1});if(z.z!==null&&Math.abs(z.z)>=k&&z.beta>0)signals.push({rule:"residual_reversion_candidate",n:p,k,side:-Math.sign(z.z),beta:z.beta});}}
 const outcomes=signals.map(s=>{let cs=[1,4,12,24].map(horizon=>{let j=i+horizon,ra=a[j][4]/a[i+1][1]-1,rb=b[j][4]/b[i+1][1]-1,gross=10000*s.side*(ra-s.beta*rb)/(1+Math.abs(s.beta)),net=gross-10,stressed=net-5,label=e.disposition(net,net);counts[label]++;return {horizon,gross,net,stressed,label};});memberships++;return {...s,cells:cs};});rows.push({origin:t,featureStart:a[i-402][0],settled:a[i+24][0]+3600000,features,outcomes});}
 return {fold,rows,counts,memberships,first:rows[0].origin,last:rows.at(-1).origin};
}
module.exports={corpus};
