"""Serve only fixed local assets. No HTTP request can initiate a download."""
import hashlib
import json
import os
from pathlib import Path

MANIFEST = Path(__file__).resolve().parents[3]/'config'/'vad.json'


def asset(name):
    manifest=json.loads(MANIFEST.read_text(encoding='utf-8'))
    entries=[item for package in manifest['packages'] for item in package['files']]+manifest['licenses']
    item=next((item for item in entries if item['name']==name),None)
    if not item:
        raise FileNotFoundError('Unknown VAD asset')
    path=Path(os.getenv('JARVIS_VAD_DIR','/opt/jarvis-vad'))/name
    if path.is_symlink() or path.stat().st_size!=item['size']:
        raise FileNotFoundError('VAD asset unavailable')
    raw=path.read_bytes()
    if hashlib.sha256(raw).hexdigest()!=item['sha256']:
        raise FileNotFoundError('VAD asset integrity')
    mime='application/wasm' if name.endswith('.wasm') else 'text/javascript; charset=utf-8' if name.endswith(('.js','.mjs')) else 'application/octet-stream'
    return raw,mime
