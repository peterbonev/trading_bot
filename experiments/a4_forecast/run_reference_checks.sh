#!/bin/sh
# Offline reference checks only; no broker access, no GitHub Actions.
set -eu
cd "$(dirname "$0")"
build=$(mktemp -d)
trap 'rm -rf "$build"' EXIT HUP INT TERM
cc=${CC:-cc}
python=${PYTHON:-python3}
for test in nn_router model_gate settlement_journal hierarchy simd_infer shadow_bridge replay_builder portfolio_guard integration; do
  src="${test}_test.c"
  "$cc" -std=c11 -O2 -Wall -Wextra -Werror -Wno-misleading-indentation -ffp-contract=off "$src" -lcrypto -lm -pthread -o "$build/$test"
  "$build/$test"
  "$cc" -std=c11 -O1 -g -Wall -Wextra -Werror -Wno-misleading-indentation -ffp-contract=off -fsanitize=address,undefined -fno-omit-frame-pointer "$src" -lcrypto -lm -pthread -o "$build/$test-san"
  "$build/$test-san"
done
"$python" train_offline_test.py
printf '%s\n' 'A164 REFERENCE CHECKS PASS — MARKET/LIVE HOLD'
