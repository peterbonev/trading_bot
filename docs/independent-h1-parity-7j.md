# A169A.12h.8e.7j — independent native paired H1 reconstruction (partial)

DEV only, offline diagnostics. No order, runtime or NN authority changes. Predecessor dev tip ce78fc4f003aecdf339221c6873b3529cc72993c verified.

Native tests/integration/real_h1_parity_dump.c independently decodes TBQSEQ01 (no production reader dependency), validates exact sequence, prices, UTC order and calendar membership, counts expected full scheduled hours by interval overlap and uses a 60-bit observed-minute mask. Both BID and ASK OHLC are emitted only with all 60 observed minutes and bounded interquote and hour-edge gaps. Native input is little-endian uint64 start,end,count,max_gap_ms then session start/end pairs; stdout is uint64 expected H1 followed by records <Q8d (UTC opening minute, BID OHLC, ASK OHLC). Exit nonzero invalidates all stdout. The independent Python runner uses sets and grouped ticks, compares native bytes, reconciles actual count against the existing report and requires >=101 complete H1, no missing H1 and 120-366 day window. Pins report/calendar/stream/executable and publishes exclusive complete JSON via hard link, fsync of result file; directory durability not claimed. Python >=3.11 for hashlib.file_digest. Immutable inputs and trusted executable required.

Build and test from repo root:

    cc -std=c11 -O2 -Wall -Wextra -Wpedantic -Werror -ffp-contract=off tests/integration/real_h1_parity_dump.c -lm -o /tmp/real_h1_parity_dump
    python3 training/provider_h1_parity_test.py /tmp/real_h1_parity_dump

Real diagnostic input invocation (operator paths):

    python3 training/provider_h1_parity.py --report <report.json> --calendar <calendar.json> --stream <quotes.tbq> --executable /tmp/real_h1_parity_dump --output <new.json>

Successful diagnostic CLI exits 2 deliberately. Result TBH1NATIVEPARITY01 never authorizes training.

Locally executed strict C11 build, Python syntax compilation and 13 synthetic checks: five byte-parity cases (complete 21600 quotes / 120 H1, missing minute, excessive hour-edge gap, partial closure, adjacent intervals); five malformed streams rejected by both implementations (truncated, empty, wrong magic, crossed quote, wrong sequence); full runner, overwrite rejection, false report count rejection. Native and Python blobs c6a95a31c57150ffa4517e569a14f3b5a04936cb and 1abf9696e6a506fd2142bfc13e54b75fad8846a5; regression blob 7635cc59a6fc49b9890aca212a80579e16f45c51 match local files. Tests use artificial dates and reports, not actual market observations. Full CTest not run or registered; no comparison against live source archives or actual predecessor Python function execution. Python memory bounded by calendar window for open minutes and H1 results; production-scale throughput untested. H1 parity alone does not establish full M1 coverage across partial hours, upstream completeness, executable provenance or identity. Ratio parity remains pending.

Local getent returned no addresses for datafeed.dukascopy.com, www.histdata.com and tickdata.fxcorporate.com. No new real archive acquisitions; zero real corpora qualified this stage. No model training, economic replay or production authorization. FXCM remains authorized-import-only.

Checkpoint: INDEPENDENT_H1_COMPONENT_PASS — REPOSITORY_PUBLISHED — REAL_ACQUISITION_HOLD — REAL_H1_HOLD — REAL_NATIVE_M1_HOLD — REAL_NATIVE_H1_HOLD — RATIO_PARITY_HOLD — IDENTITY_HOLD — REAL_PARTITION_HOLD — NN_TRAINING_HOLD — ECONOMIC_HOLD — PRODUCTION_HOLD.

Next: dynamic multitimeframe ratio parity (distinguish quote-to-engine route parity from independent formula verification), network-enabled reviewed archive acquisition and full qualification per independently certified market-maker/feed.
