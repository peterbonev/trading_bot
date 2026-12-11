# A4.13A.148 — Kalman acceleration and synchronized wave evidence

Native C11 constant-acceleration log-price state [level, velocity per minute, acceleration per minute squared]. Integrated continuous white jerk process covariance, Joseph measurement covariance update, Cholesky positive-definiteness guard, normalized velocity/acceleration evidence. No heap allocation, no broker calls, no trade signal thresholds.

The bank accepts completed M1 closes in UTC epoch minutes and updates five independent filters only at aligned completed M1/M5/M15/M30/H1 boundaries. Gap resets every frame; duplicate/reversed timestamps reject. Readiness means initialized, not statistically warmed up. Update mask identifies freshly updated frames; consumer must handle stale evidence and require sufficient warmup. The caller must enforce data validity, UTC alignment, log price and unit consistency, non-null buffers, correct session semantics. No H4 bank or cross-frame fusion yet; higher timeframe context and top-down monitoring/bottom-up validation remain downstream NN tasks. No production integration.

Local tests actually run:
    cc -std=c11 -O2 -Wall -Wextra -Werror wave_test.c -lm -o /tmp/a4wave && /tmp/a4wave
    cc -std=c11 -O1 -g -Wall -Wextra -Werror -fsanitize=undefined,address wave_test.c -lm -o /tmp/a4wave_san && /tmp/a4wave_san
Both exit 0. Output: wave tests PASS; synthetic reversal velocity crosses zero at minute 151 (truth 150); timeframe updates 120/24/8/4/2.
Local tested SHA256:
wave.h bd7feb0aaf2a955548ec6a4e5948ffd21a89120a7188d4fe722593faa1023de5
wave_test.c 801d1c6b1d8c25dd11926831a2c6622d662d54aa8e9bff8f299a84e2d8d59727

These tests use engineered trajectories, not real markets. Fixed q/r are test-only; instrument, regime and timeframe-specific noise calibration remains offline work. Constant acceleration is an assumption, not a guarantee of predictive reversal detection. Train using causal features, compare against the existing two-state filter, and evaluate false reversals, detection delay, forecast calibration, costs and net P&L on unseen data. ARIMA + 3D + Argmax remain training only. Full NN training with Luna deferred to local machine. Live activation HOLD. No GitHub Actions. Next A4.13A.149 quantile fitting.
