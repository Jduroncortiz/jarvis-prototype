"""Fail closed on unknown/ineffective CPU switches in the pinned source."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import shlex
import subprocess


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--source',type=Path,default=Path('/source'))
    parser.add_argument('--build',type=Path,default=Path('/build'))
    args = parser.parse_args()
    manifest = json.loads((Path(__file__).resolve().parents[1]/'config/recognition.json').read_text(encoding='utf-8'))
    commit = subprocess.check_output(['git','-C',str(args.source),'rev-parse','HEAD'],text=True).strip()
    if commit != manifest['commit']:
        raise ValueError('Revisión del motor distinta.')
    env = {k:v for k,v in os.environ.items() if k not in ('CFLAGS','CXXFLAGS','CPPFLAGS','LDFLAGS')}
    cmake = os.getenv('CMAKE','cmake')
    subprocess.run([cmake,'-S',str(args.source),'-B',str(args.build),
        *[f'-D{k}={v}' for k,v in manifest['cmake'].items()],
        '-DCMAKE_C_FLAGS=-march=x86-64 -mtune=generic',
        '-DCMAKE_CXX_FLAGS=-march=x86-64 -mtune=generic'],env=env,check=True)
    cache = {}
    for line in (args.build/'CMakeCache.txt').read_text().splitlines():
        if line and not line.startswith(('#','//')) and '=' in line and ':' in line.split('=')[0]:
            key,value = line.split('=',1)
            cache[key.split(':')[0]] = value
    for key,value in manifest['cmake'].items():
        if cache.get(key) != value:
            raise ValueError(f'Opción no efectiva: {key}')
    commands = json.loads((args.build/'compile_commands.json').read_text())
    for row in commands:
        for token in shlex.split(row['command']):
            if (token.startswith('-m') and token not in ('-march=x86-64','-mtune=generic','-msse2')):
                raise ValueError(f'Instrucción/arquitectura no autorizada: {token}')
    subprocess.run([cmake,'--build',str(args.build),'--config','Release','--target','whisper-cli','-j2'],env=env,check=True)
    binary = args.build/'bin/whisper-cli'
    disassembly = subprocess.check_output(['objdump','-d','--no-show-raw-insn',str(binary)],text=True)
    # This conservative build does not use VEX/EVEX, FMA or BMI instructions.
    forbidden = []
    for line in disassembly.splitlines():
        match = re.match(r'\s*[0-9a-f]+:\s+([a-z0-9]+)\s*(.*)',line)
        if match and (match[1].startswith('v') or match[1] in ('pdep','pext','mulx','bzhi','sarx','shlx','shrx','rorx') or re.search(r'\b[yz]mm\d+\b',match[2])):
            forbidden.append(line.strip())
    if forbidden:
        raise ValueError('Instrucciones no autorizadas: '+repr(forbidden[:8]))
    with binary.open('rb') as source:
        digest = hashlib.file_digest(source,'sha256').hexdigest()
    report = {'commit':commit,'options':manifest['cmake'],'binary_size':binary.stat().st_size,
              'binary_sha256':digest,'compile_units':len(commands),'forbidden_instructions':forbidden,
              'compiler':subprocess.check_output(['c++','--version'],text=True).splitlines()[0],
              'physical_i7':'pending'}
    (args.build/'cpu-audit.json').write_text(json.dumps(report,indent=2)+'\n')
    (binary.parent/'cpu-audit.json').write_text(json.dumps(report,indent=2)+'\n')
    subprocess.run([str(binary),'--help'],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,check=True)


if __name__ == '__main__':
    main()
