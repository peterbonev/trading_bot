# R182-ALICE-D — R180 evidence coordinator

Parent: b896b1891fa0234ab22dea8105b0f548fc6881eb.
Run from repository root:

    node --test r182_sol/sol_boundary.test.mjs r182_evidence/coordinator.test.mjs

Compatibility run: Node 22.16.0, 27/27 tests passed (14 new, 13 existing).
Five R178/R180 dependencies and two R182C files match their Git blob hashes.
Node 24 target qualification and the previous 65 tests remain to be rerun.

## Contract

SyntheticCoordinator owns a private EvidenceBook, quote, replay clock and
OfflineSol instance. Trusted local replay code supplies raw, completed M1
candles and synthetic EUR/USD quotes only. The evaluator takes no arguments.
It invokes the original R180 technical gate and geometry, and R178 riskPlan,
before reserving any inference budget. It projects calculated features into
R182C's strict request, validates the bound decision, rechecks event revision,
clock and expiry, and recomputes risk. REDUCE halves the risk budget, not
necessarily quantity, because margin and quantity steps may dominate.

The returned plan is hypothetical, not an admitted order. All results remain
qualified=false and ordersAuthorized=false. The fixture quote, account and
contract parameters are invented test values, not IC Markets specifications.
A $100 fixture permits 600 synthetic units at $24 margin; this is not evidence
of broker micro-account feasibility or profitability. No positions are opened.

Any new valid candle or quote during reasoning invalidates the response.
Malformed, duplicate or future bars, invalid quotes and clock rollback latch
a stop. The stricter event-revision rule deliberately favors safety in replay;
it may starve a live tick stream. Live integration needs an independently
qualified latest-quote revalidation policy, not blind approval or tick suppression.
No automatic retries, added scheduler or monitoring cycle. All budgets and
state remain ephemeral. Local callers and mock transport must be trusted;
private fields are not an OS isolation boundary or proof of broker provenance.

## Remaining gates

No R180 service or Node-RED flow modifications. No real OpenAlice installation,
broker data, live Sol transport, price discovery or inference calls. Actual
Sol identity and pricing, persistent attempt accounting, real account snapshots,
M1 streaming exit wiring and production recovery remain unqualified.

Next R182-ALICE-E: implement a disabled-by-default transport with a persistent
reservation journal, approved pricing and spending ceilings, no hidden retries,
and independent model qualification. Use local Linux; no ProductOS or GitHub
Actions. IC Markets demo authentication remains HOLD. No orders. HyperROOT
is deferred to the final pass.
