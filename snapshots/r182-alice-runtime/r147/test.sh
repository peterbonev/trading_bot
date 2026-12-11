#!/bin/sh
set -eu
cd "$(dirname "$0")/.."
export PYTHONDONTWRITEBYTECODE=1
PYTHONPATH=r147 python3 -m unittest discover -s r147 -v
python3 -m unittest discover -s r95 -v
python3 -m unittest discover -s r97c -v
python3 -m unittest discover -s r97d -v
