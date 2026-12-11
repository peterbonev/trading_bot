# R97 — gated causal oracle replay (partial stage)
R96 is executed before loading the pinned Timestral CPU model. Audit and replay consume the same private candle snapshot. HOLD blocks inference. A successful gate permits diagnostic oracle replay only. No trades, execution, or profitability comparison.

Original R88 and R84 files unchanged. Fixed integration scheduling defect in the new wrapper: R88 observation_stream gives hourly origins to H4 contexts, which reject unaligned origins. H1 forecasts 4 closes; H4 forecasts 3 closes only on H4 boundaries, with no stale H4 forecast carry. 256 slots, at least 128 observations and latest slot required, existing adapter mask semantics. No future bar at origin. H1 ATR14 and H4/D1 EMA12/26/50 agreement with 50-observation EMA warmup are provisional proxy regimes, not original R83 baseline. Missing/closed observed bars omitted; EMA/ATR use observed bars across gaps. Missing required regime evidence maps to neutral, which must not be interpreted as measured sideways market. UTC calendar-slot alignment is inherited from R95. No trade selection or risk allocation here. The wrapper does not implement a full persistent structural trend or the four Fibonacci strategy sleeves.

R83 exact code/ledgers not recovered: inspected current trading_bot files, auto_trader R54 branch tree at 97d736d4b5be656ebd03519eebeb43d728cc0545, and auto_trader branch listing; no full R83 implementation found. Local /mnt/data and shallow /tmp search did not find R83 or Timestral ONNX checkpoint. Do not equate proxy with R83. Actual R96 broker review remains absent. No real model loaded or inference performed. Independent calendar, provenance and reviewed digest remain external trust requirements.

Local executions:
- R97: 10/10 unit tests, including actual short R95 fixture through R96 gate; HOLD prevented loading even mock model. Forecast tests use synthetic outputs.
- R88: 37/37 synthetic contract checks.
- R96: 16/16 including 120-day synthetic fixture. Total 63 checks executed in this turn, not all prior regressions rerun.
- Real 120-day gated oracle inference not executed. No accuracy or profit measured.

CLI after actual independently reviewed data and local pinned checkpoint:
`python r97/replay.py --candles local_data/candles.jsonl --calendar local_data/calendar.json --calendar-sha EXPECTED_CALENDAR_SHA --review local_data/review.json --review-sha EXPECTED_REVIEW_SHA --model local_data/timestral-5m.onnx --output local_data/oracle.json`
Production default model factory verifies SHA256 via R84. Unit tests use injected mock factory, not evidence of model identity. No credentials. No GitHub Actions. Next R97B: restore or explicitly reconstruct/qualify R83 deterministic candidates and independent causal labels; real data + model qualification before R98.
