#!/bin/sh
set -eu
cd -- "$(dirname -- "$0")"
python3 -m venv .venv
.venv/bin/python -m pip install --disable-pip-version-check -r requirements.txt
.venv/bin/python -m vietdesk.runtime
echo 'Start VietDesk with .venv/bin/python -m vietdesk'
