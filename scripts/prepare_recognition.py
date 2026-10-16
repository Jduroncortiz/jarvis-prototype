"""Explicit installation only. A request never downloads a runtime or model."""
import argparse
import hashlib
import json
from pathlib import Path
import urllib.request


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--directory', required=True, type=Path)
    parser.add_argument('--model', choices=('base','small'), default='base')
    args = parser.parse_args()
    manifest = json.loads((Path(__file__).resolve().parents[1]/'config/recognition.json').read_text(encoding='utf-8'))
    artifact = manifest['models'][args.model]
    args.directory.mkdir(parents=True, exist_ok=True)
    target = args.directory/artifact['name']
    if target.exists():
        if target.is_symlink() or target.stat().st_size != artifact['size']:
            raise ValueError('Artefacto existente distinto: no se sobrescribe.')
        with target.open('rb') as source:
            if hashlib.file_digest(source,'sha256').hexdigest() != artifact['sha256']:
                raise ValueError('Artefacto existente distinto: no se sobrescribe.')
        print(f'{args.model}: tamaño y SHA-256 correctos')
        return
    temporary = target.with_suffix('.partial')
    created = False
    try:
        url = f"https://huggingface.co/{manifest['repository']}/resolve/{manifest['revision']}/{artifact['name']}"
        digest, size = hashlib.sha256(), 0
        with urllib.request.urlopen(url,timeout=30) as response, temporary.open('xb') as output:
            created = True
            while block := response.read(1024*1024):
                size += len(block)
                if size > artifact['size']:
                    raise ValueError('Tamaño de descarga excedido.')
                digest.update(block)
                output.write(block)
        if size != artifact['size'] or digest.hexdigest() != artifact['sha256']:
            raise ValueError('SHA-256/tamaño de descarga inválidos.')
        temporary.rename(target)
        print(f'{args.model}: descargado y verificado, {size} bytes')
    finally:
        if created and temporary.exists():
            temporary.unlink()


if __name__ == '__main__':
    main()
