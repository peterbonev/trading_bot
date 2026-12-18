# 7q.7d — protected retention generation authority

Status: component qualification on synthetic Linux overlay storage only. No market data, broker login, order submission, or NN training.

## Trust boundary

The root administrator is the reviewer principal. A dedicated non-root signer
has a private Ed25519 key; the trading client uses a different UID and an
independently provisioned public-key pin and exact generation/record digest.
The root-owned state directory is not writable by either principal.
The signer uses `--protected-state ABSOLUTE_DIRECTORY`; the legacy
`--record` argument is retained for compatibility and is not an approved
protected-state deployment. Root must provision the service code, socket
directory, signer key, identities and client pins independently of the trading
process. Do not derive the trusted key pin from an untrusted key or advance
the client floor from an IPC response.

The store permits explicit generation 1 provisioning and exact compare-and-swap
successors of the same scope. The owner is root, the state is readable but not
writable by non-root users. The record contains hashes, not secret keys.
Separate scopes require separate trusted directories.

## Qualification

Run from a complete trusted checkout, as root only inside a disposable Linux
environment with Python cryptography and util-linux setpriv available:

    python3 -B training/retention_monotonic_privilege_test.py

Run ordinary repository qualification without granting root to the trading code:

    bash scripts/qualify_native_7c.sh TRADING_CHECKOUT PINNED_HYPERROOT_CHECKOUT

The privileged test is intentionally separate from default CTest. Five
unittest methods passed locally, including three independently terminated
writer subprocesses, concurrent CAS, permission and peer-UID checks,
symlink/mode refusal, injected synchronization errors and stale pin rejection.
The tested blobs match the dev repository:

- retention_pin_authority.py: e04712623ba28bb3c565035c1500d76529136cd9
- retention_authority_ipc.py: 9502b6d9afef18653d431126a263f726c1421577
- retention_monotonic_state.py: eefba1a97c8d969aa42a124138a74a4e5c036853
- retention_monotonic_privilege_test.py: 4de35f18d798fdc4ad79f6973cf38a8a27686310

## Remaining HOLDs

This is protection against unprivileged Linux actors, not malicious root,
signer-key compromise, kernel compromise, or a full-volume rollback.
Independent client-floor provisioning and a hardware-backed or remote
monotonic anchor remain deployment requirements. A failed directory sync
after rename leaves an ambiguous durable outcome: the successor can be
visible, but must not be independently provisioned or admitted on that
basis. Keep retention HOLD until an independent reviewer reconciles and
durably confirms it. Never silently reset genesis or adopt an orphan temporary
file. The component test demonstrates observed process-death state and lock
release, not power-loss durability. The full native build and CTest campaign
remain unexecuted; direct Git transport failed DNS in the test environment.
Physical SSD qualification is outstanding.

Architecture FROZEN; development ACTIVE; main not modified;
NN training HOLD; production HOLD.
