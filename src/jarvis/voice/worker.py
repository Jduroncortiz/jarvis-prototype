"""CPU speech worker, private input/output; third-party logs are discarded."""
import json
import logging
from pathlib import Path
import sys
import time
import wave


def main():
    started = time.monotonic()
    if sys.platform != 'win32':
        import resource
        resource.setrlimit(resource.RLIMIT_CPU, (45, 46))
        resource.setrlimit(resource.RLIMIT_FSIZE, (8*1024*1024, 8*1024*1024))
    logging.disable(logging.CRITICAL)
    model, source, output = map(Path, sys.argv[1:])
    if source.stat().st_size > 24000:
        raise ValueError('input_limit')
    text = json.loads(source.read_text(encoding='utf-8'))['text']
    import onnxruntime as ort
    from piper.voice import PiperVoice
    from piper.config import PiperConfig
    options = ort.SessionOptions()
    options.intra_op_num_threads = options.inter_op_num_threads = 1
    options.execution_mode = ort.ExecutionMode.ORT_SEQUENTIAL
    options.log_severity_level = 4
    config = PiperConfig.from_dict(json.loads(Path(str(model)+'.json').read_text(encoding='utf-8')))
    voice = PiperVoice(ort.InferenceSession(str(model), sess_options=options,
                                           providers=['CPUExecutionProvider']), config)
    engine_load_seconds = time.monotonic()-started
    first = None
    with wave.open(str(output), 'wb') as wav:
        wav.setnchannels(1)
        wav.setsampwidth(2)
        wav.setframerate(config.sample_rate)
        for chunk in voice.synthesize(text):
            if first is None:
                first = time.monotonic()-started
            wav.writeframes(chunk.audio_int16_bytes)
    metrics = {'first_chunk_seconds': first, 'engine_load_seconds':engine_load_seconds, 'worker_seconds': time.monotonic()-started,
               'peak_rss_kib': None}
    if sys.platform != 'win32':
        metrics['peak_rss_kib'] = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    else:
        import ctypes
        from ctypes import wintypes
        class Memory(ctypes.Structure):
            _fields_=[('cb',wintypes.DWORD),('PageFaultCount',wintypes.DWORD)]+[(name,ctypes.c_size_t) for name in
                ('PeakWorkingSetSize','WorkingSetSize','QuotaPeakPagedPoolUsage','QuotaPagedPoolUsage',
                 'QuotaPeakNonPagedPoolUsage','QuotaNonPagedPoolUsage','PagefileUsage','PeakPagefileUsage')]
        memory=Memory();memory.cb=ctypes.sizeof(memory)
        kernel=ctypes.WinDLL('kernel32');kernel.GetCurrentProcess.restype=wintypes.HANDLE
        get=ctypes.WinDLL('psapi').GetProcessMemoryInfo
        get.argtypes=(wintypes.HANDLE,ctypes.POINTER(Memory),wintypes.DWORD)
        if get(kernel.GetCurrentProcess(),ctypes.byref(memory),memory.cb):metrics['peak_rss_kib']=memory.PeakWorkingSetSize//1024
    output.with_suffix('.stats.json').write_text(json.dumps(metrics), encoding='utf-8')


if __name__ == '__main__':
    main()
