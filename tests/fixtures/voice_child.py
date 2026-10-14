"""Synthetic subprocess only, never a real speech model."""
from pathlib import Path
import sys
import time
import wave

mode, source, output = sys.argv[1:]
if mode == 'slow':
    time.sleep(10)
if mode == 'fail':
    raise SystemExit(7)
with wave.open(output, 'wb') as wav:
    wav.setnchannels(1)
    wav.setsampwidth(2)
    wav.setframerate(22050)
    wav.writeframes(b'\0\0'*2205)
