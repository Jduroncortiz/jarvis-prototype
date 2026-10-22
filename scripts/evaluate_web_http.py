"""Opt-in synthetic corpus over authenticated HTTPS; standard library only."""
import argparse
import getpass
import hashlib
from http.client import HTTPException
from http.cookiejar import CookieJar
import json
import os
from pathlib import Path
import ssl
import re
import tempfile
import time
from urllib.error import HTTPError, URLError
from urllib.parse import urlsplit
from urllib.request import build_opener, HTTPCookieProcessor, HTTPSHandler, HTTPRedirectHandler, ProxyHandler, Request


MODES = ('disabled', 'automatic', 'requested')


def validate_corpus(document):
    if (not isinstance(document, dict) or set(document) != {'version','rubric','conversations'} or type(document.get('version')) is not int or document['version'] != 1
            or not isinstance(document.get('rubric'), dict) or not document['rubric']
            or not isinstance(document.get('conversations'), list)):
        raise ValueError('Invalid corpus header/rubric/conversations')
    if (set(document['rubric']) != {'completion','support','continuity','failure'}
            or any(not isinstance(v,str) or not v.strip() for v in document['rubric'].values())):
        raise ValueError('Invalid rubric')
    identifiers, total = set(), 0
    for sequence in document['conversations']:
        if (not isinstance(sequence, dict) or set(sequence) != {'id', 'web_mode', 'turns'}
                or not isinstance(sequence['id'], str) or not re.fullmatch(r'[a-z0-9][a-z0-9-]{0,79}',sequence['id'])
                or sequence['id'] in identifiers or sequence['web_mode'] not in MODES
                or not isinstance(sequence['turns'], list) or not sequence['turns']):
            raise ValueError('Invalid or duplicate sequence; use disabled/automatic/requested')
        identifiers.add(sequence['id'])
        for text in sequence['turns']:
            if not isinstance(text, str) or not text.strip() or len(text.encode('utf-8')) > 4096:
                raise ValueError('Invalid turn (nonempty UTF-8, <=4096 bytes)')
            total += 1
    if total != 20:
        raise ValueError('The frozen corpus must contain exactly 20 turns')
    return document


def error_info(error, phase):
    category = ('http' if isinstance(error, HTTPError) else 'transport' if isinstance(
        error, (URLError, OSError, HTTPException)) else 'protocol' if isinstance(error, ValueError) else 'runner')
    result = {'phase': phase, 'category': category, 'type': type(error).__name__}
    if isinstance(error, HTTPError):
        result['http_status'] = error.code
    return result


class CallError(Exception):
    def __init__(self, original, result):
        super().__init__(type(original).__name__)
        self.original, self.result = original, result


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, request, *args, **kwargs):
        return None  # Never forward an Origin/CSRF header to another destination.


class Client:
    def __init__(self, origin, ca):
        parts = urlsplit(origin)
        if (parts.scheme != 'https' or not parts.hostname or parts.path not in ('', '/')
                or parts.username or parts.password or parts.query or parts.fragment):
            raise ValueError('Use the trusted HTTPS origin without credentials/path/query')
        self.origin, self.csrf = origin.rstrip('/'), None
        self.opener = build_opener(ProxyHandler({}), NoRedirect(), HTTPSHandler(context=ssl.create_default_context(cafile=ca)),
                                   HTTPCookieProcessor(CookieJar()))

    def call(self, path, body=None, stream=False, progress=lambda result: None):
        headers = {'Origin': self.origin, 'Content-Type': 'application/json'}
        if self.csrf:
            headers['X-CSRF-Token'] = self.csrf
        request = Request(self.origin+path, data=None if body is None else json.dumps(body).encode('utf-8'), headers=headers)
        timing = {'request_to_headers_seconds': None, 'request_to_first_text_seconds': None,
                  'request_to_stream_end_seconds': None, 'request_to_response_end_seconds': None}
        result = {'events': [], 'timing': timing} if stream else {'timing': timing}
        # Includes DNS/connect/TLS/send and server queueing, not just response body.
        started = time.monotonic()
        try:
            with self.opener.open(request, timeout=250) as response:
                timing['request_to_headers_seconds'] = time.monotonic()-started
                result['http_status'] = response.status
                if stream:
                    if response.headers.get_content_type() != 'text/event-stream':
                        raise ValueError('Expected SSE')
                    for line in response:
                        if line.startswith(b'data: '):
                            event = json.loads(line[6:])
                            if not isinstance(event, dict) or not isinstance(event.get('type'), str):
                                raise ValueError('Invalid SSE event')
                            if event['type'] == 'delta' and event.get('text') and timing['request_to_first_text_seconds'] is None:
                                timing['request_to_first_text_seconds'] = time.monotonic()-started
                            result['events'].append(event)
                            progress(result)
                    timing['request_to_stream_end_seconds'] = time.monotonic()-started
                    if not result['events'] or result['events'][-1]['type'] != 'done':
                        raise ValueError('Stream ended without done')
                else:
                    result['data'] = json.load(response)
                timing['request_to_response_end_seconds'] = time.monotonic()-started
            return result
        except (HTTPError, URLError, OSError, HTTPException, ValueError) as error:
            timing['attempt_end_seconds'] = time.monotonic()-started
            if isinstance(error, HTTPError):
                timing['request_to_headers_seconds'] = timing['attempt_end_seconds']
                result['http_status'] = error.code
                error.close()
            progress(result)
            raise CallError(error, result) from None


class Report:
    def __init__(self, path, value):
        self.path, self.value = path, value
        path.parent.mkdir(parents=True, exist_ok=True)
        descriptor = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
        os.close(descriptor)
        self.save()

    def save(self):
        name = None
        try:
            with tempfile.NamedTemporaryFile('w', encoding='utf-8', dir=self.path.parent, delete=False) as file:
                name = file.name
                json.dump(self.value, file, ensure_ascii=False, indent=2)
                file.flush()
                os.fsync(file.fileno())
            os.replace(name, self.path)
            self.path.chmod(0o600)
        finally:
            if name and os.path.exists(name):
                os.unlink(name)

    def error(self, error, phase, record=None):
        detail = error_info(error.original if isinstance(error, CallError) else error, phase)
        self.value['errors'].append(detail)
        if self.value['primary_error'] is None:
            self.value['primary_error'] = detail
        if record is not None:
            record.setdefault('errors', []).append(detail)
        self.save()


def evaluate(args, corpus, client):
    value = {'report_version': 2, 'kind': 'OPERATOR HTTP; quality requires manual scores',
             'declared_sha': args.deployed_sha, 'declared_profile': args.profile,
             'length_mode': args.length_mode, 'manual_tokens': 192, 'corpus': corpus,
             'corpus_sha256': hashlib.sha256(args.corpus.read_bytes()).hexdigest(),
             'sequences': [], 'turns': [], 'errors': [], 'primary_error': None, 'cleanup_errors': [], 'state': 'running'}
    report = Report(args.output, value)
    login_attempted = False
    phase = 'credentials'
    try:
        username, password = input('Dedicated evaluation account: '), getpass.getpass()
        phase, login_attempted = 'login', True
        actor = client.call('/api/login', {'username': username, 'password': password})['data']
        del password
        client.csrf = actor.get('csrf')
        phase = 'session'
        client.csrf = client.call('/api/session')['data']['csrf']
        for sequence in corpus['conversations']:
            entry = {'id': sequence['id'], 'web_mode': sequence['web_mode'], 'state': 'configuring'}
            value['sequences'].append(entry)
            configured, cid = False, None
            try:
                phase = 'create_conversation'
                cid = client.call('/api/conversations', {})['data']['id']
                entry['conversation_id'] = cid
                phase = 'configure_conversation'
                client.call('/api/conversations/'+cid+'/options', {'web_mode': sequence['web_mode'], 'length_mode': args.length_mode,
                    'manual_tokens': 192, 'temperature': 0, 'seed': 42, 'top_p': 1, 'top_k': 40, 'min_p': 0})
                configured, entry['state'] = True, 'configured'
            except (CallError, ValueError, KeyError) as error:
                entry['state'] = 'configuration_failed'
                report.error(error, phase, entry)
            for number, message in enumerate(sequence['turns'], 1):
                record = {'sequence': sequence['id'], 'turn': number, 'conversation_id': cid,
                          'message': message, 'scores': None, 'state': 'pending'}
                value['turns'].append(record)
                report.save()
                if not configured:
                    record.update(state='skipped_configuration', errors=entry['errors'])
                    report.save()
                    continue
                checkpoint = {'at': 0, 'text': False}
                def progress(result):
                    record['stream'] = result
                    now = time.monotonic()
                    first_text = result['timing']['request_to_first_text_seconds']
                    if (now-checkpoint['at'] >= 1 or
                            (first_text is not None and not checkpoint['text']) or
                            result['events'] and result['events'][-1]['type'] == 'done'):
                        checkpoint['at'], checkpoint['text'] = now, first_text is not None
                        report.save()
                try:
                    phase = 'stream'
                    record['stream'] = client.call('/api/conversations/'+cid+'/stream', {'message': message}, stream=True, progress=progress)
                    done = record['stream']['events'][-1]
                    record['state'] = 'measured'
                    if done.get('finish_reason') != 'stop' or done.get('task_status') not in (None, 'resolved'):
                        failed_phase = 'resolution' if done.get('finish_reason') == 'stop' else 'generation'
                        detail = {'phase': failed_phase, 'category': 'server_result', 'finish_reason': done.get('finish_reason'),
                                  'task_status': done.get('task_status')}
                        record.update(state=failed_phase+'_failed', errors=[detail])
                        value['errors'].append(detail)
                        value['primary_error'] = value['primary_error'] or detail
                except CallError as error:
                    record.update(state='stream_failed', stream=error.result)
                    report.error(error, 'stream', record)
                started = time.monotonic()
                try:
                    phase = 'history'
                    record['saved'] = client.call('/api/conversations/'+cid)['data']
                except (CallError, ValueError, KeyError) as error:
                    report.error(error, 'history', record)
                finally:
                    record['history_recovery_seconds'] = time.monotonic()-started
                    report.save()
                print(sequence['id'], number, record['state'], flush=True)
            entry['state'] = 'finished' if configured else entry['state']
    except (Exception, KeyboardInterrupt) as error:
        value['state'] = 'fatal'
        report.error(error, phase)
    finally:
        if login_attempted:
            try:
                client.call('/api/logout', {})
            except Exception as error:
                value['cleanup_errors'].append(error_info(error.original if isinstance(error, CallError) else error, 'logout'))
        value['attempted_streams'] = sum('stream' in turn for turn in value['turns'])
        value['planned_turns'] = sum(len(s['turns']) for s in corpus['conversations'])
        if value['state'] != 'fatal':
            value['state'] = 'complete_with_errors' if value['errors'] or value['cleanup_errors'] else 'complete'
        report.save()
    return value


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--url', default='https://jarvis.home')
    p.add_argument('--ca', required=True)
    p.add_argument('--output', required=True, type=Path)
    p.add_argument('--deployed-sha', required=True)
    p.add_argument('--profile', required=True, help='Operator-declared identity, no activation')
    p.add_argument('--length-mode', choices=('auto', 'manual'), default='auto')
    p.add_argument('--corpus', type=Path, default=Path(__file__).resolve().parents[1]/'evaluation/web-corpus.json')
    args = p.parse_args(argv)
    try:
        corpus = validate_corpus(json.loads(args.corpus.read_text(encoding='utf-8')))
        client = Client(args.url, args.ca)
    except (OSError, ValueError) as error:
        p.error(str(error))
    try:
        result = evaluate(args, corpus, client)
    except FileExistsError:
        p.error('Output exists; refusing to overwrite a baseline')
    return 0 if result['state'] == 'complete' else 1


if __name__ == '__main__':
    raise SystemExit(main())
