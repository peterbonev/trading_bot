#!/bin/sh
set -eu
umask 077
cd "$(dirname "$0")"
test "$#" = 1
dict=$(realpath "$1")
printf '%s  %s\n' 4c06f985bc906e41d904b9e29574a4a9c050962e363db3b455121f85739efd6a "$dict" | sha256sum -c -
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
g++ -std=c++14 -O2 -Wall -Wextra -Werror -fsanitize=undefined -fno-sanitize-recover=all test_config.cpp -lquickfix -lsqlite3 -lpthread -o "$work/test_config"
g++ -std=c++14 -O2 -Wall -Wextra -Wno-deprecated observe.cpp -lquickfix -lsqlite3 -lpthread -o "$work/observe"
"$work/test_config"
PYTHONDONTWRITEBYTECODE=1 python3 test_bridge.py
PYTHONDONTWRITEBYTECODE=1 python3 mock_observe.py "$work/observe" "$dict"
PYTHONDONTWRITEBYTECODE=1 python3 mock_observe.py "$work/observe" "$dict" gap
