#!/usr/bin/env python3
"""Thin compatibility hook: trusted OpenClaw Telegram update on stdin.

No hardcoded recipient and no watcher process. Use a protected service account;
never attach this command to an unauthenticated HTTP webhook.
"""
import json
import os
import sys
from jarvis.coding.telegram import BridgeClient, dispatch, summary


def main():
    raw=sys.stdin.buffer.read(16385)
    if len(raw)>16384:raise ValueError('update_too_large')
    client=BridgeClient(os.environ['JARVIS_CODING_ORIGIN'],os.environ['JARVIS_CODING_BRIDGE_KEY_FILE'],os.getenv('JARVIS_CODING_CA_FILE'))
    print(summary(dispatch(json.loads(raw),client)))


if __name__=='__main__':
    try:main()
    except Exception:
        print('dispatch_failed; use the shared task view to reconcile',file=sys.stderr)
        sys.exit(1)
