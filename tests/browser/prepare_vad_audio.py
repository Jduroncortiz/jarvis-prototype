"""Pad only our public synthetic Piper sample; never microphone/private audio."""
import argparse
import array
import io
from pathlib import Path
import random
import sys
import wave
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'scripts'))
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'src'))
from evaluate_recognition import pcm16

parser=argparse.ArgumentParser()
parser.add_argument('--output',type=Path,required=True)
parser.add_argument('--noise',action='store_true')
parser.add_argument('--silence',action='store_true')
parser.add_argument('--language',choices=('es','en'),default='es')
args=parser.parse_args()
source=Path(__file__).resolve().parents[2]/('docs/language-evidence/'+args.language+'.wav')
if args.silence:
    data=b'\0\0'*16000*6
elif args.noise:
    rng=random.Random(42)
    samples=array.array('h',(rng.randint(-1500,1500) for _ in range(16000*10)))
    data=samples.tobytes()
else:
    raw=pcm16(source.read_bytes())
    with wave.open(io.BytesIO(raw),'rb') as wav:
        data=b'\0\0'*8000+wav.readframes(wav.getnframes())+b'\0\0'*32000
args.output.parent.mkdir(parents=True,exist_ok=True)
with wave.open(str(args.output),'wb') as wav:
    wav.setnchannels(1);wav.setsampwidth(2);wav.setframerate(16000);wav.writeframes(data)
