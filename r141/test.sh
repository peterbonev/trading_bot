#!/bin/sh
set -eu
umask 077
cd "$(dirname "$0")"
test "$#" = 1
dict=$(realpath "$1")
printf '%s  %s\n' 4c06f985bc906e41d904b9e29574a4a9c050962e363db3b455121f85739efd6a "$dict" | sha256sum -c -
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
mkdir "$work/journal"
g++ -std=c++14 -O2 -Wall -Wextra -Werror -fsanitize=undefined -fno-sanitize-recover=all test_journal.cpp -lquickfix -lsqlite3 -lpthread -o "$work/test_journal"
g++ -std=c++14 -O2 -Wall -Wextra -Wno-deprecated mock_journal_client.cpp -lquickfix -lsqlite3 -lpthread -o "$work/mock_journal_client"
g++ -std=c++14 -O2 -Wall -Wextra -Wno-deprecated mock_lifecycle.cpp -lquickfix -lsqlite3 -lpthread -o "$work/mock_lifecycle"
"$work/test_journal" "$dict" "$work/journal"
PYTHONDONTWRITEBYTECODE=1 python3 - "$work/journal" <<'PY'
import sys
from replay import inspect,unpack
r=inspect(sys.argv[1])
assert not r['online'] and not r['execution_enabled'] and not r['reconciled']
assert r['unresolved']==['cmd1'] and r['evidence_only'] and r['observed_events']==0
for bad in ('35=3:W;', '35=1:W;35=1:W;', '[269=1:0;'):
 try:unpack(bad)
 except ValueError:pass
 else:raise AssertionError(bad)
print('FIX_CRASH_REPLAY_STALE_PASS')
PY
PYTHONDONTWRITEBYTECODE=1 python3 mock_replay_tls.py "$work/mock_journal_client" "$dict"
PYTHONDONTWRITEBYTECODE=1 python3 mock_replay_tls.py "$work/mock_journal_client" "$dict" gap
PYTHONDONTWRITEBYTECODE=1 python3 test_lifecycle.py "$work/mock_lifecycle" "$dict"
PYTHONDONTWRITEBYTECODE=1 python3 test_lifecycle.py "$work/mock_lifecycle" "$dict" drop
