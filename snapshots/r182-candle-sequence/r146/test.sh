#!/bin/sh
set -eu
umask 077
cd "$(dirname "$0")/.."
test "$#" = 1
dict=$(realpath "$1")
printf '%s  %s\n' 4c06f985bc906e41d904b9e29574a4a9c050962e363db3b455121f85739efd6a "$dict" | sha256sum -c -
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
g++ -std=c++14 -O2 -Wall -Wextra -Werror -fsanitize=undefined -fno-sanitize-recover=all r146/test_adapter.cpp -lquickfix -lpthread -o "$work/test_adapter"
g++ -std=c++14 -O2 -Wall -Wextra -Werror -fsanitize=undefined -fno-sanitize-recover=all r146/shadow_fixture.cpp -lquickfix -lpthread -o "$work/shadow_fixture"
"$work/test_adapter" "$dict"
R146_FIXTURE="$work/shadow_fixture" R146_DICT="$dict" PYTHONDONTWRITEBYTECODE=1 python3 -m r146.test_strategy 2>&1
PYTHONDONTWRITEBYTECODE=1 python3 -m unittest -v r125.test_blockers r126.test_recovery 2>&1
PYTHONDONTWRITEBYTECODE=1 python3 -m unittest discover -s r97c -v 2>&1
python3 - <<'PY'
import ast,subprocess
from pathlib import Path
for old,new,names in [('r119/switch.py','r119/math_core.py',['slope']),('r121/pivots.py','r121/pivot_core.py',['stage','sustained_stage']),('r122/hybrid.py','r122/gate.py',['model_evidence','decisions'])]:
 def funcs(raw):return {n.name:ast.dump(n,include_attributes=False) for n in ast.parse(raw).body if isinstance(n,ast.FunctionDef)}
 before=funcs(subprocess.check_output(['git','show','5f53f42:'+old],text=True));after=funcs(Path(new).read_text())
 assert all(before[n]==after[n] for n in names)
print('ORIGINAL_GATE_FUNCTION_AST_MATCH 5')
PY
