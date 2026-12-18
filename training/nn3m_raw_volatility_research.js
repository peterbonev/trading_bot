/* NN.3M raw-bar diagnostic: no executable quotes or production integration. */
function reconstruct(raw,h4){
 const M=60000,frames=[1,5,15,30,60,240],periods=[25,50,100,200],mean=a=>a.reduce((s,x)=>s+x,0)/a.length;
 function validate(a,step){if(!a.length||a[0][0]%step)throw Error("alignment");for(let i=0;i<a.length;i++){const b=a[i];if(b.length!==6||!b.every(Number.isFinite)||b[0]!==a[0][0]+i*step||b[3]<=0||b[3]>Math.min(b[1],b[4])||b[2]<Math.max(b[1],b[4])||b[5]<0)throw Error("bar");}}
 validate(raw,M);validate(h4,240*M);if(h4.at(-1)[0]+240*M!==raw[0][0]||raw[0][0]%(240*M))throw Error("warmup");
 const all=frames.map(k=>{const a=[];for(let i=0;i+k<=raw.length;i+=k){const q=raw.slice(i,i+k);a.push([q[0][0],q[0][1],Math.max(...q.map(b=>b[2])),Math.min(...q.map(b=>b[3])),q.at(-1)[4],0]);}return k===240?h4.concat(a):a;});
 const rows=[],coverage=frames.map(()=>periods.map(()=>0)),full=frames.map(()=>0);
 for(let i=3000;i+60<=raw.length;i+=15){const origin=raw[i][0],x=[],optional=[],starts=[];let atrH1=0;
 for(let f=0;f<6;f++){const a=all[f].filter(b=>b[0]+frames[f]*M<=origin).slice(-201);if(a.length<50)throw Error("50 closed bars");starts.push(a[0][0]);const b=a.at(-1),c=b[4],tr=a.slice(-14).map((z,j)=>{const p=a[a.length-15+j][4];return Math.max(z[2]-z[3],Math.abs(z[2]-p),Math.abs(z[3]-p));}),atr=mean(tr);if(!(atr>0))throw Error("ATR");if(f===4)atrH1=atr;
 const hist=a.slice(-50);let v=0;for(let j=1;j<hist.length;j++){const r=Math.log(hist[j][4]/hist[j-1][4]);v=j===1?r*r:.94*v+.06*r*r;}if(!(v>0))throw Error("EWMA");
 const clip=z=>Math.max(-8,Math.min(8,z));
 x.push(clip((b[4]-b[1])/atr),clip((b[2]-Math.max(b[1],b[4]))/atr),clip((Math.min(b[1],b[4])-b[3])/atr));
 for(const k of [1,5,15])x.push(clip(Math.log(c/a.at(-1-k)[4])/Math.sqrt(v*k)));
 for(let j=0;j<4;j++){const n=periods[j];let d=null,s=null;if(a.length>=n){coverage[f][j]++;d=clip((c-mean(a.slice(-n).map(z=>z[4])))/atr);}if(a.length>=n+1)s=clip((c-a.at(-1-n)[4])/(n*atr));optional.push(d,s);if(j<2)x.push(d??0,s??0);}
 if(a.length>=201)full[f]++;
 }
 const entry=raw[i][1],scale=10000*atrH1/entry,costRatio=10/scale,cube=[];
 for(let side of [1,-1])for(let horizon of [5,15,30,60])for(let stop of [.25,.5,.75,1])for(let target of [.5,1,1.5,2])for(let mode of [0,1]){
 if((target-costRatio)/(stop+costRatio)<1.1){cube.push(null);continue;}
 let sl=-stop,tp=target,reset=false,lo=0,hi=0,offset=horizon-1;
 const signed=p=>side*(p-entry)/atrH1;
 for(let j=0;j<horizon;j++){const b=raw[i+j],o=signed(b[1]),a=signed(b[2]),z=signed(b[3]),l=Math.min(a,z),h=Math.max(a,z),c=signed(b[4]);if(o<=sl){lo=hi=o;offset=j;break;}if(o>=tp){lo=hi=tp;offset=j;break;}if(l<=sl&&h>=tp){lo=sl;hi=tp;offset=j;break;}if(l<=sl){lo=hi=sl;offset=j;break;}if(h>=tp){lo=hi=tp;offset=j;break;}lo=hi=c;
 // Only completed M1 information; reset effective on next bar. Never widen stop.
 if(mode===1&&!reset&&j+1<horizon&&c>=.5*target&&j>=2&&side*(b[4]-raw[i+j-2][4])>0){tp=target+.5;sl=Math.max(sl,c-.5);reset=true;}
 }
 cube.push({lo,hi,offset,reset});
 }
 rows.push({origin,start:Math.min(...starts),settled:origin+60*M-1,x,optional,scale,costRatio,cube});
 }
 return {rows,coverage,full,frames,periods};
}

function study(A,B){
 const a=A.rows,b=B.rows,P={highCut:17.17657584273166,radius:.65,axis:2.5,minDays:3,minPerDay:2,stressBps:5,win:.85,marginBps:1};
 if(a.at(-1).settled>=Math.min(...b.map(r=>r.start)))throw Error("purge");
 const dist=(r,s)=>{let sum=0;for(let i=0;i<r.x.length;i++){const d=r.x[i]-s.x[i];if(Math.abs(d)>P.axis)return false;sum+=d*d;}return Math.sqrt(sum/r.x.length)<=P.radius;};
 function recognize(bank,r){let near=bank.filter(s=>s.settled<r.origin&&dist(r,s));return r.cube.map((c,j)=>{if(!c)return {state:0};let last=-Infinity;const days=new Map();for(const s of near){const d=s.cube[j],day=Math.floor(s.origin/86400000);if(!d||s.origin<=last||Math.floor(s.settled/86400000)!==day)continue;const v=days.get(day)||[0,0,0,0,0];v[0]++;v[1]+=d.lo;v[2]+=d.hi;v[3]+=Number(d.lo*r.scale>15);v[4]+=Number(s.scale>=P.highCut);days.set(day,v);last=s.settled;}const ds=[...days.values()].filter(d=>d[0]>=P.minPerDay);if(ds.length<P.minDays)return {state:1};const lo=Math.min(...ds.map(d=>d[1]/d[0]*r.scale-15)),hi=Math.max(...ds.map(d=>d[2]/d[0]*r.scale-10)),w=Math.min(...ds.map(d=>d[3]/d[0]));const cross=ds.some(d=>d[4]>0)&&ds.some(d=>d[4]<d[0]);return {state:hi< -P.marginBps?2:lo>P.marginBps&&w>=P.win&&cross?3:1,lo,cross};});}
 function gather(rows,bank,online){const counts=[0,0,0,0],out=[],samples=[];let high=0;for(const r of rows){if(r.scale>=P.highCut){high++;const states=recognize(bank,r);out.push({r,states});let n=states.filter(s=>s.state===1).length;for(let j=0;j<states.length;j++){counts[states[j].state]++;if(states[j].state===1){const c=r.cube[j];samples.push({r,j,y:c.lo,p:Number(c.lo*r.scale>10),weight:1/n});}}}if(online)bank.push(r);}return {counts,high,out,samples};}
 const tr=gather(a,[],true),ca=gather(b,a,false);
 const D=66,H=12;let seed=839;const rand=()=>{seed=(Math.imul(seed,1664525)+1013904223)>>>0;return seed/4294967296;};
 const net={w:Array.from({length:H},()=>Array.from({length:D+1},()=>.1*(rand()-.5))),v:Array.from({length:2},()=>Array.from({length:H+1},()=>.1*(rand()-.5)))};
 function input(r,j){let k=Math.floor(j/2);return [...r.x.map(z=>z/8),Math.min(2,r.costRatio),k<64?1:-1,(Math.floor(k/16)%4)/3,(Math.floor(k/4)%4)/3,(k%4)/3,j%2];}
 function forward(x){if(x.length!==D)throw Error("dimension");const h=net.w.map(w=>{let s=w[D];for(let j=0;j<D;j++)s+=x[j]*w[j];return Math.tanh(s);});const z=net.v.map(w=>{let s=w[H];for(let i=0;i<H;i++)s+=w[i]*h[i];return s;});return {h,p:1/(1+Math.exp(-Math.max(-50,Math.min(50,z[0])))),y:z[1]};}
 const priors=Array.from({length:256},()=>[0,0,0]);for(const s of tr.samples){const p=priors[s.j];p[0]++;p[1]+=s.p;p[2]+=s.y;}
 const order=tr.samples.map((_,i)=>i),history=[];
 for(let e=0;e<5;e++){for(let i=order.length-1;i>0;i--){const j=Math.floor(rand()*(i+1));[order[i],order[j]]=[order[j],order[i]];}let loss=0;for(const k of order){const s=tr.samples[k],x=input(s.r,s.j),z=forward(x),dp=z.p-s.p,dy=z.y-s.y,g=Math.max(-1,Math.min(1,dy)),lr=.002*Math.min(2,s.weight*64);loss+=-(s.p*Math.log(Math.max(1e-12,z.p))+(1-s.p)*Math.log(Math.max(1e-12,1-z.p)))+(Math.abs(dy)<=1?.5*dy*dy:Math.abs(dy)-.5);const dh=z.h.map((h,i)=>(dp*net.v[0][i]+g*net.v[1][i])*(1-h*h));for(let i=0;i<H;i++){net.v[0][i]-=lr*dp*z.h[i];net.v[1][i]-=lr*g*z.h[i];for(let j=0;j<D;j++)net.w[i][j]-=lr*dh[i]*x[j];net.w[i][D]-=lr*dh[i];}net.v[0][H]-=lr*dp;net.v[1][H]-=lr*g;}history.push(loss/order.length);}
 function pred(r,j,mode){if(mode==="prior"){const [n,w,y]=priors[j];return {p:(w+1)/(n+2),y:n?y/n:0};}return forward(input(r,j));}
 function metrics(mode){let brier=0,se=0;for(const s of ca.samples){const z=pred(s.r,s.j,mode);brier+=(z.p-s.p)**2;se+=((z.y-s.y)*s.r.scale)**2;}return {n:ca.samples.length,brier:brier/ca.samples.length,rmseBps:Math.sqrt(se/ca.samples.length)};}
 function replay(mode,rows,denom){let last=-Infinity,n=0,wins=0,net=0,stress=0,resets=0;for(const {r,states} of rows){let j=-1,best=0;for(let k=0;k<256;k++){const s=states[k];if(mode==="minimax"?s.state!==3:s.state!==1)continue;const z=mode==="minimax"?{p:1,y:s.lo}:pred(r,k,mode);const score=mode==="minimax"?z.y:z.y*r.scale-15;if(z.p>=P.win&&score>best){best=score;j=k;}}if(j<0||r.origin<=last)continue;const c=r.cube[j],p=c.lo*r.scale-10;n++;wins+=Number(p>0);net+=p;stress+=p-5;resets+=Number(c.reset);last=r.settled;}return {trades:n,wins,accuracy:n?wins/n:null,coverage:n/denom,netBps:net,stressBps:stress,resets,qualified:false};}
 function surface(rows){let pairs=0,changed=0,resets=0,worse=0,better=0;for(const r of rows)for(let j=0;j<256;j+=2){const a=r.cube[j],b=r.cube[j+1];if(!a||!b)continue;pairs++;resets+=Number(b.reset);if(a.lo!==b.lo||a.hi!==b.hi){changed++;worse+=Number(b.lo<a.lo);better+=Number(b.lo>a.lo);}}return {pairs,changed,resets,worse,better};}
 return {policy:P,train:{origins:a.length,high:tr.high,counts:tr.counts,samples:tr.samples.length,surface:surface(a)},calibration:{origins:b.length,high:ca.high,counts:ca.counts,samples:ca.samples.length,surface:surface(b)},history,metrics:{prior:metrics("prior"),specialist:metrics("specialist")},replay:Object.fromEntries(["prior","specialist","minimax"].map(m=>[m,replay(m,ca.out,b.length)])),architecture:[D,H,2],net,priors,testLoaded:false,qualified:false};
}
module.exports={reconstruct,study};
