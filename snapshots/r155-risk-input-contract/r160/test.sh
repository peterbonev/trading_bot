#!/bin/sh
set -eu
cd "$(dirname "$0")/.."
mode=${1:-fixture}
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT HUP INT TERM
case "$mode" in
    fixture)
        mkdir "$work/r140" "$work/r145" "$work/r156"
        cp r145/risk.hpp "$work/r145/risk.hpp"
        cp r156/fixture_state.hpp "$work/r140/state.hpp"
        cp r156/native.cpp "$work/r156/native.cpp"
        cmp r145/risk.hpp "$work/r145/risk.hpp"
        g++ -std=c++17 -Wall -Wextra -Werror -O2 -fsanitize=undefined -fno-sanitize-recover=all "$work/r156/native.cpp" -o "$work/native"
        echo 'R156_FIXTURE_DECLARATIONS_ONLY'
        export R160_CONSTANT_FIXTURE=1
        ;;
    native)
        g++ -std=c++17 -Wall -Wextra -O2 -fsanitize=undefined -fno-sanitize-recover=all r156/native.cpp -lquickfix -o "$work/native"
        echo 'R156_NATIVE_HEADER_BUILD_PASS'
        ;;
    *) echo 'usage: sh r156/test.sh [fixture|native]' >&2; exit 2;;
esac
PYTHONPATH=.:r155 R156_BINARY="$work/native" python3 -m unittest -v r155.test_handoff r156.test_bridge r157.test_admission r158.test_lifecycle r159.test_replay r160.test_adapter
