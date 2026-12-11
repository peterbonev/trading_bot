# R182-ALICE-C — offline Sol decision boundary

Parent: bc85225fc6b2bc9aaa21530b6bb64916a759fcb4.
Run from the repository root: `node --test r182_sol/sol_boundary.test.mjs`.
Compatibility test environment: Node 22.16.0. Target runtime: Node 24+.
13/13 tests passed. Previous 65 tests were not rerun in this stage.

This is a standalone contract prototype, not a live API adapter. The caller must
supply a trusted synthetic candidate and a trusted mock transport. No built-in
network transport, credentials, scheduler, broker calls or order authority.
The normalized fields repeat selected R180 confluence checks; they do not prove
candle provenance, the 50-bar warmup, complete pivots or trade geometry. A later
server-owned projection must recompute the full R180 gate before any live call.
The requested model identifier gpt-6-sol is historical project configuration;
current availability, served model identity and schema support are unverified.

Candidate binding uses SHA-256 of canonical normalized evidence (not HyperROOT
storage). An instrument/close pair is attempted at most once per instance.
Strict response contract: candidateId, APPROVE/REDUCE/REJECT, reason enum.
Refusals, incomplete responses, extra keys, tool outputs, invalid usage and
mismatched model/candidate identities are rejected. No model decision can set
quantity, direction, SL, TP or authorization. All returns remain unqualified.

Default budget is zero calls and zero reserved tokens. Experimental defaults:
8192 reserved input tokens plus max_output_tokens=2048, 5-second transport
wait, 15-second candidate validity, at most 100 configured attempts per batch.
Reservations are not refunded even for failures. One request in flight; no
automatic retry; transport or response failure latches HOLD for that instance.
A timed-out trusted transport receives an abort signal; this is not a guarantee
of remote cancellation. Token usage is checked after the response. The input
reservation is an assumption, not a server-enforced token cap. No actual USD
budget or API price is claimed. State is in RAM and resets on restart; do not
use it as a persistent spending limit. All offline mock responses are synthetic.

Next R182-ALICE-D: integrate the server-owned R180 projection and regression
suite, verify model availability and pricing locally, implement an explicitly
budgeted transport with durable attempt accounting and independent model
qualification. Do not send live inference until those gates are satisfied.
Keep OpenAlice in supervision only, IC Markets account authentication on HOLD,
no broker orders, no GitHub Actions, HyperROOT as final pass.
