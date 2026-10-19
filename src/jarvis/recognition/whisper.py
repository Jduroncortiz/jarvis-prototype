"""Verified offline CLI, one reaped child, bounded audio and disposable files."""
import array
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
import unicodedata
import wave
from jarvis.i18n import RESPONSE_LANGUAGE

from jarvis.recognition.base import RecognitionError, Transcript

MANIFEST = Path(__file__).resolve().parents[3] / 'config' / 'recognition.json'
MAX_AUDIO_BYTES = 960128
MAX_UPLOAD_BYTES = 1300000


def audio_duration(raw):
    if not isinstance(raw, bytes) or not 44 < len(raw) <= MAX_AUDIO_BYTES:
        raise RecognitionError('recognition_audio_limit', 413)
    try:
        with wave.open(io.BytesIO(raw), 'rb') as source:
            if (source.getnchannels(), source.getsampwidth(), source.getframerate(), source.getcomptype()) != (1, 2, 16000, 'NONE'):
                raise ValueError()
            frames = source.getnframes()
            if not 1600 <= frames <= 480000:
                raise RecognitionError('recognition_duration_limit', 413)
            pcm = source.readframes(frames)
            if len(pcm) != frames*2:
                raise ValueError()
    except (wave.Error, EOFError, ValueError):
        raise RecognitionError('recognition_invalid_audio', 400) from None
    samples = array.array('h', pcm)
    if sys.byteorder != 'little':
        samples.byteswap()
    if sum(n*n for n in samples)/len(samples) < 100:
        raise RecognitionError('recognition_silence', 422)
    return frames/16000


def verified(path, size, sha256, check):
    try:
        if path.is_symlink() or path.stat().st_size != size:
            raise RecognitionError('recognition_integrity')
        digest = hashlib.sha256()
        with path.open('rb') as source:
            while chunk := source.read(1024*1024):
                check()
                digest.update(chunk)
        if digest.hexdigest() != sha256:
            raise RecognitionError('recognition_integrity')
    except OSError:
        raise RecognitionError('recognition_unavailable') from None


class Whisper:
    def __init__(self, directory, binary='/opt/whisper/whisper-cli', model='base'):
        self.directory, self.binary, self.model = Path(directory), Path(binary), model

    def verify(self, check):
        try:
            manifest = json.loads(MANIFEST.read_text(encoding='utf-8'))
            model = manifest['models'][self.model]
            audit = json.loads((self.binary.parent/'cpu-audit.json').read_text(encoding='utf-8'))
            if audit['commit'] != manifest['commit'] or audit['options'] != manifest['cmake']:
                raise RecognitionError('recognition_integrity')
            verified(self.binary, audit['binary_size'], audit['binary_sha256'], check)
            path = self.directory/model['name']
            verified(path, model['size'], model['sha256'], check)
            return path
        except (OSError, ValueError, KeyError, TypeError):
            raise RecognitionError('recognition_unavailable') from None

    def transcribe(self, raw, deadline, check, cancelled):
        started = time.monotonic()
        duration = audio_duration(raw)
        def budget():
            check()
            if cancelled.is_set():
                raise RecognitionError('recognition_cancelled', 409)
            if time.monotonic() >= deadline:
                raise RecognitionError('recognition_timeout', 504)
        model = self.verify(budget)
        verification_seconds = time.monotonic()-started
        child, peak = None, 0
        try:
            with tempfile.TemporaryDirectory(prefix='jarvis-recognition-') as temporary:
                directory = Path(temporary)
                source, output = directory/'input.wav', directory/'result'
                source.write_bytes(raw)
                env = {k: os.environ[k] for k in ('PATH','SYSTEMROOT','WINDIR','PYTHONPATH') if k in os.environ}
                env.update({'OMP_NUM_THREADS':'2','OPENBLAS_NUM_THREADS':'1','PYTHONDONTWRITEBYTECODE':'1'})
                budget()
                command = [sys.executable, '-m', 'jarvis.recognition.worker', str(self.binary),
                    '--model', str(model), '--file', str(source), '--output-file', str(output),
                    '--output-json', '--language', RESPONSE_LANGUAGE.get(), '--threads', '2', '--processors', '1',
                    '--no-gpu', '--no-prints', '--no-timestamps', '--no-fallback']
                child = subprocess.Popen(command, env=env, stdin=subprocess.DEVNULL,
                                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                try:
                    while child.poll() is None:
                        budget()
                        try:
                            status = Path(f'/proc/{child.pid}/status').read_text()
                            peak = max(peak, next(int(line.split()[1]) for line in status.splitlines() if line.startswith('VmHWM:')))
                        except (OSError, StopIteration, ValueError):
                            pass
                        time.sleep(.02)
                    budget()
                    if child.returncode:
                        logging.getLogger('jarvis.recognition').warning('recognition_child_failed exit_code=%s', child.returncode)
                        raise RecognitionError('recognition_failed')
                    result = output.with_suffix('.json')
                    if not result.exists() or result.stat().st_size > 65536:
                        raise RecognitionError('recognition_invalid_result')
                    document = json.loads(result.read_text(encoding='utf-8'))
                    segments = document.get('transcription')
                    if not isinstance(segments, list) or any(not isinstance(s, dict) or not isinstance(s.get('text'), str) for s in segments):
                        raise RecognitionError('recognition_invalid_result')
                    text = unicodedata.normalize('NFC', ' '.join(s['text'].strip() for s in segments).strip())
                    if not text or not any(c.isalpha() for c in text) or '[' in text or '<|' in text:
                        raise RecognitionError('recognition_no_speech', 422)
                    if len(text.encode('utf-8')) > 4096 or any(ord(c) < 32 and c not in '\n\t' for c in text):
                        raise RecognitionError('recognition_invalid_result')
                    budget()
                    return Transcript(text, time.monotonic()-started, duration,
                                      {'model':self.model, 'verify_seconds':verification_seconds, 'sampled_peak_rss_kib':peak or None})
                finally:
                    if child.poll() is None:
                        child.kill()
                    child.wait()  # Reap before TemporaryDirectory removes the WAV.
        except (OSError, ValueError, wave.Error, EOFError):
            raise RecognitionError('recognition_failed') from None
