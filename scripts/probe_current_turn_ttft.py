"""Replay one synthetic recorded request via SSE to separate runtime TTFT from total time."""
import argparse
import hashlib
import json
from pathlib import Path
import time
from uuid import uuid4

from evaluate_current_turn import RecordedRuntime
from jarvis.models.base import ModelRequest, Turn
from jarvis.models.errors import ModelError


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--input', required=True, type=Path)
    parser.add_argument('--output', required=True, type=Path)
    args = parser.parse_args()
    corpus = json.loads(args.input.read_text(encoding='utf-8'))
    if corpus.get('kind') != 'REAL GGUF / CONTROLLED TOOLS / NOT DOCKER OR I7':
        raise ValueError('Sólo un corpus sintético conocido, no historial de producción.')
    source = next(t['model_requests'][0] for t in corpus['turns'] if t['model_requests'])
    provider = RecordedRuntime(corpus['profile']['id'])
    if not provider.ready():
        raise RuntimeError('Perfil no disponible; no se activa ni descarga aquí.')
    request = ModelRequest(str(uuid4()), 'synthetic TTFT replay',
        tuple(Turn(m['role'], m['content']) for m in source['messages'] if m['role'] != 'system'),
        source['max_tokens'], source.get('sampling') or {'temperature': 0, 'seed': 42, 'top_p': 1, 'top_k': 40, 'min_p': 0}, 120,
        source['purpose'], response_schema=(source.get('response_format') or {}).get('schema'))
    if provider._payload(request)['messages'] != source['messages']:
        raise ValueError('El contexto efectivo ya no coincide con el registrado.')
    started, error, finish = time.monotonic(), None, None
    try:
        for delta in provider.stream(request):
            if delta.finish_reason:
                finish = delta.finish_reason
    except ModelError as failure:
        error = failure.code
    record = {'profile': provider.profile.summary(), 'kind': 'additional synthetic SSE probe, not a corpus rerun',
              'messages_sha256': hashlib.sha256(json.dumps(source['messages'], ensure_ascii=False).encode()).hexdigest(),
              'seconds': round(time.monotonic()-started, 4), 'finish_reason': finish, 'error': error,
              'runtime_ttft_seconds': provider.requests[-1].get('runtime_ttft_seconds'),
              'provider_first_text_seconds': provider.requests[-1].get('provider_stream_first_text_seconds'),
              'prompt_tokens': provider.requests[-1].get('prompt_tokens'),
              'completion_tokens': provider.requests[-1].get('completion_tokens'),
              'truncated': provider.requests[-1].get('truncated'),
              'limitations': 'First JSON token, not first validated user-facing answer. Warm single sample; no Docker/i7.'}
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(record, ensure_ascii=False, indent=2), encoding='utf-8')
    print(json.dumps(record, ensure_ascii=True))


if __name__ == '__main__':
    main()
