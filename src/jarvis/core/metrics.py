"""Content-free summaries of existing, owner-private measurements (seconds)."""


def turn_metrics(evidence, wall_seconds, first_text_seconds, outcome):
    resolution = evidence.get('resolution', {})
    protocol = resolution.get('inference_usage', [])
    generation = evidence.get('generation', {}).get('attempts', [])
    results = [x for x in resolution.get('trace', []) if x.get('kind') == 'result']
    phases = {name: round(sum(x.get('seconds', 0) for x in protocol if x.get('phase') == name), 4)
              for name in ('context', 'plan', 'revise', 'evaluate')}
    return {'version': 1, 'clock': 'monotonic', 'wall_seconds': round(wall_seconds, 4),
            'first_text_seconds': first_text_seconds, 'outcome': outcome,
            'protocol_seconds': phases, 'protocol_calls': len(protocol), 'generation_calls': len(generation),
            'tokens': {key: sum(x[key] for x in protocol+generation)
                       if protocol+generation and all(type(x.get(key)) is int for x in protocol+generation) else None
                       for key in ('prompt_tokens', 'completion_tokens')},
            'truncated_calls': sum(x.get('truncated', x.get('finish_reason') == 'length') is True for x in protocol+generation),
            'revisions': sum(x.get('kind') == 'revision' for x in resolution.get('trace', [])),
            'reused_results': sum(bool(x.get('reused')) for x in results),
            'tools': [x.get('timing', {}) for x in results],
            'overlap': 'Tool/voice wall time includes overlapping workers; do not sum with wall_seconds.',
            'voice': {'source': 'owner browser diagnostic: voice_cycle / speech_queue; separate monotonic clock',
                      'vad_stt_tts_audio': None}}
