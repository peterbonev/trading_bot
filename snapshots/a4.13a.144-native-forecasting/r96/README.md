# R96 — Historical session and coverage gate

Offline research only. No broker authentication, real historical acquisition, orders or live authorization. This is a gate implementation, not real dataset qualification. Python standard library. The audit streams R95 candles, recomputes all higher frames independently from M1, checks the exact file order, price scales, OHLC, minute counters, availability timestamps, footer counts and content hash. Corruption or malformed inputs raise an error instead of granting admission.

## Calendar evidence
Official references (not a historical account-specific calendar):
- https://pepperstone.com/en/about-us/trading-hours
- https://pepperstone.com/en/markets/commodities
- https://wiki.dukascopy.com/en/page/preview/?url=%2Fdevelopment%2Fdata-export%2Ftrading-sessions

Sessions differ by venue, symbol, entity, daylight-saving rules and holidays. Do not equate lack of ticks to closure. R96 requires a separate, externally reviewed and SHA-256-pinned JSON calendar for each exact dataset. No default weekly schedule is assumed. The operator must supply historical effective sessions and holiday exceptions, convert them to UTC minute boundaries, explicitly flag unknown intervals, and verify quote availability vs execution sessions. Quotes during a declared closure are a conflict requiring review, not proof of manipulation.

Calendar schema:
- kind: R96_CALENDAR1
- venue, symbol, contract, start_ms, end_ms: identical to R95 header
- intervals: ordered complete nonoverlapping half-open partition of the dataset window; each object contains start_ms, end_ms, state (OPEN/CLOSED/UNKNOWN), source (nonempty reference).

Review schema:
- kind: R96_REVIEW1, same identity fields
- candle_sha256 (whole file including footer), calendar_sha256
- five explicit booleans: authenticated_demo_provenance, contract_units_reviewed, calendar_reviewed, sampling_policy_reviewed, page_lineage_reviewed

The review must be independently supplied by a trusted reviewer; pin expected hashes via a trusted channel, not automatically from unreviewed inputs. A digest does not authenticate a signer; the code checks consistency of the supplied review, not its truth. This is a manual trust boundary; no signed attestations or live credentials. R95 itself does not contain complete page lineage. Do not create real review flags without underlying evidence.

## Admission rules
Strict provisional baseline: >=120 calendar days, at least one good open minute, no unknown minutes, no quotes in closed intervals, no missing/side-only/degraded open minutes. An open minute needs bid/ask updates, valid midpoint and zero missing/stale/crossed events. This may be too restrictive for quiet markets or independent quote streams; calibrate against actual demo data before any policy relaxation. The threshold is not a claim that every tick arrived. Within-minute coverage, actual tick latency, contract identity, historical schedule and execution feasibility remain separate checks. No fills inferred. Same-millisecond ambiguous batches are retained as R95 counts; not a fill simulator. Partial higher frames remain flagged and are not independently qualified for forecasting.

Run with a reviewed calendar and externally supplied expected digest:
```bash
python r96/coverage_gate.py --candles local_data/candles.jsonl --calendar local_data/calendar.json --calendar-sha EXPECTED_HASH --output local_data/audit.json
```
Exit 2 = HOLD; malformed data raises error. Optional --review and --review-sha supply independently reviewed evidence. Exit 0 = OFFLINE_REPLAY_ELIGIBLE only; live_trading_authorized is always false. R97 must explicitly enforce this gate and recheck artifact bindings; not wired into the old R88 CLI yet.

## Local results, 2026-11-28
- R91 13/13; R92 18/18; R93 24/24; R94 13/13; R95 15/15; R96 16/16. Total 99/99.
- Full synthetic 120-day fixture: 222600 candle rows; 118680 good open and 54120 artificial closed minutes; 108562533 bytes JSONL. HOLD with no review; OFFLINE_REPLAY_ELIGIBLE only using a deliberately synthetic test review. The entire R96 suite including fixture generation and two audits took 11.576s unittest / 12.44s elapsed. Not a real market benchmark or trading test.
- No synthetic fixture data committed; generated in temporary directory. No GitHub Actions.

Next R97: integrate this gate with causal Timestral warning-only / deterministic Fibonacci research replay and recover the original R83 baseline code and ledgers. R96 actual admission remains HOLD until real synchronized data and reviewed calendar/provenance exist. No real data, real trading or profitability qualification. Metals first, then Forex and stocks; $100 demo limits unchanged.
