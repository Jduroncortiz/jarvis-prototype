"""Results are observations with provenance, never agent-prose success inference."""
import json
import re
import unicodedata
from jarvis.coding.policy import TaskError


def revision(value):
    if not isinstance(value,str) or not re.fullmatch('[a-f0-9]{40}',value):raise TaskError('invalid_result_revision')
    return value


def report(value, task, independent=False):
    if not isinstance(value,dict) or len(json.dumps(value).encode())>32768:
        raise TaskError('invalid_result')
    allowed={'version','task_id','repository','branch','revision','base_sha','changed_files','commits','tests','reviewed'}
    if set(value)-allowed or value.get('version')!=1 or value.get('task_id')!=task['id'] or value.get('repository')!=task['repository']:
        raise TaskError('result_identity_mismatch')
    if value.get('branch')!=task['task_branch']:raise TaskError('result_branch_mismatch')
    rev=revision(value.get('revision'));base=revision(value.get('base_sha'))
    if task['base_sha'] and base!=task['base_sha']:raise TaskError('result_base_mismatch')
    files=value.get('changed_files',[]);commits=value.get('commits',[]);tests=value.get('tests',[])
    if not isinstance(files,list) or len(files)>100 or not all(isinstance(p,str) and 0<len(p)<=256 and not p.startswith(('/','\\')) and '..' not in p.replace('\\','/').split('/') and not any(ord(c)<32 for c in p) for p in files):
        raise TaskError('invalid_changed_files')
    if not isinstance(commits,list) or len(commits)>100:raise TaskError('invalid_commits')
    commits=[revision(v) for v in commits]
    if not isinstance(tests,list) or len(tests)>10:raise TaskError('invalid_test_evidence')
    evidence=[]
    for test in tests:
        if not isinstance(test,dict) or set(test)!={'command','exit_status','revision'} or not isinstance(test['command'],list) or not 1<=len(test['command'])<=20 or not all(isinstance(s,str) and 0<len(s)<=200 and not any(ord(c)<32 for c in s) for s in test['command']) or type(test['exit_status']) is not int or not -255<=test['exit_status']<=255 or revision(test['revision'])!=rev:
            raise TaskError('invalid_test_evidence')
        evidence.append({**test,'provenance':'operator_collector' if independent else 'agent_reported'})
    status='no_tests' if not tests else 'failed' if any(t['exit_status'] for t in tests) else 'passed' if independent else 'reported_passed'
    return {'revision':rev,'base_sha':base,'branch':value['branch'],
            'changed_files':[unicodedata.normalize('NFC',f) for f in files],'commits':commits,
            'tests':{'status':status,'evidence':evidence},'provenance':'operator_collector' if independent else 'agent_reported',
            'reviewed':independent and value.get('reviewed') is True}
