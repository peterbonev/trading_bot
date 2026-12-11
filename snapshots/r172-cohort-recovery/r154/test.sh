#!/bin/sh
set -eu
umask 077
cd "$(dirname "$0")/.."
export PYTHONDONTWRITEBYTECODE=1
test "$#" = 2
export R154_MODEL="$(realpath "$1")"
dict="$(realpath "$2")"
printf '%s  %s\n' 13773030cc3d61a980542ebca834ebf4dd576ddc530e771119b12394514f59c9 "$R154_MODEL" | sha256sum -c -
printf '%s  %s\n' 4c06f985bc906e41d904b9e29574a4a9c050962e363db3b455121f85739efd6a "$dict" | sha256sum -c -
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
g++ -std=c++14 -O2 -Wall -Wextra -Wno-deprecated -fsanitize=undefined -fno-sanitize-recover=all r153/observe.cpp -lquickfix -lsqlite3 -lpthread -o "$work/observe"
g++ -std=c++14 -O2 -Wall -Wextra -Werror r143/seed_fixture.cpp -lquickfix -lsqlite3 -lpthread -o "$work/seed"
python3 -m unittest -v r154.test_unified r153.test_status
PYTHONPATH=.:r153:r143:r142 python3 r154/test_tls.py "$work/observe" "$dict" "$work/seed"
sh r152/test.sh "$1" "$2"
