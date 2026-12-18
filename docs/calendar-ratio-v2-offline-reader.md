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
    python3 -m training.calendar_ratio_v2 <path-to-raw-TBRATIO2-stream>

No external packages are required. The tests use synthetic, independently assembled wire fixtures, validate schema, closure state, feature shapes and reject malformed header, mask, nonfinite/sign-zero values, invalid metadata, reordered origins, changed calendars and trailing partial records.

## Qualification

Five Python unittest methods passed locally on synthetic fixtures. This is COMPONENT PASS for the offline reader, not full cross-language native writer/reader parity, authentic market-data acquisition, a qualified calendar feature normalizer or a trained model. Further gates: generate an independently verified real tb_cal_pack witness from the same commit, byte-compare offline/native contracts, add chronology/provenance on actual provider files, then train and qualify a separate ABI before any runtime integration. DSE.18 predecessor recovery remains BLOCKED; production HOLD.
