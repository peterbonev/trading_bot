#!/bin/sh
set -eu
cd "$(dirname "$0")"
build=$(mktemp -d)
trap 'rm -rf "$build"' EXIT
export ASAN_OPTIONS=detect_leaks=0
for mode in opt san; do
 if [ "$mode" = opt ]; then flags='-O3'; else flags='-O1 -g -fsanitize=address,undefined -fno-omit-frame-pointer'; fi
 for name in test test_dse16 test_dse17 safety; do
  cc -std=c11 $flags -Wall -Wextra -Werror dse17.c dse16.c symmetric.c guard.c "$name.c" -lm -o "$build/$mode-$name"
  "$build/$mode-$name" > "$build/$mode-$name.log"
  if [ "$mode" = san ]; then cmp "$build/opt-$name.log" "$build/san-$name.log"; fi
 done
done
for name in test test_dse16 test_dse17 safety; do cat "$build/opt-$name.log"; done
cc -std=c11 -O3 -Wall -Wextra -Werror -fPIC -shared dse17.c dse16.c symmetric.c guard.c -lm -o dse17.so
python native17.py
