import test from 'node:test';
import assert from 'node:assert/strict';
import {fixtureCandidate} from '../r180_technical/fixture.mjs';
import {riskPlan} from '../r178_fxcm/core.mjs';
import {cappedPlan,veto} from './replay.mjs';
const account={currency:'USD',equity:100,usableMargin:100},instrument={symbol:'EUR/USD',minQty:100,stepQty:100,maxQty:10000,usdPerPriceUnit:1,marginUsdPerQty:.001,roundTripFeeUsdPerQty:.000005};
function candidate(direction){const c=fixtureCandidate(direction);return {...c,plan:riskPlan({account,instrument,quote:c.quote,direction,stop:c.plan.stop,target:c.plan.target,now:c.quote.at})};}
test('original plan is a hard cap; REDUCE halves risk budget when risk-limited; exhausted shared capacity refuses entry',()=>{for(const direction of [1,-1]){const c=candidate(direction);assert.equal(c.plan.admitted,true);const a=cappedPlan(c,c.quote,account,instrument,100,'APPROVE',25,.25),r=cappedPlan(c,c.quote,account,instrument,100,'REDUCE',25,.25);assert.ok(a.qty<=c.plan.qty&&a.riskUsd<=c.plan.riskUsd+1e-9);assert.ok(r.qty<a.qty&&r.riskUsd<=.125+1e-9);assert.equal(cappedPlan(c,c.quote,account,instrument,100,'APPROVE',.001,.25),null);assert.equal(cappedPlan(c,c.quote,account,instrument,100,'APPROVE',25,.000001),null);}});
test('latest quote gate retains original bands, spread and Fibonacci tiers in either direction',()=>{for(const direction of [1,-1]){const c=candidate(direction);assert.equal(veto(c,c.quote),null);const q={...c.quote,bid:c.quote.bid+direction*.0001,ask:c.quote.ask+direction*.0001};assert.equal(veto(c,q),'DRIFT_OR_SPREAD');assert.equal(veto(c,{...c.quote,bid:c.quote.ask}), 'DRIFT_OR_SPREAD');}});
