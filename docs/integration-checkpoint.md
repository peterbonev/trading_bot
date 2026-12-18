# A4.13A.165 — canonical integration checkpoint

Status: DEV SHADOW REFERENCE PASS / PRODUCTION HOLD. Main and archive unchanged. Original A164 experiments remain untouched for reproducibility.

The root CMake build on dev now compiles a separate native tb_shadow library with the market feature contract, deterministic snapshot gate, model verification, expert inference, portfolio protection and reference settlement interfaces. A4CORP01 training, ARIMA and Argmax supervision are confined to training/native and Python offline training; the inference path uses only causal market features. No broker code is linked into the stable trading_bot executable.

tb_shadow_evaluate provides a read-only shadow preview. It checks journal admission, account halt, fresh bid/ask in the current H1 origin minute, a complete 61-bar input window, deterministic direction and geometry, account sizing, and actual proposed aggregate margin before applying the qualified-model and exact HF-X evidence gate. Result contains a proposed shadow order and original market fingerprint. A4N_ACCEPT is not permission to submit an order. Caller-provided snapshots, models, evidence and account data are not authenticated by this wrapper. No concurrent reservation or journal mutation occurs.

## Reproduce (Linux, CMake, GCC/Clang, libcrypto headers, pthread)

    cmake -S . -B build -DCMAKE_BUILD_TYPE=Release
    cmake --build build -j4
    ctest --test-dir build --output-on-failure
    cmake -S . -B build-san -DCMAKE_BUILD_TYPE=Debug -DTB_SANITIZE=ON
    cmake --build build-san -j4
    ctest --test-dir build-san --output-on-failure
    python3 training/train_offline_test.py

For dependency-free stable-only build (no libcrypto or Python):
    cmake -S . -B build-stable -DTB_BUILD_SHADOW=OFF
    cmake --build build-stable
    ctest --test-dir build-stable --output-on-failure

Executed locally against a reconstructed canonical source tree with 25 changed source/test/build files hash-matched against GitHub: Release 13/13, ASan/UBSan 13/13, stable-only 4/4, CPU training synthetic 24/24 exports. No live trades, authentic historical replay, real NN training, full legacy test suite or target Ryzen benchmark. ProductOS credit limitation persists; no GitHub Actions.

Remaining: native streaming indicator snapshots and full R180 parity (including gap handling and revised MA/candle rules), H4/rolling M1 inputs, native HyperROOT integration and atomic multi-level settlement, calibrated hierarchical lookup (current wrapper uses exact lookup), signed model manifest/atomic publication, SIMD decision boundary parity, broker reservations/reconciliation, historical data, local Luna training, and demo qualification.

Next A4.13A.166: native streaming market indicator pipeline, deterministic snapshot parity against R180 and causal gaps/warm-up tests. Continue in canonical modules on dev. Do not promote until independently qualified.
