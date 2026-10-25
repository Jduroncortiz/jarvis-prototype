"""Measure one explicitly supplied WAV, no transcript/log/audio retention."""
import argparse
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import platform
import threading
import time

from jarvis.recognition.whisper import Whisper


def oom_events():
    # Shared cgroup counters, NOT attribution to this PID. Never needs Docker.
    try:
        return {key:int(value) for key,value in (line.split() for line in
                Path('/sys/fs/cgroup/memory.events').read_text().splitlines()) if key in ('oom','oom_kill','oom_group_kill')}
    except (OSError, ValueError):
        return None


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--models',type=Path,required=True)
    parser.add_argument('--binary',required=True)
    parser.add_argument('--audio',type=Path,required=True)
    parser.add_argument('--model',choices=('base','small','both'),default='base')
    parser.add_argument('--output',type=Path,required=True)
    args=parser.parse_args()
    if args.output.exists(): raise ValueError('Output already exists; keep previous evidence.')
    raw=args.audio.read_bytes()
    report={'when':datetime.now(timezone.utc).isoformat(),'machine':platform.platform(),
            'audio_sha256':hashlib.sha256(raw).hexdigest(),'results':[],
            'causality':'signal alone does not diagnose OOM/CPU; cgroup counters are shared',
            'physical_i7':'operator must identify the machine; no acceptance inferred'}
    for model in ('base','small') if args.model=='both' else (args.model,):
        started=time.monotonic()
        row={'model':model,'oom_before':oom_events()}
        try:
            result=Whisper(args.models,args.binary,model).transcribe(raw,started+60,lambda:None,threading.Event())
            row.update(outcome='transcribed',metrics=result.metrics,audio_seconds=result.audio_seconds)
        except Exception as error:
            row.update(outcome=getattr(error,'code',type(error).__name__),metrics=getattr(error,'metrics',{}))
        row.update(total_seconds=round(time.monotonic()-started,4),oom_after=oom_events())
        report['results'].append(row)
        args.output.parent.mkdir(parents=True,exist_ok=True)
        args.output.write_text(json.dumps(report,indent=2)+'\n',encoding='utf-8')
        print(json.dumps(row),flush=True)
    if any(r['outcome']!='transcribed' for r in report['results']): raise SystemExit(1)


if __name__=='__main__': main()
