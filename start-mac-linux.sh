#!/bin/sh
set -eu
cd "$(dirname "$0")"
[ -x .venv/bin/python ] || python3.12 -m venv .venv
.venv/bin/python -m pip install -q -r requirements.txt
echo 'Open http://127.0.0.1:8000 in your browser once the server starts.'
exec .venv/bin/python launch.py
