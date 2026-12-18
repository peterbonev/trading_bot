# Active development and experiments

The canonical project layout at the repository root matches main. Do not deploy from this branch.

- a4_forecast/: exact active A4.13A.164 research subtree, including native reference code, training scripts, tests and handoff. Continue development here or use focused subdirectories under experiments/ until components are promoted to canonical modules.
- legacy/: previous forecasting branch's complete historical research lineage excluding a4_forecast, preserved here for cross-reference and experiments. Nothing in this directory is built by the root CMake configuration.
- All divergent historical branches (including the old main) are frozen with exact trees and commit history on archive under snapshots/<original-branch>; see its manifest. They are not duplicated into the active checkout.

Reproduce current reference tests: cd experiments/a4_forecast && sh run_reference_checks.sh (requires C11, POSIX, libcrypto, and offline Python/PyTorch). Market and live HOLD. No experimental output, credentials or unqualified weights may be promoted to main. Native C/Rust runtime only; Python training only. No GitHub Actions.
