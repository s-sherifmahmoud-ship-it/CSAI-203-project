#!/bin/sh
# macOS / Linux: ./start_shft.sh   (first time: chmod +x start_shft.sh)
cd "$(dirname "$0")"
exec python3 shft_launcher.py
