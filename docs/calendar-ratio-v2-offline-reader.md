# M02.1 — offline TBRATIO2 calendar-ratio reader

Component scope: offline parser and structural validator only. Native runtime, order authority, active model ABI and deployed neural weights are unchanged. The source of truth for the wire contract is src/market/calendar_observation.c / src/market/ratio_wire.c and their headers. This reader is intentionally incompatible with TBRATIO1; no implicit downgrade, byte stripping or reuse of version-1 model weights.

## Contract

- Raw wire packet: exactly 18,112 bytes, eight-byte TBRATIO2 magic, little-endian header with version 2, 6 frames, 55 fields/frame, 1,902 trailing values.
- Base portion: 17,952 bytes. Each frame has a 64-bit mask followed by 55 finite canonical binary64 values; unmasked values must be positive zero; age field present and equal to the causal origin fraction. Trailing fields are finite and fields 2–5 per six-value bucket are nonnegative.
- Calendar suffix: 160 bytes, twenty 64-bit words. Calendar identity, dependency start, observed run, closures/resets, reopen wall minute, latest closure duration, finite closure jump, six completed-frame counts, six elapsed actual wall-time intervals.
- Metadata constraints replicate native tb_cal_unpack; unknown/reopened states, counts and elapsed cadence must be structurally consistent. Native does not authenticate the supplied calendar or prove source completeness.
- Explicit offline feature namespace TBRATIO2-CALENDAR-RAW-V1: 330 unnormalized snapshot values, 330 validity bits, 1,902 unnormalized trailing values and separately named raw calendar metadata. This is not a calibrated model input. Training normalization, calibration, provenance/authentication and actual live inference remain separate future tasks.
- Whole-stream auditor validates packet alignment, monotone origins and counters under a single calendar identity, and emits file SHA-256; it refuses empty or truncated input.

## Reproduce

From repository root:

    python3 -m unittest -v training.calendar_ratio_v2_test
    python3 training/calendar_ratio_v2_native_test.py <path-to-native-witness-dump>
    ctest --test-dir <build> -R '^calendar_ratio_v2_' --output-on-failure
    python3 -m training.calendar_ratio_v2 <path-to-raw-TBRATIO2-stream>

No external packages are required. The tests use synthetic, independently
assembled wire fixtures, validate schema, closure state, feature shapes and
reject malformed header, mask, nonfinite/sign-zero values, invalid metadata,
impossible session transitions, reordered origins, changed calendars and
trailing partial records.

## M02.2 native writer parity

`test_calendar_ratio_v2_witness_dump` is linked against the canonical C11
`tb_calendar_observation` target. It emits three full `TBRATIO2` packets:

1. a sparse-mask uninterrupted packet;
2. a dense packet populating all 55 frame fields in all six frames; and
3. a packet after a closure whose reopen time is later than the preceding
   packet origin and whose completed-frame counts increase without a reset.

The Python test independently assembles the 54,336 expected bytes from local
frozen wire constants, without using the reader's parser or codec math. It
compares the complete byte stream, all 330 frame values, all 330 validity bits,
all 1,902 trailing values, and every calendar suffix field. Native packing
canonicalizes negative zero in frame, trailing and closure-jump entries. Before
emitting, the native witness verifies rejection of ten malformed wire cases and
six invalid pack inputs; the Python reader independently rejects the identical
wire mutations.

This remains synthetic structural evidence. It proves native/offline contract
parity; it does not prove provider provenance, authentic trading calendars,
complete historical coverage, a calibrated feature ABI or production safety.

## M02.3 causal session replay

`test_calendar_session_replay_dump` drives the canonical C11 calendar observer
through three sessions: a 12,000-minute run, a scheduled closure, a second
session containing a deliberately omitted open minute, and a second scheduled
closure. It emits seven complete TBRATIO2 packets only when the native observer
reports readiness.

`training/calendar_session_replay_test.py` contains an independent Python
session and timeframe-frame oracle. It does not call the native calendar code;
it derives expected dependency starts, contiguous-run lengths, closures,
missing-open resets, reopen times, closure durations, jump bps, completed-frame
counts and elapsed wall-time intervals from the session schedule and supplied
bars. Every emitted field matches the oracle. The test also runs the stream
twice for determinism and audits the complete stream, including the exact
post-closure 1,440-minute H4 elapsed interval and the 12,238-minute M1 run
after the missing-open reset.

## Qualification

- M02.1 offline reader: `COMPONENT PASS`; six synthetic contract/negative tests.
- M02.2 native writer/offline reader parity: `COMPONENT PASS`; four integration
  tests plus native rejection self-checks on a sparse, dense and reopening
  witness stream.
- M02.3 session/gap replay: `COMPONENT PASS`; three independent-oracle tests
  over seven ready packets spanning two closures and a missing-open reset.
- Remaining M02 gates: authentic provider/session provenance, real gap and
  multi-day continuity replay, causal normalized feature ABI, strategy ontology
  and independent economics. DSE.18 predecessor recovery remains `BLOCKED`;
  production remains `HOLD`.

## Executed evidence — M02.2 cycle

- Baseline: `dev` `51b7df8771cb41d2e6f90583d3d9cd3ae7e005a3`; remote `main`
  `3bc6582b8f9e0bc6fff82a14af2b26e763e3f377`, unchanged.
- Changed/new paths: `CMakeLists.txt`, `training/calendar_ratio_v2.py`,
  `training/calendar_ratio_v2_test.py`,
  `tests/integration/calendar_ratio_v2_witness_dump.c`,
  `training/calendar_ratio_v2_native_test.py` and this document.
- `python3 -m unittest -v training.calendar_ratio_v2_test`: exit 0, 6/6
  reader, malformed-input and causal stream-transition tests passed.
- `python3 training/calendar_ratio_v2_native_test.py <witness-dump>`: exit 0,
  4/4 parity, complete-field decode, matched-rejection and stream-audit tests
  passed.
- `ctest -R '^calendar_ratio_v2_' --output-on-failure`: exit 0, 2/2 passed.
- Release CTest: 79/80 in the sandbox; the sole `EPERM` socket test passed when
  run outside the sandbox, giving 80/80 combined.
- ASan/UBSan CTest (`ASAN_OPTIONS=detect_leaks=0`): same result, 80/80
  combined.
- Stable-only `TB_BUILD_SHADOW=OFF`: 13/14 in the sandbox plus the exact IPC
  rerun outside the sandbox, giving 14/14 combined.
- `git diff --check`: exit 0.

## Executed evidence — M02.3 cycle

- Baseline: `dev` `ee6e3c77a2d099083ced16422fb5d3712baa6fc5`; remote `main`
  `3bc6582b8f9e0bc6fff82a14af2b26e763e3f377`, unchanged.
- Changed/new paths: `CMakeLists.txt`,
  `tests/integration/calendar_session_replay_dump.c`,
  `training/calendar_session_replay_test.py` and this document.
- `python3 training/calendar_session_replay_test.py <replay-dump>`: exit 0,
  3/3 tests passed over seven packets and 29,440 native-observer bars.
- `ctest -R '^calendar_(ratio_v2|session_replay)_' --output-on-failure`: exit
  0, 3/3 passed.
- Release CTest: 80/81 in the sandbox; the sole `EPERM` socket test passed when
  run outside the sandbox, giving 81/81 combined.
- ASan/UBSan CTest (`ASAN_OPTIONS=detect_leaks=0`): same result, 81/81
  combined.
- Stable-only `TB_BUILD_SHADOW=OFF`: 13/14 in the sandbox plus the exact IPC
  rerun outside the sandbox, giving 14/14 combined.
- `git diff --check`: exit 0.

The witness data is synthetic and contains no authentic provider provenance.
No production codec, model ABI, risk guard or order path changed. DSE.18
training remains `BLOCKED` and production remains `HOLD`.
