"""Explicit operator download, pinned artifact verification; never a chat path."""
import argparse
import hashlib
import json
from pathlib import Path
import urllib.request


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--directory', required=True)
    parser.add_argument('--comparison', action='store_true', help='Explicit temporary Kokoro artifacts only')
    args = parser.parse_args()
    filename = 'voice-comparison.json' if args.comparison else 'voice.json'
    manifest = json.loads((Path(__file__).resolve().parents[1]/'config'/filename).read_text())
    directory = Path(args.directory)
    directory.mkdir(parents=True, exist_ok=True)
    for file in manifest['files']:
        destination = directory/file['name']
        if destination.exists():
            if destination.stat().st_size == file['size'] and hashlib.sha256(destination.read_bytes()).hexdigest() == file['sha256']:
                print(file['name']+': verified')
                continue
            raise SystemExit('Existing artifact differs; do not overwrite: '+file['name'])
        temporary = destination.with_suffix(destination.suffix+'.download')
        url = file.get('url') or f"https://huggingface.co/{manifest['repository']}/resolve/{manifest['revision']}/{file['path']}"
        try:
            digest, size = hashlib.sha256(), 0
            with urllib.request.urlopen(url, timeout=30) as response, temporary.open('xb') as output:
                while chunk := response.read(1024*1024):
                    size += len(chunk)
                    if size > file['size']:
                        raise ValueError('oversized_artifact')
                    digest.update(chunk)
                    output.write(chunk)
            if size != file['size'] or digest.hexdigest() != file['sha256']:
                raise ValueError('artifact_checksum')
            temporary.replace(destination)
            print(file['name']+': verified')
        finally:
            temporary.unlink(missing_ok=True)


if __name__ == '__main__':
    main()
