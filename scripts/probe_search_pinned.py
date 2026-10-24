"""Isolated local Docker probe; does not touch any Compose deployment."""
import argparse
import json
from pathlib import Path
import secrets
import subprocess
import tempfile
import time
import uuid

IMAGE = 'docker.io/searxng/searxng@sha256:70f100d04af1ac841d59ffc1b6354e9e264c161ae47d5251be4e598013386065'


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--live', action='store_true', help='Real engines, public synthetic NASA query; no page reading')
    args = parser.parse_args()
    root = Path(__file__).resolve().parents[1]
    name = 'jarvis-search-probe-' + uuid.uuid4().hex[:12]
    with tempfile.TemporaryDirectory(prefix='jarvis-search-probe-') as directory:
        secret = Path(directory)/'secret'
        secret.write_text(secrets.token_hex(32), encoding='ascii')
        command = ['docker','run','--rm','-i','--name',name,'--cap-drop=ALL',
                   '--security-opt=no-new-privileges','--memory=512m','--pids-limit=64',
                   '-e','PYTHONPATH=/app:/usr/local/searxng']
        if not args.live:
            command += ['--network','none']
        for source, target in ((root/'deploy','/app'), (root/'config/searxng/settings.yml','/etc/searxng/settings.yml'),
                               (secret,'/run/secrets/searxng-secret'), (root/'tests/integration/search_pinned.py','/test.py')):
            command += ['--mount',f'type=bind,source={source},target={target},readonly']
        command += ['--entrypoint','/usr/local/searxng/.venv/bin/python',IMAGE]
        try:
            if not args.live:
                subprocess.run(command+['/test.py'], check=True, timeout=30)
            else:
                for engine in ('bing','duckduckgo'):
                    started = time.monotonic()
                    result = subprocess.run(command+['/app/searxng_job.py'], input=json.dumps({
                        'query':'NASA Artemis official mission','language':'en','time_range':'any','engines':engine}),
                        text=True, capture_output=True, check=True, timeout=15)
                    document = json.loads(result.stdout)
                    print(json.dumps({'requested':engine,'wall_seconds':round(time.monotonic()-started,4),
                        'engines':document.get('jarvis_engines'), 'results':len(document.get('results',[])),
                        'errors':document.get('unresponsive_engines'), 'job_error':document.get('jarvis_error')}))
        finally:
            # Own uniquely named disposable container only, including CLI timeout.
            subprocess.run(['docker','rm','-f',name], capture_output=True, timeout=15)


if __name__ == '__main__': main()
