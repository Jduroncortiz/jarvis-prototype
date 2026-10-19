"""Generate public ES/EN VAD words with the pinned local Piper, not user audio."""
import argparse
import hashlib
import io
import json
import os
from pathlib import Path
import sys
import threading
import time
import wave

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/'src'));sys.path.insert(0,str(ROOT/'scripts'))
os.environ['PYTHONPATH']=str(ROOT/'src')
from jarvis.voice.piper import Piper
from evaluate_recognition import pcm16

def frames(raw):
    with wave.open(io.BytesIO(pcm16(raw)),'rb') as wav:return wav.readframes(wav.getnframes())

def main():
    parser=argparse.ArgumentParser();parser.add_argument('--voices',type=Path,required=True);parser.add_argument('--output',type=Path,required=True);args=parser.parse_args()
    if not args.output.resolve().is_relative_to(ROOT/'.validation'):raise ValueError('QA output must be inside .validation')
    args.output.mkdir(parents=True,exist_ok=True);results=[]
    for language,words in [('es',{'yes':['Sí.'],'no':['No.'],'pause':['Quiero una respuesta breve','sobre el mar.']}),('en',{'yes':['Yes.'],'no':['No.'],'pause':['I would like a short answer','about the sea.']})]:
        manifest=json.loads((ROOT/'config'/('voice-en.json' if language=='en' else 'voice.json')).read_text(encoding='utf-8'))
        provider=Piper(args.voices,manifest)
        for name,parts in words.items():
            generated=[provider.synthesize(text,time.monotonic()+60,lambda:None,threading.Event()) for text in parts]
            raw=(b'\0\0'*9600).join(frames(audio.content) for audio in generated)
            path=args.output/f'{language}-{name}.wav'
            with wave.open(str(path),'wb') as wav:
                wav.setnchannels(1);wav.setsampwidth(2);wav.setframerate(16000);wav.writeframes(b'\0\0'*8000+raw+b'\0\0'*40000)
            results.append({'file':path.name,'sha256':hashlib.sha256(path.read_bytes()).hexdigest(),'language':language,'text':parts,'tts':[audio.metrics for audio in generated]})
    (args.output/'manifest.json').write_text(json.dumps(results,ensure_ascii=False,indent=2),encoding='utf-8')
    print('6 public Piper references generated, ES/EN words and within-sentence 600ms pauses.')

if __name__=='__main__':main()
