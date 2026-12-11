#!/bin/sh
set -eu
umask 077
cd "$(dirname "$0")"
test "$#" = 1
dict=$(realpath "$1")
printf '%s  %s\n' 4c06f985bc906e41d904b9e29574a4a9c050962e363db3b455121f85739efd6a "$dict" | sha256sum -c -
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
g++ -std=c++14 -O2 -Wall -Wextra -Wno-deprecated recover.cpp -lquickfix -lsqlite3 -lpthread -o "$work/recover"
g++ -std=c++14 -O2 -Wall -Wextra -Werror -fsanitize=undefined -fno-sanitize-recover=all seed_fixture.cpp -lquickfix -lsqlite3 -lpthread -o "$work/seed_fixture"
g++ -std=c++14 -O2 -Wall -Wextra -Werror -fsanitize=undefined -fno-sanitize-recover=all test_epoch.cpp -lquickfix -lsqlite3 -lpthread -o "$work/test_epoch"
mkdir "$work/epoch"
"$work/test_epoch" "$work/epoch"
PYTHONDONTWRITEBYTECODE=1 python3 -m unittest -v test_retry 2>&1
PYTHONDONTWRITEBYTECODE=1 python3 test_recovery.py "$work/recover" "$dict" "$work/seed_fixture"
