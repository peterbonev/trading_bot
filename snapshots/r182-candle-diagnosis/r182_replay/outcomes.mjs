/** Post-decision outcome pass. Never supplies future quotes to candidate generation. */
import {H,GAP} from './replay.mjs';
import {createHash} from 'node:crypto';
import {normalizedTicks} from './scan.mjs';
const require=(ok,code)=>{if(!ok)throw Error(code);};
const hex=x=>typeof x==='string'&&/^[0-9a-f]{64}$/.test(x);
const decimal=x=>typeof x==='string'&&/^\d{1,10}(?:\.\d{1,9})?$/.test(x)&&Number(x)<=1e9;
function units(s){const [a,b='']=s.split('.');return BigInt(a)*1000000000n+BigInt(b.padEnd(9,'0'));}
export async function collectPaths(cohort,symbol,ticks){
 require(Array.isArray(cohort)&&cohort.length>0&&cohort.length<=10000,'COHORT');
 const cs=cohort.filter(c=>c.symbol===symbol);let last=-1,previousEnd=-1,i=0,quotes=[],count=0;const ids=new Set(),rows=[];
 for(const c of cs){require(hex(c.id)&&!ids.has(c.id)&&Number.isSafeInteger(c.at)&&c.at>=0&&c.at%H===0&&c.at>=previousEnd&&decimal(c.bid)&&decimal(c.ask)&&units(c.bid)>0n&&units(c.ask)>=units(c.bid),'COHORT_PATH');ids.add(c.id);previousEnd=c.at+H;}
 for await(const q of ticks){
  require(q&&Object.keys(q).length===3&&Number.isSafeInteger(q.at)&&q.at>last&&decimal(q.bid)&&decimal(q.ask)&&units(q.bid)>0n&&units(q.ask)>=units(q.bid),'OUTCOME_TICK');last=q.at;
  while(i<cs.length){
   const c=cs[i],end=c.at+H;
   if(q.at<c.at)break;
   require(q.at<=end,'MISSING_HORIZON');
   if(!quotes.length)require(q.at===c.at&&units(q.bid)===units(c.bid)&&units(q.ask)===units(c.ask),'ENTRY_MISMATCH');
   else require(q.at-quotes.at(-1).at<=GAP,'OUTCOME_GAP');
   quotes.push({at:q.at,bid:q.bid,ask:q.ask});require(++count<=1000000,'PATH_LIMIT');
   if(q.at!==end)break;
   rows.push({id:c.id,quotes});quotes=[];i++;
   // A boundary tick may close one candidate and open its next non-overlapping candidate.
  }
 }
 require(i===cs.length,'MISSING_PATHS');return rows;
}
export async function outcomeBundle(manifestId,cohort,streams){
 require(hex(manifestId)&&Array.isArray(cohort)&&cohort.length>0&&cohort.length<=10000,'MANIFEST');
 const ids=new Set();for(const c of cohort){require(hex(c.id)&&!ids.has(c.id)&&['EUR/USD','GBP/USD','XAU/USD'].includes(c.symbol),'COHORT_ID');ids.add(c.id);}
 const rows=[];for(const s of ['EUR/USD','GBP/USD','XAU/USD']){require(streams[s]!==undefined,'MISSING_STREAM');rows.push(...await collectPaths(cohort,s,streams[s]));}
 require(rows.length===cohort.length,'MISSING_PATHS');const out={manifest_id:manifestId,rows};require(Buffer.byteLength(JSON.stringify(out))<=128*1024*1024,'SCORER_FILE_LIMIT');return out;
}

/** The outcome pass must use the exact raw-file bytes frozen by the scan operator. */
export async function verifiedOutcomeBundle(manifestId,cohort,sources){
 const streams={};for(const symbol of ['EUR/USD','GBP/USD','XAU/USD']){
  const s=sources[symbol];require(s&&typeof s.input==='string'&&hex(s.rawSha256),'SOURCE_DIGEST');
  streams[symbol]=(async function*(){const d=createHash('sha256');yield* normalizedTicks(s.input,d);require(d.digest('hex')===s.rawSha256,'SOURCE_CHANGED');})();
 }
 return outcomeBundle(manifestId,cohort,streams);
}
