#!/bin/sh
set -eu
cd "$(dirname "$0")/.."
export PYTHONDONTWRITEBYTECODE=1
test "$#" = 1
export R150_MODEL="$(realpath "$1")"
printf '%s  %s\n' 13773030cc3d61a980542ebca834ebf4dd576ddc530e771119b12394514f59c9 "$R150_MODEL" | sha256sum -c -
python3 -m unittest -v r150.test_worker r150.test_scheduler r149.test_portfolio r148.test_service
PYTHONPATH=r147 python3 -m unittest discover -s r147 -v
