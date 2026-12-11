# Trading bot

Stable native C11 project foundation. CPU-only runtime; Python is offline training only. This branch is deliberately PRODUCTION_HOLD: it implements the release status and quote validation contracts, not a live trading service. No broker orders, credentials, or experimental models are enabled. The native reference implementation is maintained on dev until independently qualified.

## Build and test (Linux)

    cmake -S . -B build -DCMAKE_BUILD_TYPE=Release
    cmake --build build
    ctest --test-dir build --output-on-failure
    ./build/trading_bot --status

Expected status: PRODUCTION_HOLD, orders_authorized=false. Any execution request fails closed.

## Branches

- main: stable, reviewed and tested canonical project; eventual deployment source only.
- dev: active integration, experiments and qualification. Do not deploy from dev.
- archive: immutable historical branch snapshots and original commit ancestry.

No GitHub Actions. Local builds and explicit qualification only. See docs/architecture.md, docs/branch-policy.md and docs/release-gates.md.
