#!/bin/sh
set -eu
umask 077
cd "$(dirname "$0")"
test "$#" = 1
dict=$(realpath "$1")
printf '%s  %s\n' 4c06f985bc906e41d904b9e29574a4a9c050962e363db3b455121f85739efd6a "$dict" | sha256sum -c -
work=$(mktemp -d)
# Temporary binaries only; no real endpoints or credentials.
trap 'rm -f "$work/test_protocol" "$work/mock_client"; rmdir "$work"' EXIT
g++ -std=c++14 -O2 -Wall -Wextra test_protocol.cpp -lquickfix -o "$work/test_protocol"
g++ -std=c++14 -O2 -Wall -Wextra -Wno-deprecated mock_client.cpp -lquickfix -lpthread -o "$work/mock_client"
"$work/test_protocol" "$dict"
PYTHONDONTWRITEBYTECODE=1 python3 mock_tls.py "$work/mock_client" "$dict"
PYTHONDONTWRITEBYTECODE=1 python3 mock_tls.py "$work/mock_client" "$dict" gap
PYTHONDONTWRITEBYTECODE=1 python3 test_tls_identity.py
