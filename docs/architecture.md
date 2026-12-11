# Canonical project architecture

Runtime: native C11 (or separately reviewed Rust), CPU-first. No training Python, experimental code or network dependency in the stable build. The deterministic engine proposes; the specialized NN validates or vetoes; HF-X supplies independently qualified profitability evidence; risk and execution remain independent fail-closed gates. ARIMA, 3D tensor training and Argmax supervision remain offline. Protection never depends on NN admission.

Directories:
- include/trading_bot: public native interfaces
- src/app: executable entry point
- src/runtime: lifecycle, release authorization and orchestration
- src/market: feed validation and eventual candle/indicator pipeline
- src/strategy: deterministic proposals and protection geometry
- src/nn: native inference, model verification and expert selection
- src/risk: portfolio allocation, reservations and position protection
- src/memory: HF-X/HyperROOT interfaces, recovery and settlement
- src/broker: native broker adapters, reconciliation and execution
- tests/unit and tests/integration: local deterministic validation
- training: offline corpus, model fitting and export only
- config: safe defaults and eventually validated configuration
- models and data: local assets, excluded from version control
- scripts: explicit local build/test utilities
- docs: architecture, branch rules and release qualification

Only the status and quote contracts are implemented on main at this checkpoint. Reserved modules must not be interpreted as implemented functionality. Promote code from dev by component, after review and tests; never merge an entire experimental tree into main.
