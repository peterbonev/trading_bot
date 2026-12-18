/* Research-only compiler, consumes pinned validated M1/30m/H1/H4 and original teacher. 31 fixed-scale features; no entry or outcome in x. */
function compile(raw,pre,teacher){
 const M=60000,frames=[1,5,15,30,60,240],periods=[25,50,100,200];
 const aggregate=k=>{const a=[];for(let i=0;i+k<=raw.length;i+=k){const s=raw.slice(i,i+k);a.push([s[0][0],s[0][1],Math.max(...s.map(x=>x[2])),Math.min(...s.map(x=>x[3])),s.at(-1)[4],s.reduce((t,x)=>t+x[5],0)])}return a};
 const bars=frames.map(k=>(pre.find(v=>v.minutes===k)?.rows??[]).concat(aggregate(k)));
 const result=[];
 for(const r of teacher.rows){
 const origin=r.origin_ms,x=[],starts=[];let valid=true;
 for(let f=0;f<6;f++){const k=frames[f],b=bars[f],end=origin-origin%(k*M),i=Math.floor((end-b[0][0])/(k*M));if(i<200||i>b.length){valid=false;break}
 const h=b.slice(i-200,i),last=h.at(-1)[4];if(h[0][0]!==end-200*k*M||h.at(-1)[0]!==end-k*M)throw Error("feature gap");
 starts.push(h[0][0]);for(const p of periods){const ma=h.slice(-p).reduce((s,z)=>s+z[4],0)/p;x.push(Math.max(-5,Math.min(5,100*(last/ma-1))))}
 x.push(Math.max(-5,Math.min(5,100*(last/h.at(-6)[4]-1))));
 }
 if(!valid)continue;
 const i=(origin-raw[0][0])/M;let sum=0,w=0;for(let k=0;k<60;k++){let j=i-1-k,a=.94**k,v=Math.log(raw[j][4]/raw[j-1][4]);sum+=a*v*v;w+=a}
 const vol=10000*Math.sqrt(60*sum/w);x.push(Math.min(5,vol/50));result.push({origin,settled:r.label_end_ms,x,vol,start:Math.min(...starts),cube:r.cube,action:r.action});
 }return result;
}
if(typeof module!=='undefined')module.exports={compile};
