import {EvidenceBook,M} from './indicators.mjs';
import {technicalCandidate,geometry} from './gate.mjs';
// Synthetic, deterministic waveform; not market quotes or a profitability test.
export function* fixtureBars(direction=1,limit=90000){
 const start=Date.UTC(2025,0,1),base=1.1;
 let prev=base;
 for(let i=1;i<=limit;i++){
  const t=i;
  const c=base+direction*(.0000005*t+.0006*Math.sin(t/270)+.00013*Math.sin(t/49)+.000045*Math.sin(t/11));
  yield {at:start+i*M,o:prev,h:Math.max(prev,c)+.000008,l:Math.min(prev,c)-.000008,c,complete:true};
  prev=c;
 }
}
export function fixtureCandidate(direction=1){
 const book=new EvidenceBook();let gates=0;
 for(const bar of fixtureBars(direction)){
  const emitted=book.push(bar);
  if(!emitted.M15)continue;
  const evidence=book.snapshot(),proposed=technicalCandidate(evidence);
  if(!proposed.admitted)continue;
  gates++;
  const quote={symbol:'EUR/USD',bid:evidence.price-.000005,ask:evidence.price+.000005,at:evidence.at};
  const plan=geometry(evidence,proposed,quote);
  if(plan)return {evidence,proposed,quote,plan,gates,synthetic:true};
 }
 throw Error('NO_SYNTHETIC_CANDIDATE_'+direction+'_'+gates);
}
