"""One disposable, reaped CPU child. No downloads, shell, or text in arguments."""
import hashlib
import io
import json
import logging
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time
import wave

from jarvis.voice.base import Audio, VoiceError


MANIFEST = Path(__file__).resolve().parents[3] / 'config' / 'voice.json'
MAX_AUDIO = 8 * 1024 * 1024


def verify(directory, manifest=None, check=lambda: None):
    manifest = manifest or json.loads(MANIFEST.read_text(encoding='utf-8'))
    for artifact in manifest['files']:
        check()
        path = Path(directory) / artifact['name']
        try:
            if path.is_symlink() or path.stat().st_size != artifact['size']:
                raise VoiceError('voice_integrity')
            digest = hashlib.sha256()
            with path.open('rb') as source:
                while chunk := source.read(1024 * 1024):
                    check()
                    digest.update(chunk)
            if digest.hexdigest() != artifact['sha256']:
                raise VoiceError('voice_integrity')
        except OSError:
            raise VoiceError('voice_unavailable') from None
    return Path(directory) / manifest['files'][0]['name']


class Piper:
    def __init__(self, directory, manifest=None):
        self.directory, self.manifest = directory, manifest

    def synthesize(self, text, deadline, check, cancelled):
        started = time.monotonic()
        def budget():
            check()
            if cancelled.is_set():
                raise VoiceError('voice_cancelled', 409)
            if time.monotonic() >= deadline:
                raise VoiceError('voice_timeout', 504)
        model = verify(self.directory, manifest=self.manifest, check=budget)
        verification_seconds = time.monotonic()-started
        child = None
        temporary = None
        try:
            temporary = tempfile.TemporaryDirectory(prefix='jarvis-voice-')
            directory = Path(temporary.name)
            input_file, output = directory/'input.json', directory/'audio.wav'
            document = json.dumps({'text': text}, ensure_ascii=False)
            if len(document.encode()) > 24000:
                raise VoiceError('voice_text_limit', 413)
            input_file.write_text(document, encoding='utf-8')
            env = {k: os.environ[k] for k in ('PATH', 'SYSTEMROOT', 'WINDIR', 'PYTHONPATH') if k in os.environ}
            env.update({'OMP_NUM_THREADS': '1', 'OPENBLAS_NUM_THREADS': '1', 'PYTHONDONTWRITEBYTECODE': '1'})
            budget()
            child = subprocess.Popen([sys.executable, '-m', 'jarvis.voice.worker', str(model),
                                      str(input_file), str(output)], env=env, stdin=subprocess.DEVNULL,
                                     stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            while child.poll() is None:
                budget()
                time.sleep(.02)
            budget()
            if child.returncode != 0:
                logging.getLogger('jarvis.voice').warning('voice_child_failed exit_code=%s', child.returncode)
                raise VoiceError('voice_synthesis_failed')
            if not output.exists() or not 44 < output.stat().st_size <= MAX_AUDIO:
                raise VoiceError('voice_audio_limit')
            raw = output.read_bytes()
            with wave.open(io.BytesIO(raw)) as wav:
                duration = wav.getnframes()/wav.getframerate()
                if wav.getnchannels() != 1 or wav.getsampwidth() != 2 or not 0 < duration <= 180:
                    raise VoiceError('voice_audio_limit')
            budget()
            stats = output.with_suffix('.stats.json')
            metrics = json.loads(stats.read_text()) if stats.exists() and stats.stat().st_size < 1024 else {}
            metrics['verify_seconds'] = verification_seconds
            return Audio(raw, time.monotonic()-started, duration, metrics)
        except (OSError, ValueError, wave.Error, EOFError):
            raise VoiceError('voice_synthesis_failed') from None
        finally:
            if child is not None:
                if child.poll() is None:
                    child.kill()
                child.wait()
            if temporary is not None:
                temporary.cleanup()
