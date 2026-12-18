# A4.13A.151 — independent GBDT challenger (HOLD)

Native C11 binary logistic gradient boosting with bounded depth-two Newton trees, up to 64 trees and 32 features. Deterministic split grid (15 candidates per feature/node), L2 leaf regularization, minimum leaf counts, bounded leaf values and learning rate. Inference uses no heap allocation and validates visited nodes and feature inputs. Training allocations are offline only. Fixed-size in-memory model, not an authenticated portable serialized artifact. Missing features reject. Greedy shallow trees are a restricted initial design, not globally optimal or equivalent to a full XGBoost implementation.

Targets: positive realized net P&L of a deterministic proposal; retain winners and losers in the offline training audit, independently of HF-X profitable-only memory. Score is uncalibrated logistic output, not a guaranteed probability or expected profit. Select a threshold on validation only by aggregate net outcome with a minimum accepted count; reject all if no threshold qualifies. Threshold 2 is an explicit no-admission sentinel. This simple sum is not capital-constrained replay; overlapping proposals, transaction costs, sizing and risk must be handled by the actual replay labels and portfolio engine.

## Executed local checks
    cc -std=c11 -O2 -Wall -Wextra -Werror gbdt_test.c -lm -o /tmp/a4gbdt_test
    /tmp/a4gbdt_test
    cc -std=c11 -O1 -g -Wall -Wextra -Werror -fsanitize=address,undefined gbdt_test.c -lm -o /tmp/a4gbdt_san
    /tmp/a4gbdt_san

Both exited zero. Synthetic 3000 rows, 1800 training, 600 validation, 600 holdout. 32 trees, depth <=2, 2 features. Output:
    holdout=600 correct=597 accepted=309 accepted_net=606.020042 all_net=317.062762 logloss=0.048682
    GBDT checks PASS

Synthetic label is an engineered piecewise nonlinear rule with noise in net outcome magnitude, not market evidence. No NN comparison was executed. Tests cover suffix-feature mutation invariance, malformed visited-node rejection, nonfinite features, insufficient rows and no-positive-validation fallback. Tested Git blob hashes: gbdt.h 92e726c4f617ed8ee8345be857c816777d3a9d6c; gbdt_test.c 4a5784f719b56a48ea78e7f47117fca368ade263.

## Integration
Independent challenger, not another trading strategy or automatic veto. Compare deterministic baseline, trained NN, GBDT, and agreement/disagreement cohorts on identical causal proposals. Fit/calibrate separately per instrument/regime/direction only when sample sizes suffice; otherwise validate pooled fallback or reject. Use purged chronological folds, immutable feature schema, out-of-fold teachers, market costs and portfolio constraints. Record accuracy, calibration, coverage, net P&L and drawdown. Preserve existing risk limits. No production NN available in this branch, no real-market training or activation. ARIMA + 3D + Argmax remain training only. Full NN training with Luna deferred to local machine. No GitHub Actions. Next A4.13A.152 training integration contract.
