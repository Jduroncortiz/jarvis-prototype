import json
from pathlib import Path
import sys
import time

mode = sys.argv[1]
if mode == 'slow':
    time.sleep(30)
if mode == 'fail':
    raise SystemExit(3)
output = Path(sys.argv[sys.argv.index('--output-file')+1]).with_suffix('.json')
output.write_text(json.dumps({'transcription':[{'text':'Mañana hará frío. El año próximo no.'}]},ensure_ascii=False),encoding='utf-8')
