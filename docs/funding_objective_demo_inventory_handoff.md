# A4.13A.169A.12h.8e.7q.6h — funding objective and offline demo inventory

Dev only; no market acquisition, account authorization, orders or NN fitting.
Existing admission, production architecture and label paths unchanged.

## Components

training/funding_objective_review.py: evaluate() wraps the prior native
funding cost reconciliation. Requires external exact raw SHA256 pins for
manifest, configuration and objective, plus the prior nine artifact pins.
Checks canonical manifest hash against the receipt candidate, raw config
hash, provider, lineage, symbol, source/instrument IDs and parent count/hash.
The new TBFUNDINGREPLAYCONFIG01 envelope must explicitly declare
legacy_cost_decomposition=commission_only_plus_separate_amendment,
settlement=linear_usdt, objective_sha256 (raw bytes), cost_policy_sha256
(canonical JSON) and exact matching legacy_round_trip_bps, amendment_bps,
entry_fee, exit_fee. TBFUNDINGOBJECTIVE01 is a separate fixed objective:
ordered four arms, funding_adjusted_native_net_bps_by_arm, USDT, linear,
training_qualified=false. Result schema TBFUNDINGOBJECTIVE_REVIEW01 contains
net bps and fixed-arm deltas, never TBLABELS01 or admission evidence.
The envelope is not yet a native lifecycle configuration parser, and the
manifest scope check is not independent certification of calendar, folds,
or candidate dependencies. Actual native V2 lifecycle writer integration,
full model/policy configuration equivalence, objective approval and a
qualified label generator remain outstanding.

training/demo_position_reconciliation.py: compare(expected, observed,
trusted, now_ms, max_age_ms). Both independently pinned canonical JSON
snapshots use TBDEMOINVENTORY01, environment=demo, broker, account_alias,
complete=true, positive common watermark, observed_ms and positions list.
Each row has position_id, symbol, side, quantity, entry, sl, tp; numeric
values exact decimal strings; missing protection null. Compare only a
caller-reviewed shared event watermark and freshness bound (<=60000ms,
not an approved production default). Return missing/unexpected/mismatched
and unprotected position IDs. No matching by approximate prices, no
automatic position mutation and no order authorization. Caller must
authenticate scope, sequence and full inventory; this is snapshot
comparison only, not a durable event journal, execution-fill accounting,
pending-order reconciliation, asynchronous broker resynchronization,
protection geometry validator or real broker adapter.

## Actual local validation

Git direct checkout failed again: Could not resolve host github.com.
Reused prior local isolated component files and checked Git blob hashes
against the repository. From the local component training directory:

    python3 -m unittest -v funding_objective_review_test demo_position_reconciliation_test binance_funding_v2_test

27/27 passed (6 objective, 11 inventory, 10 predecessor regression).
The objective and regression fixtures compiled and invoked the existing
C11 funding shared library. No real data or actual native lifecycle replay.
All four new repository blobs match local tested bytes:
1207cbc7d02130fae9ae0ef98417e9101990332e funding_objective_review.py
057b40ca84c3e6a0bf74c5f3d31f404ce325a312 funding_objective_review_test.py
5d782246aeabde1be42ef063a81877cc14ababb8 demo_position_reconciliation.py
5c311a86dcd27b70728fcab4784de486ed172c0b demo_position_reconciliation_test.py
Unchanged local predecessor dependency hashes:
dcf7a3ea4af21c38b977b745134417fa8361ea38 binance_funding_v2.py
550a86feaae5d90229f8cbc7ae90984442f22d2e binance_funding_v2_test.py
3c9a3afb39e1bf52dde964f78920b345ca2a3ce7 native_receipt_v2.py
3478d175d5060f4ae40ef90c893846a28e175c41 native_fill_cost.c
eec3d049210921bb5462ca5e95f9e4c55a7883f7 native_fill_cost.h
ee68084131148a89a5d82ae9e4d5d157aa75c3fd native_funding_arms.c

## Remaining gates

Full checkout/CTest and native V2 lifecycle integration not performed.
cTrader native parity bridge, bounded-memory processing, independent
broker admission not implemented in this increment. No actual position
snapshot acquired or demo connection made. The new objective and inventory
review are component results only.

Next 7q.6i: bounded-stream validation of parent quotes and sidecars;
cTrader reconstructed-state diagnostic parity bridge preserving the
120-day corpus rule; native V2 lifecycle/config integration; durable
demo execution-event reconciliation with explicit pending/unknown states.
All independent real-data admission, training and profitability tests
remain local operator gates.

Checkpoint: FUNDING_OBJECTIVE_BINDING_COMPONENT_PASS —
DEMO_INVENTORY_COMPONENT_PASS — COMPONENT_27_PASS —
NATIVE_LIFECYCLE_HOLD — CTRADER_PARITY_HOLD — BOUNDED_MEMORY_HOLD —
ADMISSION_HOLD — DATA_HOLD — TRAINING_HOLD — ECONOMIC_HOLD —
DEMO_EXECUTION_HOLD — PRODUCTION_HOLD.
