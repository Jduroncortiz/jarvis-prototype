"""Opt-in synthetic corpus over authenticated HTTPS; output remains private."""
import argparse
import getpass
from http.cookiejar import CookieJar
import json
from pathlib import Path
import ssl
import time
from urllib.parse import urlsplit
from urllib.request import build_opener, HTTPCookieProcessor, HTTPSHandler, Request


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--url', default='https://jarvis.home')
    p.add_argument('--ca', required=True)
    p.add_argument('--output', required=True, type=Path)
    p.add_argument('--deployed-sha', required=True)
    p.add_argument('--profile', required=True, help='Recorded identity, not a model activation command')
    p.add_argument('--length-mode', choices=('auto', 'manual'), default='auto')
    args = p.parse_args()
    parts = urlsplit(args.url)
    if parts.scheme != 'https' or parts.path not in ('', '/') or parts.username or parts.query or parts.fragment:
        p.error('Use the existing trusted HTTPS origin, without credentials/path/query.')
    origin = args.url.rstrip('/')
    opener = build_opener(HTTPSHandler(context=ssl.create_default_context(cafile=args.ca)), HTTPCookieProcessor(CookieJar()))
    csrf = None
    def call(path, body=None):
        headers = {'Origin':origin, 'Content-Type':'application/json'}
        if csrf:
            headers['X-CSRF-Token'] = csrf
        request = Request(origin+path, data=None if body is None else json.dumps(body).encode(), headers=headers)
        with opener.open(request, timeout=250) as response:
            if response.headers.get_content_type() == 'text/event-stream':
                first, events, start = None, [], time.monotonic()
                for line in response:
                    if line.startswith(b'data: '):
                        event = json.loads(line[6:])
                        if event.get('type') == 'delta' and event.get('text') and first is None:
                            first = time.monotonic()-start
                        events.append(event)
                return {'events':events, 'client_first_text_seconds':first, 'body_seconds':time.monotonic()-start}
            return json.load(response)
    corpus = json.loads((Path(__file__).resolve().parents[1]/'evaluation/web-corpus.json').read_text(encoding='utf-8'))
    report = {'kind':'OPERATOR REAL HTTP; quality must be manually scored', 'declared_sha':args.deployed_sha,
              'declared_profile':args.profile, 'corpus':corpus, 'turns':[]}
    call('/api/login', {'username':input('Dedicated evaluation account: '), 'password':getpass.getpass()})
    csrf = call('/api/session')['csrf']
    try:
        for sequence in corpus['conversations']:
            cid = call('/api/conversations', {})['id']
            call('/api/conversations/'+cid+'/options', {'web_mode':sequence['web_mode'], 'length_mode':args.length_mode,
                'manual_tokens':192, 'temperature':0, 'seed':42, 'top_p':1, 'top_k':40, 'min_p':0})
            for message in sequence['turns']:
                started = time.monotonic()
                try:
                    result = call('/api/conversations/'+cid+'/stream', {'message':message})
                    saved = call('/api/conversations/'+cid)
                    record = {'conversation':sequence['id'], 'message':message, **result, 'saved':saved, 'scores':None}
                except Exception as error:
                    record = {'conversation':sequence['id'], 'message':message, 'error_type':type(error).__name__, 'scores':None}
                record['client_total_seconds'] = time.monotonic()-started
                report['turns'].append(record)
                args.output.parent.mkdir(parents=True, exist_ok=True)
                with args.output.open('w', encoding='utf-8') as output:
                    json.dump(report, output, ensure_ascii=False, indent=2)
                args.output.chmod(0o600)
                print(sequence['id'], len(report['turns']), 'recorded; score privately')
    finally:
        call('/api/logout', {})


if __name__ == '__main__':
    main()
