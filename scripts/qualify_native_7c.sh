#!/usr/bin/env bash
# Offline repository-wide qualification. Run from a complete, pinned checkout.
set -euo pipefail
if [[ $# != 2 ]]; then echo "usage: $0 TRADING_CHECKOUT PINNED_HYPERROOT_CHECKOUT" >&2; exit 2; fi
root=$(realpath "$1"); hr=$(realpath "$2")
for repo in "$root" "$hr"; do
  git -C "$repo" rev-parse --verify HEAD
  [[ -z $(git -C "$repo" status --porcelain --untracked-files=normal) ]] || { echo "dirty checkout: $repo" >&2; exit 2; }
done
out=$(mktemp -d "${TMPDIR:-/tmp}/tb7c-qualification.XXXXXXXX")
echo "evidence_directory=$out"
# This roster is explicitly the 7c minimum; it does not reconstruct the undocumented historical eight.
required=(behavior_native_lifecycle behavior_paired_quote_lifecycle behavior_native_stream_replay quote_calendar_ratio_python_parity dynamic_native_ratio_component ctrader_native_diagnostic_contracts native_v2_multifill_review_contracts ratio_native_node_recovery retention_pin_authority_contracts retained_native_multifill_authority_contracts retention_authority_ipc_contracts)
printf '%s\n' "${required[@]}" > "$out/required-tests.txt"
git -C "$root" rev-parse HEAD > "$out/trading-commit.txt"
git -C "$hr" rev-parse HEAD > "$out/hyperroot-commit.txt"
cmake --version > "$out/cmake-version.txt"
python3 -c 'import cryptography; print(cryptography.__version__)' > "$out/cryptography-version.txt"
for profile in optimized sanitized; do
  flags=(-DCMAKE_BUILD_TYPE=Release -DTB_SANITIZE=OFF)
  if [[ $profile == sanitized ]]; then flags=(-DCMAKE_BUILD_TYPE=Debug -DTB_SANITIZE=ON); fi
  build="$out/$profile"
  cmake -S "$root" -B "$build" -DBUILD_TESTING=ON -DTB_BUILD_SHADOW=ON "-DTB_HYPERROOT_DEV=$hr" "${flags[@]}" 2>&1 | tee "$out/$profile-configure.log"
  cmake --build "$build" --parallel "${JOBS:-2}" 2>&1 | tee "$out/$profile-build.log"
  ctest --test-dir "$build" --show-only=json-v1 > "$out/$profile-test-inventory.json"
  python3 - "$out/$profile-test-inventory.json" "$out/required-tests.txt" <<'PY'
import json,sys
from pathlib import Path
names={x['name'] for x in json.load(open(sys.argv[1]))['tests']}
required=set(Path(sys.argv[2]).read_text().splitlines())
if required-names: raise SystemExit('missing required CTest entries: '+str(sorted(required-names)))
PY
  ASAN_OPTIONS=halt_on_error=1 UBSAN_OPTIONS=halt_on_error=1 ctest --test-dir "$build" --output-on-failure --no-tests=error --output-junit "$out/$profile-results.xml" 2>&1 | tee "$out/$profile-ctest.log"
  python3 - "$out/$profile-test-inventory.json" "$out/$profile-results.xml" <<'PY'
import json,sys,xml.etree.ElementTree as ET
expected={x['name'] for x in json.load(open(sys.argv[1]))['tests']}
cases=list(ET.parse(sys.argv[2]).iter('testcase'))
seen={x.get('name') for x in cases}
if seen!=expected or len(cases)!=len(expected): raise SystemExit('CTest execution inventory mismatch')
if any(x.get('status') not in (None,'run') or any(x.find(k) is not None for k in ('failure','error','skipped')) for x in cases): raise SystemExit('CTest failure or nonexecuted test')
print(f'Full CTest inventory executed: {len(cases)}')
PY
done
echo 'NATIVE_FULL_CTEST_PASS (physical SSD and production authority not qualified by this runner)'
