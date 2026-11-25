#!/usr/bin/env python3
"""Operator-only independent collector. Never called with model/client commands.

Writes structured evidence only. Review/upload is a separate operator action.
Test output stays on the terminal; no credentials or output are included in JSON.
"""
import argparse
import json
from pathlib import Path
import subprocess


def collect(workspace,task,command,timeout=300):
    def git(*args):return subprocess.check_output(['git','-C',str(workspace),*args],text=True).strip()
    if Path(git('rev-parse','--show-toplevel')).resolve()!=workspace.resolve():raise ValueError('workspace_must_be_repository_root')
    branch=git('branch','--show-current')
    if branch!=task['task_branch']:raise ValueError('wrong_task_branch')
    if git('status','--porcelain'):raise ValueError('commit_changes_before_collecting_revision_bound_tests')
    revision=git('rev-parse','HEAD');base=task.get('base_sha') or git('merge-base',task['base_branch'],'HEAD')
    subprocess.run(['git','-C',str(workspace),'merge-base','--is-ancestor',base,revision],check=True)
    tests=[]
    if command:
        try:status=subprocess.run(command,cwd=workspace,timeout=timeout,check=False).returncode
        except subprocess.TimeoutExpired:status=124
        if git('rev-parse','HEAD')!=revision or git('status','--porcelain'):raise ValueError('tests_changed_revision_or_workspace')
        tests=[{'command':command,'exit_status':status,'revision':revision}]
    files=git('diff','--name-only',base,revision).splitlines()
    commits=git('rev-list',base+'..'+revision).splitlines()
    return {'version':1,'task_id':task['id'],'repository':task['repository'],'branch':branch,'base_sha':base,
            'revision':revision,'changed_files':files,'commits':commits,'tests':tests,'reviewed':False}


def main():
    parser=argparse.ArgumentParser();parser.add_argument('--workspace',type=Path,required=True);parser.add_argument('--task',type=Path,required=True);parser.add_argument('--output',type=Path,required=True);parser.add_argument('--timeout',type=int,default=300);parser.add_argument('command',nargs=argparse.REMAINDER)
    args=parser.parse_args();command=args.command
    if command[:1]==['--']:command=command[1:]
    if not 1<=args.timeout<=600:parser.error('timeout must be 1..600')
    value=collect(args.workspace,json.loads(args.task.read_text()),command,args.timeout)
    with args.output.open('x',encoding='utf-8') as file:json.dump(value,file,ensure_ascii=False,indent=2)
    args.output.chmod(0o600)


if __name__=='__main__':main()
