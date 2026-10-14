#!/bin/bash
set -euo pipefail
export PATH=/usr/local/bin:/usr/bin:/bin
ROOT=$(cd "$(dirname "$0")/.." && pwd)
CHECK=$(/usr/bin/mktemp -d /tmp/jarvis-check-XXXXXXXX)
/usr/bin/tar -C "$ROOT" --exclude=.git --exclude=.validation --exclude='.env*' --exclude='.venv*' --exclude=__pycache__ --exclude=.codex --exclude=.agents -cf - . | /usr/bin/tar -C "$CHECK" -xf -
cd "$CHECK"
/usr/bin/python3 -m venv venv
venv/bin/pip install --only-binary=:all: --require-hashes -r requirements.auth.txt -r requirements.tools-local.txt -r requirements.reader.txt
export PYTHONPATH=src
venv/bin/python -m unittest discover -s tests
