#!/bin/sh
# Builds and installs the paper bot on Debian, Ubuntu or Raspberry Pi OS.
set -eu
cd "$(dirname "$0")/../.."
apt-get update
apt-get install -y --no-install-recommends build-essential cmake curl ca-certificates
cmake -S . -B build-paper -DCMAKE_BUILD_TYPE=Release -DBUILD_TESTING=OFF
cmake --build build-paper --target paper_bot -j
install -m 755 build-paper/paper_bot /usr/local/bin/paper_bot
install -d /etc/paper-bot
install -m 644 research/dse18/paper_volatility_v1.txt /etc/paper-bot/volatility_v1.txt
[ -e /etc/paper-bot/paper.conf ] || install -m 644 deploy/paper/paper.conf /etc/paper-bot/
install -m 644 deploy/paper/paper-bot.service /etc/systemd/system/
systemctl daemon-reload
systemctl enable paper-bot
systemctl restart paper-bot
echo "Running. Follow it with: journalctl -u paper-bot -f"
