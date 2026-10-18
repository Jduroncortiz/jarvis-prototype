"""Opt-in local bilingual probe. Synthetic data only; never production state."""
import argparse
import json
from pathlib import Path
import platform
import secrets
import socket
import subprocess
import tempfile
import threading
import time

from jarvis.auth import AuthStore
from jarvis.core.sessions import Sessions
from jarvis.i18n import using
from jarvis.models.profiles import load_profile, verify_artifact
from jarvis.state import StateStore
from jarvis.voice.piper import Piper
from jarvis.voice.service import spoken
from jarvis.recognition.whisper import Whisper
from evaluate_current_turn import RecordedRuntime
from evaluate_recognition import pcm16

ROOT = Path(__file__).resolve().parents[1]
CASES = [('es','Escribe dos frases sobre la Luna.'),
         ('en','Write two sentences about the Moon.'),
         ('en','Responde en español: escribe dos frases sobre la Luna.'),
         ('es','Respond in English: write two sentences about the Moon.')]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--profile')
    parser.add_argument('--models', type=Path)
    parser.add_argument('--llama-binary', type=Path)
    parser.add_argument('--voices', type=Path)
    parser.add_argument('--recognition-models', type=Path)
    parser.add_argument('--whisper-binary')
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)
    report = {'kind':'REAL LOCAL / SYNTHETIC INPUT / NOT DOCKER OR I7',
              'platform':platform.platform(), 'cpu':platform.processor(),
              'code_sha':subprocess.check_output(['git','-c','safe.directory=*','rev-parse','HEAD'],text=True).strip(),
              'worktree_dirty':bool(subprocess.check_output(['git','-c','safe.directory=*','status','--porcelain'],text=True).strip()),
              'rubric':['effective language','explicit instruction precedence','negations and numbers preserved'],
              'acceptance':'manual evaluation required; no universal language guarantee', 'generation':[], 'speech':[]}
    def save():
        (args.output/'results.json').write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    child = None
    try:
        if args.profile:
            if not args.models or not args.llama_binary:
                parser.error('--profile requires --models and --llama-binary')
            profile = load_profile(args.profile)
            model = args.models/profile.model_file
            verify_artifact(model,profile.model_bytes,profile.model_sha256)
            with socket.socket() as probe:
                probe.bind(('127.0.0.1',8082))
            command = profile.runtime_command(model)
            command[0] = str(args.llama_binary)
            with (args.output/'runtime.log').open('wb') as log:
                child = subprocess.Popen(command,stdin=subprocess.DEVNULL,stdout=log,stderr=log)
                provider = RecordedRuntime(args.profile)
                started = time.monotonic()
                while not provider.ready():
                    if child.poll() is not None or time.monotonic()-started > 120:
                        raise RuntimeError('Local runtime did not become ready')
                    time.sleep(.2)
                with tempfile.TemporaryDirectory(prefix='jarvis-languages-') as directory:
                    store = StateStore(directory)
                    auth = AuthStore(store)
                    auth.bootstrap('synthetic-es',secrets.token_urlsafe(32))
                    auth.create_user('synthetic-en',secrets.token_urlsafe(32))
                    owners = {u['username'][-2:]:u['id'] for u in auth.users()}
                    auth.languages(owners['en'],{'ui':'en','response':'en'})
                    sessions = Sessions(store,provider,auth=auth)
                    for locale,message in CASES:
                        owner = owners[locale]
                        cid = sessions.owned(owner).create()['id']
                        before,started = len(provider.requests),time.monotonic()
                        events = list(sessions.stream(cid,message,owner=owner))
                        saved = sessions.owned(owner).get(cid)
                        report['generation'].append({'preference':locale,'input':message,
                            'response':saved['messages'][-1]['content'],'final':events[-1],
                            'seconds':time.monotonic()-started,'effective_inputs':provider.requests[before:],
                            'response_language':saved['web_runs'][-1]['evidence'].get('response_language')})
                        save()
        if args.voices:
            texts = {'es':'El año próximo no hará frío. Mínima de siete grados, no diecisiete.',
                     'en':'Tomorrow will be cold. A minimum of seven degrees, not seventeen.'}
            for locale,text in texts.items():
                manifest = json.loads((ROOT/'config'/'voice-en.json').read_text()) if locale == 'en' else None
                with using(locale):
                    audio = Piper(args.voices,manifest).synthesize(spoken(text,locale),time.monotonic()+60,lambda:None,threading.Event())
                    (args.output/f'{locale}.wav').write_bytes(audio.content)
                    record = {'language':locale,'reference':text,'tts_seconds':audio.synthesis_seconds,
                              'duration_seconds':audio.duration_seconds,'tts_metrics':audio.metrics}
                    if args.recognition_models and args.whisper_binary:
                        try:
                            transcript = Whisper(args.recognition_models,args.whisper_binary).transcribe(
                                pcm16(audio.content),time.monotonic()+60,lambda:None,threading.Event())
                            record.update(transcript=transcript.text,stt_seconds=transcript.seconds,stt_metrics=transcript.metrics)
                        except Exception as error:
                            record.update(stt_error=getattr(error,'code',type(error).__name__))
                    report['speech'].append(record)
                    save()
    finally:
        if child is not None:
            if child.poll() is None:
                child.terminate()
            try:
                child.wait(timeout=5)
            except subprocess.TimeoutExpired:
                child.kill()
                child.wait()
        save()


if __name__ == '__main__':
    main()
