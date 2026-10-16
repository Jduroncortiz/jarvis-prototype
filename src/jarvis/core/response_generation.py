"""Bounded content generation; no routing inference and no renewed deadline."""
from dataclasses import replace
import re
import time
import unicodedata

from jarvis.models.base import Turn
from jarvis.models.errors import ModelError

CONTINUE = 'Continúa exactamente desde el corte sin repetir contenido. Conserva las instrucciones del usuario y no inventes un cierre.'
MAX_CONTINUATIONS = 2


def output_target(message, options, capabilities):
    ceiling = min(options.get('output_limit', 1536), capabilities.max_output_tokens)
    if options['length_mode'] == 'manual':
        return min(options['manual_tokens'], ceiling)
    # Structural extent, not topic classification; no extra model invocation.
    text = unicodedata.normalize('NFC', message).lower()
    extent = re.search(r'\b(\d{1,4})\s+(palabras|words|párrafos|paragraphs|versos|líneas|lines)\b', text)
    desired = 768
    if extent:
        count, unit = int(extent[1]), extent[2]
        desired = max(128, count * (2 if unit in ('palabras', 'words') else 64))
    elif re.search(r'\b(breve|brevemente|conciso|brief|short)\b', text):
        desired = 256
    elif re.search(r'\b(detallad[oa]|extens[oa]|desarrolla|detailed|in depth)\b', text):
        desired = 1536
    return min(desired, ceiling)


def aggregate_usage(attempts):
    return {key: sum(a[key] for a in attempts) if attempts and all(type(a.get(key)) is int for a in attempts) else None
            for key in ('prompt_tokens', 'completion_tokens')}


def novel_suffix(previous, candidate):
    if not candidate.strip() or candidate.strip() in previous:
        return ''
    for size in range(min(len(previous), len(candidate)), 0, -1):
        if previous.endswith(candidate[:size]):
            return candidate[size:]
    return candidate


def content_stream(provider, request, *, automatic, deadline, check, reserve, attempts, take_continuation):
    aggregate_limit = request.max_tokens
    current = replace(request, max_tokens=min(aggregate_limit, 512) if automatic else aggregate_limit)
    text, consumed, continuation_stop = '', 0, None
    for index in range(MAX_CONTINUATIONS + 1):
        check()
        current = replace(current, timeout=deadline-time.monotonic())
        entry = {'phase': 'generation' if index == 0 else 'continuation', 'index': index,
                 'max_tokens': current.max_tokens, 'timeout_seconds': round(current.timeout, 4),
                 'prompt_tokens': None, 'completion_tokens': None, 'finish_reason': None}
        attempts.append(entry)
        started, reason, candidate = time.monotonic(), None, ''
        stream = None
        yield {'type': 'generation', 'phase': entry['phase'], 'index': index}
        try:
            stream = provider.stream(current)
            for delta in stream:
                check()
                if delta.text:
                    candidate = unicodedata.normalize('NFC', candidate + delta.text)
                    if len((text+candidate).encode('utf-8')) > 16384:
                        raise ModelError('Respuesta supera 16 KiB; texto parcial conservado.')
                    if index == 0:
                        yield {'type': 'delta', 'text': delta.text}
                if delta.finish_reason:
                    reason = delta.finish_reason
                    entry.update(finish_reason=reason, prompt_tokens=delta.prompt_tokens,
                                 completion_tokens=delta.completion_tokens)
            if reason not in ('stop', 'length'):
                raise ModelError('El proveedor no envió una finalización válida.')
        except (ModelError, InterruptedError) as error:
            entry['finish_reason'] = getattr(error, 'code', 'cancelled' if isinstance(error, InterruptedError) else 'error')
            if index and candidate:
                suffix = novel_suffix(text, candidate)
                if suffix:
                    yield {'type': 'delta', 'text': suffix}
            raise
        finally:
            entry['seconds'] = round(time.monotonic()-started, 4)
            if stream is not None:
                stream.close()
        if index:
            suffix = novel_suffix(text, candidate)
            if not suffix.strip():
                reason, continuation_stop = 'length', 'no_progress'
                break
            text = unicodedata.normalize('NFC', text+suffix)
            yield {'type': 'delta', 'text': suffix}
        else:
            text = candidate
        if not automatic or reason != 'length' or not text.strip():
            break
        if type(entry['completion_tokens']) is not int or entry['completion_tokens'] < 1:
            continuation_stop = 'usage_unknown'
            break
        consumed += entry['completion_tokens']
        if consumed >= aggregate_limit:
            continuation_stop = 'aggregate_tokens'
            break
        if index == MAX_CONTINUATIONS:
            continuation_stop = 'continuation_limit'
            break
        check()
        turns = request.turns + (Turn('assistant', text), Turn('user', CONTINUE))
        tokens = provider.count_tokens(turns, request.request_id, deadline)
        available = provider.capabilities.context_tokens - tokens - reserve
        if available < 1:
            continuation_stop = 'context_limit'
            break
        if not take_continuation():
            continuation_stop = 'inference_quota'
            break
        current = replace(request, message=CONTINUE, turns=turns,
                          max_tokens=min(512, aggregate_limit-consumed, available))
    yield {'type': 'generation_done', 'finish_reason': reason, 'usage': aggregate_usage(attempts),
           'continuation_stop': continuation_stop, 'attempts': attempts}
