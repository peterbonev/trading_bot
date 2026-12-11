#!/bin/sh
set -eu
umask 077
cd "$(dirname "$0")/.."
export PYTHONDONTWRITEBYTECODE=1
test "$#" = 2
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
g++ -std=c++14 -O2 -Wall -Wextra -Werror -fsanitize=undefined -fno-sanitize-recover=all r152/test_valuation.cpp -lquickfix -lpthread -o "$work/test_valuation"
g++ -std=c++14 -O2 -Wall -Wextra -Werror -fsanitize=undefined -fno-sanitize-recover=all r152/valuation_fixture.cpp -lquickfix -lpthread -o "$work/valuation_fixture"
"$work/test_valuation"
R152_VALUATION="$work/valuation_fixture" python3 -m unittest -v r152.test_audit
sh r151/test.sh "$1" "$2"
