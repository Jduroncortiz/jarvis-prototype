"""Fixed Spanish corpus. Optional Piper fixtures are not microphone acceptance."""
import argparse
import array
import hashlib
import io
import json
from pathlib import Path
import platform
import re
import threading
import time
import unicodedata
import wave

from jarvis.recognition.whisper import Whisper
from jarvis.voice.piper import Piper


def pcm16(raw):
    with wave.open(io.BytesIO(raw),'rb') as source:
        assert source.getnchannels()==1 and source.getsampwidth()==2
        rate=source.getframerate(); samples=array.array('h',source.readframes(source.getnframes()))
    count=int(len(samples)*16000/rate)
    result=array.array('h')
    for n in range(count):
        start=int(n*rate/16000);end=max(start+1,int((n+1)*rate/16000))
        result.append(int(sum(samples[start:end])/(end-start)))
    output=io.BytesIO()
    with wave.open(output,'wb') as target:
        target.setnchannels(1);target.setsampwidth(2);target.setframerate(16000);target.writeframes(result.tobytes())
    return output.getvalue()


def words(text):
    return re.findall(r'\w+',unicodedata.normalize('NFC',text).lower())


def distance(reference,actual):
    previous=list(range(len(actual)+1))
    for i,left in enumerate(reference,1):
        current=[i]
        for j,right in enumerate(actual,1):
            current.append(min(current[-1]+1,previous[j]+1,previous[j-1]+(left!=right)))
        previous=current
    return previous[-1]


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--models',type=Path,required=True)
    parser.add_argument('--binary',required=True)
    parser.add_argument('--audio',type=Path,required=True)
    parser.add_argument('--output',type=Path,required=True)
    parser.add_argument('--model',choices=('base','small','both'),default='base')
    parser.add_argument('--prepare-with-piper',type=Path)
    parser.add_argument('--source',choices=('operator','piper-synthetic'),default='operator')
    args=parser.parse_args()
    corpus=json.loads((Path(__file__).resolve().parents[1]/'config/recognition-cases.json').read_text(encoding='utf-8'))
    args.audio.mkdir(parents=True,exist_ok=True)
    preparation=[]
    if args.prepare_with_piper:
        piper=Piper(args.prepare_with_piper)
        for case in corpus['cases']:
            path=args.audio/(case['id']+'.wav')
            if path.exists():
                raise ValueError('No se sobrescribe una grabación existente; usar otro directorio.')
            result=piper.synthesize(case['text'],time.monotonic()+60,lambda:None,threading.Event())
            path.write_bytes(pcm16(result.content))
            preparation.append({'case':case['id'],'tts_seconds':result.synthesis_seconds,'audio_seconds':result.duration_seconds})
    results=[]
    for model in ('base','small') if args.model=='both' else (args.model,):
        provider=Whisper(args.models,args.binary,model)
        for case in corpus['cases']:
            raw=(args.audio/(case['id']+'.wav')).read_bytes()
            row={'case':case['id'],'model':model,'audio_sha256':hashlib.sha256(raw).hexdigest(),'reference':case['text']}
            started=time.monotonic()
            try:
                result=provider.transcribe(raw,time.monotonic()+60,lambda:None,threading.Event())
                row.update(text=result.text,transcription_seconds=result.seconds,audio_seconds=result.audio_seconds,
                           real_time_factor=result.seconds/result.audio_seconds,metrics=result.metrics,
                           word_errors=distance(words(case['text']),words(result.text)),reference_words=len(words(case['text'])),
                           exact_words=words(case['text'])==words(result.text))
            except Exception as error:
                row.update(error=getattr(error,'code',type(error).__name__),elapsed_seconds=time.monotonic()-started,
                           metrics=getattr(error,'metrics',{}))
            results.append(row)
            print(json.dumps({k:row[k] for k in ('case','model','transcription_seconds','error') if k in row}),flush=True)
    report={'machine':platform.platform(),'processor':platform.processor(),'corpus':corpus,
            'source':'Piper synthetic' if preparation or args.source=='piper-synthetic' else 'operator supplied corpus recordings',
            'preparation':preparation,'results':results,'physical_i7':'pending','human_accuracy':'not_accepted'}
    args.output.parent.mkdir(parents=True,exist_ok=True)
    args.output.write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    if any('error' in row for row in results):
        raise SystemExit(1)


if __name__=='__main__':
    main()
