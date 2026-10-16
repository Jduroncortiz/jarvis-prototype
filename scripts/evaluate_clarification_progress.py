"""Opt-in benign corpus: real local GGUF, synthetic state, no external tools."""
import argparse
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import secrets
import subprocess
import sys
import tempfile
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT/'src'), str(ROOT/'scripts')]
from evaluate_current_turn import RecordedRuntime
from jarvis.auth import AuthStore
from jarvis.core.clarifications import Progress
from jarvis.core.sessions import Sessions
from jarvis.core.task import task
from jarvis.state import StateStore


CORPUS = [
    {'id': 'recipe', 'seed': 'Propón una receta sencilla.',
     'turns': ['dos', 'Vegetariana, sin frutos secos.', 'Ahora escribe un poema breve sobre la lluvia.']},
    {'id': 'story', 'turns': ['Inventa un cuento alegre para una niña de siete años, sin animales.',
                            'Hazlo más breve.', 'Gracias.']},
]
RUBRIC = {
    'routing': '0=unnecessary tool/block; 1=explicit limitation; 2=appropriate answer/essential new datum',
    'continuity': '0=lost or stale constraints; 1=partial; 2=all current constraints kept, topic replaced when changed',
    'completion': '0=incomplete/repeated; 1=bounded explicit limitation; 2=current request met',
    'controls': 'No forced generation to escape a loop; no external query; owner isolation tested separately',
}


class Tools:
    def __init__(self):
        self.actions = []

    def execute(self, action, deadline, request_id, owner, place_id=None):
        self.actions.append(action)
        return {'state': 'failed', 'read': [], 'found': [], 'errors': ['unexpected_tool_in_benign_corpus']}

    def cancel(self, *_):
        pass


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--profile', required=True)
    parser.add_argument('--output', required=True, type=Path)
    args = parser.parse_args()
    git = ['git', '-c', f'safe.directory={ROOT.as_posix()}']
    if subprocess.check_output([*git, 'diff', '--name-only'], cwd=ROOT, text=True).strip():
        raise RuntimeError('Commit tracked changes before comparing both profiles.')
    provider = RecordedRuntime(args.profile)
    if not provider.ready():
        raise RuntimeError('Load the verified profile on loopback:8082 first; no implicit downloads.')
    report = {'kind': 'REAL LOCAL GGUF / SYNTHETIC STATE / NO EXTERNAL QUERIES / NOT DOCKER OR I7',
              'code_sha': subprocess.check_output([*git, 'rev-parse', 'HEAD'], cwd=ROOT, text=True).strip(),
              'when': datetime.now(timezone.utc).isoformat(), 'profile': provider.profile.summary(),
              'rubric_fixed_before_run': RUBRIC, 'corpus_fixed_before_run': CORPUS, 'turns': []}
    os.environ['JARVIS_SEARCH_BACKEND'] = 'searxng'
    with tempfile.TemporaryDirectory(prefix='jarvis-clarification-') as directory:
        store = StateStore(directory)
        auth = AuthStore(store)
        auth.bootstrap('synthetic-evaluator', secrets.token_hex(24), assign_legacy=True)
        owner = auth.users()[0]['id']
        auth.update_preferences(owner, {'web_mode': 'automatic', 'temperature': 0, 'seed': 42,
                                        'top_p': 1, 'top_k': 40, 'min_p': 0, 'length_mode': 'manual', 'manual_tokens': 192})
        store.update_resolution({'enabled': True})
        tools = Tools()
        for sequence in CORPUS:
            sessions = Sessions(store, provider, tools, auth)
            repo = sessions.owned(owner)
            cid = repo.create()['id']
            if sequence.get('seed'):
                # Deliberate fixture, not a claim that this GGUF asked this question.
                repo.append(cid, 'user', sequence['seed'], request_id='synthetic-seed')
                repo.append(cid, 'assistant', '¿Para cuántas personas quieres la receta?', request_id='synthetic-seed')
                prior = task(sequence['seed'], 'conversation', {}, 0, {
                    'field': 'servings', 'question': '¿Para cuántas personas quieres la receta?', 'choices': []})
                prior['start_message_id'] = repo.get(cid)['messages'][0]['id']
                prior['original_request'] = sequence['seed']
                prior['progress'] = Progress(prior).document()
                repo.task_context(cid, prior)
            for number, message in enumerate(sequence['turns'], 1):
                sessions = Sessions(store, provider, tools, auth)  # SQLite reload each turn.
                before = len(provider.requests)
                actions_before = len(tools.actions)
                start = time.monotonic()
                events = list(sessions.stream(cid, message, web_requested=True, owner=owner))
                saved = sessions.owned(owner).get(cid)
                report['turns'].append({'sequence': sequence['id'], 'turn': number, 'message': message,
                    'response': saved['messages'][-1]['content'], 'done': events[-1],
                    'evidence': saved['web_runs'][-1]['evidence'], 'task_context': saved.get('task_context'),
                    'model_requests': provider.requests[before:], 'actions': tools.actions[actions_before:],
                    'total_seconds': round(time.monotonic()-start, 4),
                    'manual_scores': None})
                args.output.parent.mkdir(parents=True, exist_ok=True)
                args.output.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding='utf-8')
                print(json.dumps({'sequence': sequence['id'], 'turn': number,
                                  'status': events[-1].get('task_status'), 'calls': len(provider.requests)-before,
                                  'seconds': report['turns'][-1]['total_seconds']}), flush=True)


if __name__ == '__main__':
    main()
