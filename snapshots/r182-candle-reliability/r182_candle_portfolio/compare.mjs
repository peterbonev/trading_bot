import {runHistorical} from '../r182_historical/replay.mjs';
import {RULES,prepareEventPolicy} from './policy.mjs';
import {hash} from '../r182_candle_context/context.mjs';
export function compareEvents(manifest,make,scenario,liquidity,rules=RULES){
 const m=structuredClone(manifest),s=structuredClone(scenario),l=structuredClone(liquidity),rs=structuredClone(rules);
 if(!Array.isArray(rs)||rs[0]!=='BASELINE'||new Set(rs).size!==rs.length||rs.some(r=>!RULES.includes(r)))throw Error('RULE_SET');
 const design={manifestId:m.id,scenario:s,liquidity:l,policies:rs.map(rule=>prepareEventPolicy({rule}))};
 const results=Object.fromEntries(rs.map(rule=>[rule,runHistorical(m,make(),s,{liquidity:l,decisions:null},{rule})]));
 const base=results.BASELINE;const metrics=Object.fromEntries(rs.map(rule=>{const r=results[rule],complete=!r.openPositions.length&&!base.openPositions.length&&!r.blockers.includes('POSITION_DATA_GAP')&&!base.blockers.includes('POSITION_DATA_GAP')&&!r.blockers.includes('UNRESOLVED_ENTRY')&&!base.blockers.includes('UNRESOLVED_ENTRY');return [rule,{entries:r.entries,closed:r.exits,partialExits:r.partialExits,entryVetoes:r.logs.filter(x=>x.reason==='CANDLE_ENTRY_FILTER').length,protectiveCloses:r.logs.filter(x=>x.type==='EXIT'&&['M1_CANDLE_WARNING','M1_CANDLE_EXHAUSTION'].includes(x.trigger.reason)).length,realizedNetUsd:r.realizedNetUsd,incrementalNetUsd:complete?r.realizedNetUsd-base.realizedNetUsd:null,complete}];}));
 return {design,designSha256:hash(design),results,metrics,status:'HOLD',qualified:false,ordersAuthorized:false};
}
