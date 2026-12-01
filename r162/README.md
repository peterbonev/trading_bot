# R162 — matched adaptive exposure comparison (synthetic PASS, historical HOLD)

Base R161 94038ec71fef7ff32c8ac863f3a349089ea70de8. Main diverged by two unrelated changes (package.json and public/design/Africa_Photos_HD.zip), not merged or modified. No broker connection, credentials, actual order or GitHub Actions. JForex remains frozen.

Four arms, same quotes/actions, R161 exact cash-flow and stress gate reused:
- A: confirmation-only single-lot directional proxy. NOT the actual R146 strategy replay.
- B: R161 adaptive virtual 2:1, initially +/-1000, aligned confirmation targets +/-2000, opposite confirmation reverses to +/-1000.
- C: B with forecast agreement required at confirmation; missing, opposing or older-than-five-minute forecast closes existing basket. Forecast alone never opens or increases exposure. This is a scripted/past-price forecast proxy, NOT Timestral inference.
- D: B except opposite confirmation closes instead of reversing. Same as B on aligned confirmation. A genuinely equivalent reduced-exposure policy with the same signed position path would yield identical costs and P/L; D differs by its reversal rule.

Same policy: USD100 initial account (USD50 tight-margin fixture), 1000-unit grid, max 100x leverage, USD2 basket loss/stress cap, 10-pip stress, USD20 margin reserve, USD5000 gross cap, 0.5-pip slippage per side, USD0.05 per side per 1000 units, max 2-pip spread at entry/confirmation, uncertainty timeout 20m, total hold 120m. Risk gate uses original R161 fixture math, not native R156. Failed risk increase closes basket. No actual R147 trailing or technical indicators in this experiment, no live trading, financing, partial liquidity, actual margin calls, verified broker terms, or gap loss guarantee. A waits for confirmation, and may enter on a later confirmation when flat; other arms require a new early nomination. No same-event exit/reentry. No forced final fill. Availability timestamps are supplied assertions; strict ordering and forecast age checked.

## Actual tests
Python 3.13.5. 16 new unittest methods PASS, 13 R161 methods PASS, 80 earlier regression methods PASS via fresh R160 fixture C++17 UBSan build (109 methods total, includes previous 120 native/Python and 480 Decimal cash-flow comparison subcases). R162 includes exact B/R161 parity on all 12 scripted scenarios (10 prior plus wrong/missing forecast), 600 random paths, 2400 arm executions with position bounds and no unresolved end, repeated benchmark equality, future input veto, stale forecast veto, no model-only nomination, risk/margin/timeout/gap and no pyramiding. Source blobs match tested local files: compare.py 51864c5824cd66bb2038fc4c9b3c896b86be0a1b; test_compare.py 5f06ca241d39bc59a39a6b04dd3fdee6cb4fbdf7. Full generated JSON result Git blob hash 7e26ba96c5e12559b7dd5b4d45b196245d453551 (not uploaded; regenerate).

Reproduce from repository root: PYTHONPATH=. python -m unittest -v r162.test_compare ; PYTHONPATH=. python -m r162.compare > results.json ; python -m unittest discover -s r161 -v ; sh r160/test.sh fixture.

## Scripted outcomes (USD P/L)
| Scenario | A | B | C | D |
|---|---:|---:|---:|---:|
| Bull/bear continuation (each) | .78 | 2.06 | 2.06 | 2.06 |
| Bull/bear opposite confirmation (each) | .68 | .16 | .16 | -.52 |
| False bull/bear confirmation (each) | -1.02 | -1.54 | -1.54 | -1.54 |
| Flat timeout | 0 | -.22 | -.22 | -.22 |
| Adverse gap before confirmation | 0 | -3.22 | -3.22 | -3.22 |
| Wrong/missing forecast (each) | .78 | 2.06 | .28 | 2.06 |
| Excessive initial spread | 0 | 0 | 0 | 0 |
| USD50 margin fixture | .78 | 2.06 | 2.06 | 2.06 |

## Randomized stress paths, seed 162
600 independent resets of USD100, twelve one-minute quotes per path. Early bias randomly selected independently of the randomly selected drift; later technical proxy from previous two-minute move and model proxy from previous one-minute move, with randomized dropout. Confirmation/forecast labels determined from already observed prices, not future prices. Spread .2 to 1 pip. No real price distribution or model skill inferred. The early bias is intentionally uninformed; this can favor waiting for confirmation. Not an historical backtest, compounded return, or evidence that a specific strategy has market edge.

| Arm | Traded paths | Wins | Losses | Zero | Sum USD P/L | Fees USD | Worst path P/L | Max observed DD USD | Risk vetoes | Forecast vetoes |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| A | 586 | 209 | 374 | 17 | -78.20 | 58.60 | -1.35 | 1.35 | 0 | 0 |
| B | 600 | 175 | 420 | 5 | -165.40 | 87.70 | -1.80 | 1.80 | 309 | 0 |
| C | 600 | 178 | 416 | 6 | -156.55 | 76.20 | -1.76 | 1.77 | 195 | 229 |
| D | 600 | 153 | 440 | 7 | -129.72 | 68.20 | -1.57 | 1.77 | 229 | 0 |

All arms unprofitable on this invented stress distribution. A best on this distribution; D least negative among early-entry arms; C proxy reduced B loss by USD8.85 in total, not actual Timestral value. B can outperform A in successful continuation fixture and underperform in reversal/false confirmation and gap fixtures. Do not select production strategy based on these results.

Local search of /mnt/data /tmp /home/oai/share (depth <=4) found no ONNX/BI5 or named EURUSD/GBPUSD/XAUUSD ZIP archives. Previous R161 ProductOS search also found no matching files; no new ProductOS search or acquisition in R162. Actual R146/R154/R160 strategy trace, real Timestral, native basket risk integration, full 120-day paired data, >=85% directional accuracy, broker authentication and historical profitability remain HOLD. Next compare the four arms on same qualified upstream signals and price paths, with calibrated no-trade gate and R147 exits, plus native basket risk; evaluate independent holdout before changing live policy. No synthetic results justify dispatch.
