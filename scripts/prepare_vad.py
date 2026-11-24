"""Explicit build/operator install of allowlisted, verified offline VAD assets."""
import argparse
import base64
import hashlib
import io
import json
from pathlib import Path
import tarfile
import tempfile
import urllib.request

MANIFEST = Path(__file__).resolve().parents[1]/'config'/'vad.json'


def download(url, maximum):
    if not url.startswith(('http://', 'https://')):
        return (Path(__file__).resolve().parent.parent / url).read_bytes()
    with urllib.request.urlopen(url,timeout=30) as response:
        data=response.read(maximum+1)
    if len(data)>maximum:
        raise ValueError('VAD download too large')
    return data


def publish(directory, item, raw):
    if len(raw)!=item['size'] or hashlib.sha256(raw).hexdigest()!=item['sha256']:
        raise ValueError('VAD asset checksum')
    destination=directory/item['name']
    if destination.is_symlink() or (destination.exists() and destination.read_bytes()!=raw):
        raise ValueError('Do not overwrite a different VAD artifact')
    if not destination.exists():
        with tempfile.NamedTemporaryFile(dir=directory,prefix='.vad-',delete=False) as target:
            temporary=Path(target.name)
            target.write(raw)
        try:
            temporary.replace(destination)
            destination.chmod(0o644)
        finally:
            temporary.unlink(missing_ok=True)


def install(directory):
    directory=Path(directory)
    if directory.is_symlink():
        raise ValueError('VAD directory must not be a symlink')
    directory.mkdir(parents=True,exist_ok=True)
    manifest=json.loads(MANIFEST.read_text(encoding='utf-8'))
    for package in manifest['packages']:
        raw=download(package['url'],40*1024*1024)
        actual='sha512-'+base64.b64encode(hashlib.sha512(raw).digest()).decode()
        if actual!=package['integrity']:
            raise ValueError('VAD package integrity')
        with tarfile.open(fileobj=io.BytesIO(raw),mode='r:gz') as archive:
            for item in package['files']:
                member=archive.getmember(item['member'])
                if not member.isfile() or member.size!=item['size']:
                    raise ValueError('Invalid VAD tar member')
                # Never extract paths, links, scripts, dependencies or arbitrary members.
                with archive.extractfile(member) as source:
                    publish(directory,item,source.read(item['size']+1))
    for item in manifest['licenses']:
        publish(directory,item,download(item['url'],item['size']))


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--directory',required=True)
    install(parser.parse_args().directory)
