#!/bin/sh
set -eu
umask 077
cd "$(dirname "$0")"
test "$#" = 1
dict=$(realpath "$1")
printf '%s  %s\n' 4c06f985bc906e41d904b9e29574a4a9c050962e363db3b455121f85739efd6a "$dict" | sha256sum -c -
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
g++ -std=c++14 -O2 -Wall -Wextra -Werror -fsanitize=undefined -fno-sanitize-recover=all test_risk.cpp -lquickfix -lpthread -o "$work/test_risk"
"$work/test_risk"
g++ -std=c++14 -O2 -Wall -Wextra -Werror -fsanitize=undefined -fno-sanitize-recover=all ../r140/test_state.cpp -lquickfix -lpthread -o "$work/test_state"
"$work/test_state" "$dict"
g++ -std=c++14 -O2 -Wall -Wextra -Werror -fsanitize=undefined -fno-sanitize-recover=all ../r141/test_journal.cpp -lquickfix -lsqlite3 -lpthread -o "$work/test_journal"
mkdir "$work/journal"
"$work/test_journal" "$dict" "$work/journal"
