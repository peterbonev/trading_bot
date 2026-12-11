# R182-ALICE-E — inference transport and durable reservation accounting

Parent: ea6f774df115d21f03b1d01bb3002c510f2559c5.
Run from the trading_bot repository root:

    node --test r182_sol/sol_boundary.test.mjs r182_inference/transport.test.mjs

Compatibility run: Node 22.16.0, 28/28 PASS (15 new transport tests and 13
prior Sol tests). The prior R182C files match their Git blob hashes. Target
Node 24 and the other 79 tests remain to be rerun. No external API requests,
broker calls, ProductOS, GitHub Actions, scheduler or HyperROOT changes.

## Transport

makeTransport defaults to DISABLED. MOCK uses only 127.0.0.1 and never sends
an Authorization header. PAID_SYNTHETIC is a prepared, untested path requiring
explicit operator approval, a separate matching journal, unexpired policy and
OPENAI_API_KEY in the trusted operator environment. Do not enable it until the
operator approves pricing, quota and a bounded qualification batch. The fixed
endpoint is https://api.openai.com/v1/responses. Direct single POST, TLS
verification, default service tier, no redirects, no retries, 4-second local
timeout, response size cap, no tools. The input must exactly equal the existing
R182C canonical synthetic request. The original validator checks the response
before it is released. No changes to R180, R182C or R182D. This is a standalone
transport compatible with OfflineSol, not a deployed Node-RED service.

## Journal

initializeJournal(dir, policy) explicitly creates a new private directory on a
trusted local Linux filesystem. No automatic recreation or budget rollover.
Policy fields: mode (MOCK or PAID_SYNTHETIC), model (gpt-6-sol), maxCalls,
maxTokens, maxNanoUsd, inputNanoUsd, outputNanoUsd, expiresAt (Unix ms).
Each attempt reserves 8192 input + 2048 output tokens. Rates are integer
nanodollars per token; 2500 and 10000 correspond to $2.50 and $10 per million.
Reserve $0.04096 per attempt at those rates; standard uncached input is $2/1M
per https://developers.openai.com/api/docs/models/gpt-6-sol (2026-12-02).
Review prices, processing tier and account terms before use. The conservative
input rate uses the published cache-write rate. These are local estimates,
not an invoice cap: the input reservation is not a provider-enforced limit,
pricing may change, and failed/aborted requests can still be billed.

The journal enforces all three per-journal ceilings before I/O, persists and
fsyncs each reservation and outcome, and keeps the full reservation even after
success. It never refunds or automatically retries. The exclusive lock is
held across the request. A failed result, torn journal, missing journal,
unresolved reservation or remaining crash lock prevents further requests.
A real child was SIGKILLed after a loopback POST; the next process was blocked.
This tests process crash behavior, not physical power-loss durability.

Inspect a journal using journalStatus(dir) from transport.mjs. If HOLD,
retain the entire directory, stop the operator process and reconcile usage
with the provider before explicitly authorizing any new batch. Do not delete
a lock, truncate the file, reset the journal, or create replacement budgets
to bypass reservations. Reported usage is estimated from validated completed
responses; it excludes unknown failed-call costs, so reserved cost remains
conservatively consumed. The journal stores no API keys or raw request/response
payloads. It stores symbol/close IDs and reservations. Keep it outside Git.

## Qualification limitations

Per-journal controls require a trusted operator, OS isolation and a protected
local filesystem. They are not an account-wide or tamper-proof spending limit;
a privileged caller could create another journal or edit files. No provider
account access or real served-model identity has been confirmed. Every Sol
result remains unqualified and lacks order authority. Synthetic data only.
Actual OpenAlice workspace acceptance, IC Markets authentication, live
M1 protection, actual inference qualification and profitability remain HOLD.
Next R182-ALICE-F: latest-quote revalidation without blind tick suppression;
then independently qualify the transport on a separately authorized batch.
HyperROOT remains the final pass.
