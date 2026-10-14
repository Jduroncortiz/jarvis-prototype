"""Reproducible local Spanish samples, no cloud synthesis or implicit downloads."""
import argparse
import hashlib
import json
from pathlib import Path
import threading
import time
import wave
import sys

from jarvis.voice.piper import Piper
from jarvis.voice.service import PREVIEW, spoken


TEXTS = {
    'manana': 'Mañana hará frío',
    'ano': 'El año próximo',
    'minima': 'mínima de siete grados',
    'negation': 'No se ha confirmado lluvia',
    'weather': PREVIEW,
    'uncertainty': 'No puedo confirmar que vaya a llover. La previsi\u00f3n no es una observaci\u00f3n. '
                   'La m\u00ednima es de menos 2,5 grados Celsius; probabilidad del 35 por ciento. '
                   'El viento alcanza 18 kil\u00f3metros por hora. La fecha es el 15 de octubre de 2026.',
    'long': ('Esta es una muestra larga en espa\u00f1ol. No se han verificado todos los datos. '
             'La temperatura es de 17,5 grados Celsius. Conservamos las negaciones y la incertidumbre.\n') * 12,
}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--engine', choices=('piper', 'kokoro'), required=True)
    parser.add_argument('--directory', required=True)
    parser.add_argument('--output', required=True)
    args = parser.parse_args()
    target, directory = Path(args.output), Path(args.directory)
    target.mkdir(parents=True, exist_ok=True)
    kokoro = None
    started = time.monotonic()
    if args.engine == 'kokoro':
        # This candidate exists only in the comparison environment, not Jarvis.
        from kokoro_onnx import Kokoro
        import onnxruntime as ort
        from jarvis.voice.piper import verify
        verify(directory, json.loads((Path(__file__).resolve().parents[1]/'config/voice-comparison.json').read_text()))
        options = ort.SessionOptions()
        options.intra_op_num_threads = options.inter_op_num_threads = 1
        options.execution_mode = ort.ExecutionMode.ORT_SEQUENTIAL
        session = ort.InferenceSession(str(directory/'kokoro-v1.0.int8.onnx'), sess_options=options,
                                       providers=['CPUExecutionProvider'])
        kokoro = Kokoro.from_session(session, str(directory/'voices-v1.0.bin'))
    loading = time.monotonic()-started
    for name, text in TEXTS.items():
        start = time.monotonic()
        output = target/f'{args.engine}-{name}.wav'
        if kokoro is None:
            audio = Piper(directory).synthesize(spoken(text), start+60, lambda: None, threading.Event())
            output.write_bytes(audio.content)
            metrics = {'seconds': audio.synthesis_seconds, 'duration_seconds': audio.duration_seconds, **audio.metrics}
        else:
            import numpy as np
            chunks = []
            for line in text.splitlines():
                data, rate = kokoro.create(line, voice='ef_dora', speed=1.0, lang='es')
                chunks.append(data)
            data = np.concatenate(chunks)
            with wave.open(str(output), 'wb') as wav:
                wav.setnchannels(1); wav.setsampwidth(2); wav.setframerate(rate)
                wav.writeframes((np.clip(data, -1, 1)*32767).astype('<i2').tobytes())
            import resource
            metrics = {'seconds': time.monotonic()-start, 'duration_seconds': len(data)/rate,
                       'loading_seconds': loading, 'peak_rss_kib': resource.getrusage(resource.RUSAGE_SELF).ru_maxrss}
        record = {'engine': args.engine, 'case': name, 'text_sha256': hashlib.sha256(text.encode()).hexdigest(),
                  'wav_sha256': hashlib.sha256(output.read_bytes()).hexdigest(), 'metrics': metrics,
                  'machine': 'must_record_operator_hardware', 'acceptance': 'not_evaluated'}
        output.with_suffix('.json').write_text(json.dumps(record, indent=2), encoding='utf-8')
        print(json.dumps(record), flush=True)


if __name__ == '__main__':
    main()
