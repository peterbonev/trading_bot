# Trading bot — development branch

Canonical C11 project with a separately built native shadow candidate. Production HOLD: the stable CLI has no broker or order authority. Research baselines are frozen in experiments/; new implementation belongs in canonical modules.

Run local validation:
    cmake -S . -B build -DCMAKE_BUILD_TYPE=Release
    cmake --build build
    ctest --test-dir build --output-on-failure
    ./build/trading_bot --status

See docs/integration-checkpoint.md for sanitizer, training and stable-only commands and precise limitations. CPU-first native runtime, Python offline training only, no GitHub Actions. main is the sole eventual stable deployment branch; archive preserves old branch snapshots. No real orders or unqualified weights may be promoted.
