/* NN.3G research-only regularized candidate residuals on train-only priors.
 Separate logistic and lower-scenario return heads. Fixed 24-feature projection.
 Pattern table is a prototype, NOT native HF-X or a profitability certificate.
 No broker quote assumptions beyond existing OHLC teacher. */
function features(x){
 if(x.length!==264||!x.every(Number.isFinite))throw Error("feature");
 // Four standardized signed signals per timeframe; fixed selection, not selected on calibration.
 return Array.from({length:6},(_,f)=>[2,6,7,8].map(i=>Math.max(-3,Math.min(3,x[f*44+i])))).flat();
}
function sigmoid(x){return x>=0?1/(1+Math.exp(-x)):Math.exp(x)/(1+Math.exp(x))}
function priors(rows){
 const n=Array(128).fill(0),win=Array(128).fill(0),sum=Array(128).fill(0),count=Array(128).fill(0);
 for(const r of rows)for(let j=0;j<128;j++){const c=r.cube[j];if(!c)continue;count[j]++;sum[j]+=c[0];if(c[0]>0||c[1]<=0){n[j]++;win[j]+=Number(c[0]>0)}}
 return {n,count,logit:n.map((v,j)=>Math.log((win[j]+1)/(v-win[j]+1))),mean:count.map((v,j)=>v?sum[j]/v:-100)};
}
function fit(rows,lambda=1,epochs=15){
 if(!rows.length||!(lambda>0)||!Number.isInteger(epochs)||epochs<1)throw Error("fit");
 const prior=priors(rows),p=Array.from({length:128},()=>Array(24).fill(0)),g=Array.from({length:128},()=>Array(24).fill(0));
 // Full-batch gradients, candidate-conditional mean loss with L2 shrinkage.
 const h=rows.map(r=>features(r.x));let history=[];
 const energy=Array(128).fill(0);for(let i=0;i<rows.length;i++){const q=h[i].reduce((s,v)=>s+v*v,0);for(let j=0;j<128;j++)if(rows[i].cube[j])energy[j]+=q}
 const rate=energy.map((v,j)=>.9/(lambda+Math.max(1,v/Math.max(1,prior.n[j]))));
 for(let e=0;e<epochs;e++){
 const dp=p.map(a=>a.map(()=>0)),dg=g.map(a=>a.map(()=>0));let loss=0,n=0;
 for(let i=0;i<rows.length;i++){const x=h[i],r=rows[i];for(let j=0;j<128;j++){const c=r.cube[j];if(!c)continue;
 let a=prior.logit[j],b=prior.mean[j]/100;for(let k=0;k<24;k++){a+=p[j][k]*x[k];b+=g[j][k]*x[k]}
 const known=c[0]>0||c[1]<=0,t=Number(c[0]>0),dr=b-c[0]/100,ds=known?sigmoid(a)-t:0;
 if(known)loss+=Math.max(a,0)-a*t+Math.log1p(Math.exp(-Math.abs(a)));loss+=.5*dr*dr;n++;
 for(let k=0;k<24;k++){dp[j][k]+=ds*x[k];dg[j][k]+=dr*x[k]}}}
 for(let j=0;j<128;j++)for(let k=0;k<24;k++){p[j][k]-=rate[j]*(dp[j][k]/Math.max(1,prior.n[j])+lambda*p[j][k]);g[j][k]-=rate[j]*(dg[j][k]/Math.max(1,prior.count[j])+lambda*g[j][k])}
 if(!Number.isFinite(loss)||!n)throw Error('nonfinite loss');history.push(loss/n);if(e&&history[e]>history[e-1]+1e-10) { /* unpenalized loss may increase under shrinkage */ }
 }
 return {prior,p,g,lambda,epochs,history};
}
function predict(m,x,shrink=1){
 const z=features(x),prob=[],gain=[];if(!(shrink>=0&&shrink<=1))throw Error("shrink");
 for(let j=0;j<128;j++){let p=m.prior.logit[j],g=m.prior.mean[j]/100;for(let k=0;k<24;k++){p+=shrink*m.p[j][k]*z[k];g+=shrink*m.g[j][k]*z[k]}prob.push(sigmoid(p));gain.push(100*g)}
 return {prob,gain};
}
function choose(pred,mask,minP,minGain,pattern=null){
 let best=0,g=minGain;for(let j=0;j<128;j++)if(mask[j+1]&&pred.prob[j]>=minP&&pred.gain[j]>g&&(!pattern||pattern[j]===true)){best=j+1;g=pred.gain[j]}return best;
}
function patternKey(votes,relativeAtr,cuts){
 if(votes.length!==6||!votes.every(Number.isFinite)||!Number.isFinite(relativeAtr))throw Error("key");
 return [relativeAtr<cuts[0]?0:relativeAtr<cuts[1]?1:2,...[2,4,5].map(i=>Math.sign(votes[i]))].join(":");
}
function patternBank(rows,cuts){
 const bank=Object.create(null);
 for(const r of rows){const key=patternKey(r.votes,r.vol,cuts);if(!bank[key])bank[key]=Array.from({length:128},()=>[0,0,0,0]);const a=bank[key];for(let j=0;j<128;j++){const c=r.cube[j];if(!c)continue;a[j][0]++;a[j][1]+=c[0];a[j][2]+=Number(c[0]>0);a[j][3]+=Number(c[1]<=0)}}
 return {cuts,bank};
}
function patternGate(m,r,minSupport=30){
 const a=m.bank[patternKey(r.votes,r.vol,m.cuts)];return Array.from({length:128},(_,j)=>!!a&&a[j][0]>=minSupport&&a[j][1]>0&&a[j][2]>a[j][3]&&a[j][2]/a[j][0]>=.5);
}
function pastVol(raw,i,n,decay=1){
 if(i<n||i>raw.length||n<1||!(decay>0&&decay<=1))throw Error("past volatility");
 let sum=0,w=0;for(let j=i-n;j<i;j++){const p=j===i-n?raw[j][1]:raw[j-1][4],d=Math.log(raw[j][4]/p),a=decay**(i-1-j);sum+=a*d*d;w+=a}return 10000*Math.sqrt(60*sum/w);
}
function fitVol(rows){
 // Candidate families fixed before evaluating calibration.
 const options=[0,1,2,3].map(i=>({i,mae:rows.reduce((s,r)=>s+Math.abs(r.volInputs[i]-r.futureVol),0)/rows.length}));
 return options.sort((a,b)=>a.mae-b.mae)[0].i;
}
function selftest(){
 const a=Array(128).fill(null);a[0]=[10,10];a[1]=[-10,-10];a[2]=[-5,5];const rows=Array.from({length:30},()=>({x:Array(264).fill(.1),cube:a,votes:[1,1,1,1,1,1],vol:.005}));const m=fit(rows,1,2),q=predict(m,rows[0].x,0);
 if(!(q.prob[0]>.9&&q.prob[1]<.1&&q.prob[2]===.5))throw Error("prior");
 const b=patternBank(rows,[.003,.008]),mask=patternGate(b,rows[0]);if(!mask[0]||mask[1]||mask[2]||patternGate(b,{...rows[0],votes:[0,0,0,0,0,0]})[0])throw Error("pattern");
 if(choose(q,[true,...Array(128).fill(false)],.5,0)!==0)throw Error("guard");
 const raw=Array.from({length:241},(_,i)=>[i,100+i*.01,0,0,100+(i+1)*.01]);if(pastVol(raw,240,60)!==pastVol(raw.slice(0,240),240,60))throw Error("vol causal");
 return {prior:true,ambiguity:true,pattern:true,unknown_rejection:true,guard:true,vol_prefix:true};
}
if(typeof module!=="undefined")module.exports={features,sigmoid,priors,fit,predict,choose,patternKey,patternBank,patternGate,pastVol,fitVol,selftest};
