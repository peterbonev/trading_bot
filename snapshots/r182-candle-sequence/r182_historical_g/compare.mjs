/** Compare the same frozen cohort, identical costs/liquidity and separate mock reservations. */
import {runHistorical} from '../r182_historical/replay.mjs';
import {preparePolicy,hash} from './policy.mjs';
export function compareHistorical(manifest,streamFactory,scenario,liquidity,decisions){
 const m=structuredClone(manifest),s=structuredClone(scenario),l=structuredClone(liquidity),d=structuredClone(decisions);
 if(d===null)throw Error('MOCK_DECISIONS_REQUIRED');preparePolicy(m,{liquidity:l,decisions:d});
 const baseline=runHistorical(m,streamFactory(),{...s,decisionDelayMs:0},{liquidity:l,decisions:null});
 const gated=runHistorical(m,streamFactory(),s,{liquidity:l,decisions:d});
 return {manifestId:m.id,decisionsSha256:hash(d),liquidityBasis:'ASSUMED_PER_QUOTE',status:'HOLD',baseline,gated,incrementalRealizedNetUsd:gated.realizedNetAfterReservedInference-baseline.realizedNetAfterReservedInference,blockers:['MOCK_NOT_MODEL_QUALIFICATION',...(baseline.openPositions.length||gated.openPositions.length?['UNRESOLVED_POSITIONS']:[])],qualified:false,ordersAuthorized:false};
}
