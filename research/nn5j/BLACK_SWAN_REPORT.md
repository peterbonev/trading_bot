# NN.5J — frozen NN.5I Black Swan stress qualification

Status: component stress testing complete; economic crisis stability FAIL; production HOLD.

No changes to trading logic, weights, thresholds, or calibration. The predecessor did not retain the selected deterministic table, so it was reconstructed once using the identical original generator and seeds 101/202. All three archived normal-control summaries were reproduced exactly. The final stress run loaded the persisted read-only table, performed zero fitting calls, and verified its unchanged SHA-256:
`9227b69223deb4296ef12d96dd315ac830c38ce1866aa1b45c24592e3d74e30f`.

Three test seeds (303, 404, 505), 24,576 origins per scenario, 11 stress scenarios plus normal control (294,912 scenario-origin evaluations; same underlying seeds reused across scenarios for paired comparison).

| Scenario | Coverage % | Positive trades % | Mean net utility | Worst trade |
|---|---:|---:|---:|---:|
| Normal | 95.98 | 88.71 | 1.7248 | -4.01 |
| Downward gap (12 volatility units) | 95.98 | 65.98 | 1.0507 | -15.31 |
| Upward gap (12 volatility units) | 95.98 | 67.19 | 1.3280 | -15.58 |
| Late reversal | 95.98 | 24.92 | -1.2933 | -5.67 |
| 8x noise shock | 95.98 | 56.74 | 0.6819 | -24.06 |
| Flash crash/rebound | 95.98 | 73.13 | 1.7056 | -18.06 |
| Initial spread shock | 0 | n/a | 0 | n/a |
| Spread shock after origin | 95.98 | 27.16 | -1.3155 | -5.78 |
| Spread shock at delayed entry | 95.98 | 48.54 | -0.0644 | -5.78 |
| 10x slippage | 95.98 | 81.34 | 1.0606 | -4.25 |
| Zero signal | 95.98 | 41.51 | -0.2872 | -4.22 |
| Combined crisis | 95.98 | 26.88 | -2.4231 | -26.69 |

Units are synthetic volatility-normalized payoffs; not realized broker returns. Five stress scenarios have negative mean utility. Initial spread veto blocked all entries but the eligible-coverage statistic became nonfinite (zero denominator). 13,727 delayed entries in the late-spread and delayed-entry shocks each had spread greater than 0.8 normalized units. Combined crisis produced 12,141 stop overshoots greater than one volatility unit, with maximum overshoot 24.6795.

Fault injection into predecessor evaluator: selected NaN/Inf outcome admitted and nonfinite payoff propagated; cell -1 silently indexed the last row and was admitted; cell 42 raised IndexError. These are research evaluator failures, not demonstrated native broker path failures.

Synthetic regime labels remain generator supplied. Shock scenarios modify sampled quote paths; no live feed, queue, liquidity, broker liquidation, actual position sizing, portfolio drawdown or native HF-X/NN D/E/F tested. Reused predecessor control seeds do not constitute newly independent market evidence. No orders submitted.

Recommended subsequent stage, not implemented here: recheck quote/spread at entry, causal regime-shift and liquidity guards, exposure caps based on stressed loss, invalid input rejection, zero-denominator reporting, independently validate native lifecycle. Crisis abstention takes priority over coverage. No trading code modified by this report.
