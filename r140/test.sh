#!/bin/sh
set -eu
umask 077
cd "$(dirname "$0")"
test "$#" = 1
dict=$(realpath "$1")
printf '%s  %s\n' 4c06f985bc906e41d904b9e29574a4a9c050962e363db3b455121f85739efd6a "$dict" | sha256sum -c -
work=$(mktemp -d)
trap 'rm -f "$work/test_state" "$work/mock_state_client"; rmdir "$work"' EXIT
g++ -std=c++14 -O2 -Wall -Wextra -Werror -fsanitize=undefined -fno-sanitize-recover=all test_state.cpp -lquickfix -lpthread -o "$work/test_state"
g++ -std=c++14 -O2 -Wall -Wextra -Wno-deprecated mock_state_client.cpp -lquickfix -lpthread -o "$work/mock_state_client"
"$work/test_state" "$dict"
PYTHONDONTWRITEBYTECODE=1 python3 ../r139/mock_tls.py "$work/mock_state_client" "$dict"
PYTHONDONTWRITEBYTECODE=1 python3 ../r139/mock_tls.py "$work/mock_state_client" "$dict" gap
