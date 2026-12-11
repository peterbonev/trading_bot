#!/bin/sh
set -eu
umask 077
test "$#" = 1
test ! -e "$1"
tmp=$(mktemp)
trap 'rm -f "$tmp"' EXIT
curl --proto '=https' --proto-redir '=https' -fLsS --max-time 30 https://www.dukascopy.com/media-storage/10000000822/o -o "$tmp"
printf '%s  %s\n' 4c06f985bc906e41d904b9e29574a4a9c050962e363db3b455121f85739efd6a "$tmp" | sha256sum -c -
install -m 600 "$tmp" "$1"
