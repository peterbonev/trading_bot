# A4.13A.153 — AVX2 offline tensor and Argmax (HOLD)

C11 scalar reference and x86 GCC/Clang AVX2 target dispatch, with scalar fallback. No global AVX2 compiler switch required. Four FP64 lanes per vector. Normalize each valid tensor candle row using a frozen training-only mean and positive standard deviation; six features use four vector lanes plus a two-feature scalar tail. Masked padding is zero; reject invalid mask, origin, features or normalizers. This does not fit normalization parameters. Argmax checks all candidate metadata, vector-reduces eligible net outcomes, and resolves positive ties by smallest ID. Abstain on nonpositive gains. Input candidates remain read-only. Batch processing assigns disjoint half-open row slices, with exclusive output ownership, no shared accumulators or locks in the kernels. The test uses pthread creation/join, which is not a claim that the OS scheduler is lock-free. Caller owns bounds, immutable inputs and disjoint output slices. Do not compile with fast-math or FP contraction. No runtime use of training Argmax or ARIMA.

## Actual local tests
    cc -std=c11 -O2 -Wall -Wextra -Werror -ffp-contract=off simd_test.c -lm -pthread -o /tmp/a4simd && /tmp/a4simd
    cc -std=c11 -O1 -g -Wall -Wextra -Werror -ffp-contract=off -fsanitize=address,undefined simd_test.c -lm -pthread -o /tmp/a4simd_san && /tmp/a4simd_san

Both exited zero on x86_64 AMD EPYC 9V74, GCC 14.2.0. Output from both:
    SIMD checks PASS: AVX2=1 rows=4096 rejected=721 workers=4 tensor=79x6

Scalar/AVX2 tensor data and masks matched byte-for-byte on the fixture. Scalar and AVX2 row outcomes matched exactly as values across 4096 varied-length rows; four independent workers matched both. Invalid origin, eligibility, NaN and duplicate IDs rejected. Explicit tie and abstain tests passed. Actual local tested Git blobs:
simd.h d4f3d68a44499ca2d7d20673ceae1cc52b2e227c
simd_test.c 963eaabe815e9c9bd385981b5c38780be58431f2
training.h 391bfc8f5fd1551f415e4e228bd271d2389cd180

No throughput benchmark, ThreadSanitizer, non-AVX2 hardware test, full tensor-building vectorization, or real-market qualification claimed. AVX2 max reduction still has scalar metadata validation and scalar gathering/tie resolution. Six-feature reference rows are narrow; no inference or training speedup claim. Full NN weights and original trainer not yet available. Next A4.13A.154 portable corpus format, real teacher adapters and dataset admission. Local Luna training deferred. Live activation HOLD. No GitHub Actions.
