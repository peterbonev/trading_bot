#!/bin/sh
set -eu
umask 077
cd "$(dirname "$0")/.."
test "$#" = 1
dict=$(realpath "$1")
printf '%s  %s\n' 4c06f985bc906e41d904b9e29574a4a9c050962e363db3b455121f85739efd6a "$dict" | sha256sum -c -
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
g++ -std=c++14 -O2 -Wall -Wextra -Wno-deprecated -fsanitize=undefined -fno-sanitize-recover=all r149/observe.cpp -lquickfix -lsqlite3 -lpthread -o "$work/observe"
g++ -std=c++14 -O2 -Wall -Wextra -Werror r143/seed_fixture.cpp -lquickfix -lsqlite3 -lpthread -o "$work/seed"
PYTHONDONTWRITEBYTECODE=1 python3 -m unittest -v r149.test_portfolio r148.test_service 2>&1
PYTHONPATH=.:r149:r143:r142 PYTHONDONTWRITEBYTECODE=1 python3 r149/test_tls.py "$work/observe" "$dict" "$work/seed"
PYTHONPATH=r147 PYTHONDONTWRITEBYTECODE=1 python3 -m unittest discover -s r147 -v 2>&1
