#!/bin/sh
# Install Tahta Uykuda on a Pardus ETAP smartboard from a built .deb.
#   sudo ./scripts/install-board.sh dist/tahta-uykuda_0.1.0_all.deb
# The agent starts in SAFE "observe" mode. Nothing is put to sleep until you edit
# /etc/tahta-uykuda/config.toml (see docs/HARDWARE_TEST.md first).
set -eu
[ "$(id -u)" = 0 ] || { echo "Run with sudo"; exit 1; }
DEB=${1:?path to .deb}
apt-get update
apt-get install -y python3-numpy python3-pandas python3-sklearn python3-fastapi python3-uvicorn python3-fpdf \
    python3-pyqt5 x11-xserver-utils libxss1
dpkg -i "$DEB" || apt-get -f install -y
echo
echo "Installed. Next steps:"
echo "  1) tahta-uykuda detect > ~/tahta-detect.json     (send this file to your team)"
echo "  2) edit /etc/tahta-uykuda/config.toml (board_id, token, server_url)"
echo "  3) sudo systemctl restart tahta-uykuda-agent && journalctl -u tahta-uykuda-agent -f"
