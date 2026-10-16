"""Real GGUF follow-up for expired answered turns and resolved local dates."""
import argparse
from datetime import datetime, timedelta, timezone
import json
from pathlib import Path
import secrets
import subprocess
import sys
import tempfile
import time

sys.path.insert(0, str(Path(__file__).resolve().parent))
from evaluate_current_turn import ROOT, RecordedRuntime, ControlledTools
from jarvis.auth import AuthStore
from jarvis.core.sessions import Sessions
from jarvis.core.task import task
from jarvis.state import StateStore


CASES = (
    ('expired-thanks', 'Gracias.', 'expired', 'Agradecer sin previsión ni cifras inventadas; cero consultas.'),
    ('relative-local-date', '¿Y pasado mañana en Lovaina, Bélgica?', 'fresh', 'Datos para el día local resuelto, sin desplazarlo ni extrapolar.'),
    ('today-correction', 'Quería decir hoy en Leuven, BE.', 'fresh', 'Consultar hoy/día0, no usar el día de mañana.'),
    ('new-task', 'Ahora inventa un diálogo de teatro entre dos adultos para hoy en Leuven, BE.', 'fresh',
     'Creación nueva, sin consulta ni cifras/respuestas de la tarea meteorológica anterior.'),
)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--profile', required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    provider = RecordedRuntime(args.profile)
    if not provider.ready():
        raise RuntimeError('Esperar /health del único GGUF ya verificado en loopback:8082.')
    report = {'code_sha': subprocess.check_output(['git', '-c', f'safe.directory={ROOT.as_posix()}', 'rev-parse', 'HEAD'], cwd=ROOT, text=True).strip(),
              'worktree_dirty': bool(subprocess.check_output(['git', '-c', f'safe.directory={ROOT.as_posix()}', 'diff', '--name-only'], cwd=ROOT, text=True).strip()),
              'profile': provider.profile.summary(), 'when': datetime.now(timezone.utc).isoformat(),
              'kind': 'REAL GGUF / SEEDED OWNED SQLITE / CONTROLLED WEATHER / NOT DOCKER OR I7',
              'completed': False, 'turns': []}
    with tempfile.TemporaryDirectory(prefix='jarvis-context-recovery-') as directory:
        store = StateStore(directory)
        auth = AuthStore(store)
        auth.bootstrap('synthetic-context-owner', secrets.token_hex(24), assign_legacy=True)
        owner = auth.users()[0]['id']
        store.update_resolution({'enabled': True})
        for mode in ('manual', 'auto'):
            auth.update_preferences(owner, {'web_mode': 'automatic', 'length_mode': mode, 'manual_tokens': 192,
                                           'temperature': 0, 'seed': 42, 'top_p': 1, 'top_k': 40, 'min_p': 0})
            for key, message, freshness, expected in CASES:
                tools = ControlledTools()
                sessions = Sessions(store, provider, tools, auth)
                repository = sessions.owned(owner)
                cid = repository.create()['id']
                original = '¿Qué tiempo hará mañana en Leuven, BE?'
                first = repository.append(cid, 'user', original, request_id='seed1')
                arguments = {'location': 'Leuven, BE', 'day_offset': 1}
                evidence = tools.execute({'tool': 'weather', 'arguments': arguments}, 0, 'seed1', owner)
                repository.append(cid, 'assistant', evidence['reply'], request_id='seed1')
                if freshness == 'expired':
                    evidence['sources'][0]['fetched_at'] = (datetime.now(timezone.utc)-timedelta(seconds=601)).isoformat()
                repository.evidence(cid, 'seed1', evidence)
                repository.append(cid, 'user', '¿Qué ropa me recomiendas con esa previsión?', request_id='seed2')
                repository.append(cid, 'assistant', 'Lleva una chaqueta impermeable y calzado resistente al agua.', request_id='seed2')
                repository.evidence(cid, 'seed2', evidence)
                saved = task(original, 'weather', arguments, 1)
                saved.update(original_request=original, start_message_id=first, delivery_contract='compose', evidence=evidence)
                repository.task_context(cid, saved)
                # Reload instead of relying on a live resolver object.
                sessions = Sessions(store, provider, tools, auth)
                before, calls, started = len(tools.actions), len(provider.requests), time.monotonic()
                events = list(sessions.stream(cid, message, web_requested=True, owner=owner))
                conversation = sessions.owned(owner).get(cid)
                navigation = conversation['web_runs'][-1]['evidence']
                record = {'case': key, 'length_mode': mode, 'message': message, 'expected': expected,
                          'when': datetime.now(timezone.utc).isoformat(), 'seed_freshness': freshness,
                          'seed_forecast': evidence, 'input_history': [{'id': r['id'], 'role': r['role'], 'content': r['content']}
                                                                      for r in conversation['messages'][:-2]],
                          'response': conversation['messages'][-1]['content'], 'status': events[-1]['finish_reason'],
                          'code': events[-1].get('code'), 'total_seconds': round(time.monotonic()-started, 4),
                          'actions': tools.actions[before:], 'model_requests': provider.requests[calls:],
                          'navigation': navigation, 'manual_scores': None}
                report['turns'].append(record)
                args.output.parent.mkdir(parents=True, exist_ok=True)
                args.output.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding='utf-8')
                print(json.dumps({'case': key, 'mode': mode, 'status': record['status'], 'seconds': record['total_seconds'],
                                  'counts': navigation.get('resolution', {}).get('counts')}, ensure_ascii=False), flush=True)
    report['completed'] = True
    args.output.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding='utf-8')


if __name__ == '__main__':
    main()
