# Local test rerun — 2026-11-28

Executed in the local container on the mounted source files (not GitHub Actions).
- python r61_fibonacci_bb_exit_benchmark.py --selftest: 10/10 PASS.
- python r62_fibonacci_confluence.py --selftest: 9 synthetic causal/confluence checks PASS.
- python r84_timestral5m_adapter.py: adapter contract checks PASS (no checkpoint loaded).
- python r85_hybrid_policy.py: 13/13 synthetic policy checks PASS.
- python r87_multivariate_research.py: local contract self-test PASS; no real inference.
- python r88_trend_oracle.py --selftest: 37 synthetic contract checks PASS.
- cd r89_capital_demo && python -m unittest -q: 15 tests PASS.
- cd r91_broker_probe && python -m unittest -q: 13 tests PASS.

97 explicitly counted synthetic checks plus R84 and R87 contract checks. These are NOT historical profitability, external authentication, Java compilation, or production tests. R57/R58 require external historical inputs and were not replayed. R90 JForex SDK build remains blocked. No orders placed. No network test credentials included.
