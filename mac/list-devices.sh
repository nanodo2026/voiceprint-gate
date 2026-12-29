#!/bin/sh
cd "$(dirname "$0")"
exec python3 voiceprint_gate_mac.py --list
