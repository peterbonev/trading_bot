# 7q.6k — synthetic parent index benchmark

Linux isolated process, no real data, NN fitting, account connection or orders.
Exact predecessor blob hashes:
118132cf86a1c3af1577e9c403c565f1c262ec85 parent_quote_index.py
94e218b9dc674384aadcfd486aae1c87e83fb355 binance_funding_v2.py
3c9a3afb39e1bf52dde964f78920b345ca2a3ce7 native_receipt_v2.py

Run from training/:
python parent_quote_index_benchmark.py --rows 100000
python parent_quote_index_benchmark.py --rows 1000000

Observed (separate processes; source generation excluded from scan time):
rows | source bytes | logical index bytes | scan seconds | scan rows/s | baseline/scan/final peak RSS KiB | segment rows/s
100000 | 18177798 | 18977790 | 0.913745 | 109439.68 | 97036/97164/97292 | 111559.04
1000000 | 183777800 | 191777792 | 9.602279 | 104141.95 | 95756/95884/96268 | 112744.28

Each run checks 32 evenly spaced 1024-row segments (32768 rows) with exact
ordinals, timestamps, prices and decimal quantities. All passed.
10x corpus growth; ~4.84% reduction in scan throughput; incremental peak
RSS 128 KiB in both runs. ru_maxrss is process high-water mark, not a direct
allocation or system page-cache measurement. Synthetic constant-price rows,
single run per size, no cold-cache or hardware-controlled trial, no real
venue data. Logical temporary storage scales linearly. No disk quota,
full native replay, funding campaign, lifecycle or production qualification.

Position allocation suite independently rerun: 8/8 PASS, all five source
blob hashes matched prior handoff. Direct git checkout blocked by DNS;
connector used for source recovery and dev commits. Main unchanged.

Checkpoint: PARENT_INDEX_SYNTHETIC_1M_PASS — POSITION_ALLOCATION_COMPONENT_PASS —
CTRADER_RATIO_HOLD — NATIVE_V2_LIFECYCLE_HOLD — FULL_CAMPAIGN_PERFORMANCE_HOLD —
INCREMENTAL_POSITION_ALLOCATION_HOLD — BROKER_RECONCILIATION_HOLD —
ADMISSION_HOLD — DATA_HOLD — TRAINING_HOLD — ECONOMIC_HOLD —
DEMO_EXECUTION_HOLD — PRODUCTION_HOLD.
