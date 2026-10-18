"""Operator-only storage preparation. Never called by Jarvis or an HTTP route."""
import argparse
import json
import os
from pathlib import Path
import secrets
import subprocess
from uuid import UUID,uuid4


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--models',type=Path,required=True)
    parser.add_argument('--registry',type=Path,required=True)
    parser.add_argument('--secrets',type=Path,required=True)
    parser.add_argument('--expected-mount',type=Path,default=Path('/srv/data'))
    args=parser.parse_args()
    if os.name=='nt' or os.geteuid()!=0:raise SystemExit('Run explicitly as the local operator with sudo, not inside Jarvis.')
    models=args.models.resolve(strict=True);mount=args.expected_mount.resolve(strict=True)
    if args.models.is_symlink() or models==mount or mount not in models.parents:raise SystemExit('Unexpected models path')
    result=json.loads(subprocess.check_output(['findmnt','-J','-T',str(models),'-o','TARGET,FSTYPE,OPTIONS'],text=True))['filesystems'][0]
    if Path(result['target'])!=mount or result['fstype']!='ext4' or 'rw' not in result['options'].split(','):
        raise SystemExit('Expected ext4 rw mount is not active; no files changed.')
    marker=models/'.jarvis-model-store.json'
    if marker.is_symlink():raise SystemExit('Store marker must not be a symlink')
    if marker.exists():
        document=json.loads(marker.read_text())
        if document.get('version')!=1:raise SystemExit('Unknown store marker version')
        store_id=document['store_id']
        if not isinstance(store_id,str) or str(UUID(store_id))!=store_id:raise SystemExit('Invalid store identity; not replaced')
    else:
        store_id=str(uuid4())
        with marker.open('x') as output:json.dump({'version':1,'store_id':store_id},output)
        marker.chmod(0o644)
    for directory in (args.registry,args.secrets):
        if directory.is_symlink() or mount not in directory.resolve().parents:raise SystemExit('Unexpected storage path')
        directory.mkdir(parents=True,exist_ok=True)
    os.chown(models,10001,10001);os.chown(args.registry,10001,10001);args.registry.chmod(0o750)
    # Only these NEW secrets. Never read/replace admin-token, account DB or CA.
    for name in ('library-token','model-control-token'):
        path=args.secrets/name
        if path.is_symlink():raise SystemExit('Secret path must not be a symlink')
        if not path.exists():
            fd=os.open(path,os.O_CREAT|os.O_EXCL|os.O_WRONLY,0o400)
            with os.fdopen(fd,'w') as target:target.write(secrets.token_hex(32)+'\n')
            os.chown(path,10001,10001)
        elif not 32<=len(path.read_text().strip())<=256 or not path.read_text().strip().isalnum():
            raise SystemExit('Existing new-service secret is invalid; not overwritten')
    print('Prepared storage without bootstrap, CA changes or existing-secret replacement.')
    print('JARVIS_MODEL_STORE_ID='+store_id)


if __name__=='__main__':main()
