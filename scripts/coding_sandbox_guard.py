#!/usr/bin/env python3
"""Building block for a trusted sandbox launcher, not an LLM-invoked command.

Manifest/root/script must be read-only and inaccessible for modification by the
agent. Run initialize before any agent tools, check before subsequent tools.
OpenHands optional project hooks alone are NOT this security boundary.
"""
import argparse
import json
from pathlib import Path
import re
import subprocess


def guard(root, manifest, initialize=False):
    task=json.loads(Path(manifest).read_text(encoding='utf-8'))
    branch=task['task_branch'];base=task['base_sha']
    if not re.fullmatch(r'jarvis/task-[a-f0-9-]{36}',branch) or not re.fullmatch('[a-f0-9]{40}',base):raise ValueError('invalid_guard_manifest')
    def git(*args):return subprocess.check_output(['git','-C',str(root),*args],text=True).strip()
    expected=task['repository']
    remote=git('remote','get-url','origin')
    if remote not in ('https://github.com/'+expected+'.git','https://github.com/'+expected,'git@github.com:'+expected+'.git'):
        raise ValueError('repository_identity_mismatch')
    if initialize:
        if git('status','--porcelain'):raise ValueError('dirty_sandbox_before_admission')
        if git('branch','--show-current')!=branch:
            subprocess.run(['git','-C',str(root),'switch','-c',branch,base],check=True,capture_output=True)
    if git('branch','--show-current')!=branch:raise ValueError('task_branch_required')
    subprocess.run(['git','-C',str(root),'merge-base','--is-ancestor',base,'HEAD'],check=True,capture_output=True)
    return {'repository':expected,'branch':branch,'base_sha':base,'revision':git('rev-parse','HEAD')}


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--root',type=Path,required=True);p.add_argument('--manifest',type=Path,required=True);p.add_argument('--initialize',action='store_true');a=p.parse_args()
    try:print(json.dumps(guard(a.root,a.manifest,a.initialize)))
    except Exception:print('sandbox_admission_refused');raise SystemExit(2)
