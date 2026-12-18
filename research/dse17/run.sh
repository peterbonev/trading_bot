#!/bin/sh
set -eu
cd "$(dirname "$0")"
build=$(mktemp -d)
trap 'rm -rf "$build"' EXIT
cc -std=c11 -O3 -Wall -Wextra -Werror guard.c test.c -o "$build/opt"
"$build/opt" > "$build/opt.log"
cc -std=c11 -O1 -g -fsanitize=address,undefined -fno-omit-frame-pointer -Wall -Wextra -Werror guard.c test.c -o "$build/san"
"$build/san" > "$build/san.log"
cmp "$build/opt.log" "$build/san.log"
cat "$build/opt.log"
