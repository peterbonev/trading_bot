#!/bin/sh
set -eu
umask 077
cd "$(dirname "$0")/.."
test "$#" = 2
export R151_MODEL="$(realpath "$1")" R151_DICT="$(realpath "$2")"
export PYTHONDONTWRITEBYTECODE=1
printf '%s  %s\n' 13773030cc3d61a980542ebca834ebf4dd576ddc530e771119b12394514f59c9 "$R151_MODEL" | sha256sum -c -
printf '%s  %s\n' 4c06f985bc906e41d904b9e29574a4a9c050962e363db3b455121f85739efd6a "$R151_DICT" | sha256sum -c -
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
g++ -std=c++14 -O2 -Wall -Wextra -Werror -fsanitize=undefined -fno-sanitize-recover=all r146/shadow_fixture.cpp -lquickfix -lpthread -o "$work/shadow_fixture"
export R151_NATIVE="$work/shadow_fixture" R146_FIXTURE="$work/shadow_fixture" R146_DICT="$R151_DICT" R150_MODEL="$R151_MODEL"
python3 -m unittest -v r151.test_admission r146.test_strategy r150.test_worker r150.test_scheduler r149.test_portfolio r148.test_service
PYTHONPATH=r147 python3 -m unittest discover -s r147 -v
