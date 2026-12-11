#!/bin/sh
set -eu
umask 077
cd "$(dirname "$0")/.."
test "$#" = 1
dict=$(realpath "$1")
printf '%s  %s\n' 4c06f985bc906e41d904b9e29574a4a9c050962e363db3b455121f85739efd6a "$dict" | sha256sum -c -
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
g++ -std=c++14 -O2 -Wall -Wextra -Werror -fsanitize=undefined -fno-sanitize-recover=all r148/test_pipe.cpp -lquickfix -lsqlite3 -lpthread -o "$work/test_pipe"
g++ -std=c++14 -O2 -Wall -Wextra -Wno-deprecated r148/observe.cpp -lquickfix -lsqlite3 -lpthread -o "$work/observe"
g++ -std=c++14 -O2 -Wall -Wextra -Werror r143/seed_fixture.cpp -lquickfix -lsqlite3 -lpthread -o "$work/seed"
"$work/test_pipe"
PYTHONDONTWRITEBYTECODE=1 python3 -m unittest -v r148.test_service 2>&1
PYTHONPATH=r148:r143 PYTHONDONTWRITEBYTECODE=1 python3 r148/test_tls.py "$work/observe" "$dict" "$work/seed"
PYTHONPATH=r147 PYTHONDONTWRITEBYTECODE=1 python3 -m unittest discover -s r147 -v 2>&1
