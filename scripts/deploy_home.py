#!/usr/bin/env python3
"""Prepare an opt-in coding overlay; never restart/deploy services.

Explicit preserved Compose files + dotenv, not reconstructed environment from
labels. Default is dry-run. --install writes config/backups only, idempotently.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import sqlite3
import subprocess
import tempfile


def digest(path):return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def overlay(policy,openhands_key,bridge_key,evidence_key,origin,connector_ca=None,bot_token=None,jarvis_origin='https://jarvis.home'):
    from jarvis.coding.openhands import OpenHands
    # Validate configured private endpoint without opening a connection.
    OpenHands(origin,openhands_key)
    service={'environment':{'JARVIS_CODING_POLICY_FILE':'/run/coding-policy.json','JARVIS_OPENHANDS_ORIGIN':origin,
             'JARVIS_OPENHANDS_KEY_FILE':'/run/secrets/coding-openhands','JARVIS_CODING_BRIDGE_KEY_FILE':'/run/secrets/coding-bridge',
             'JARVIS_CODING_EVIDENCE_KEY_FILE':'/run/secrets/coding-evidence'},
             'volumes':[{'type':'bind','source':str(policy),'target':'/run/coding-policy.json','read_only':True,'bind':{'create_host_path':False}}],
             'secrets':['coding-openhands','coding-bridge','coding-evidence']}
    result={'services':{'jarvis-web':service},'secrets':{name:{'file':str(path)} for name,path in
            [('coding-openhands',openhands_key),('coding-bridge',bridge_key),('coding-evidence',evidence_key)]}}
    if connector_ca:
        result['secrets']['coding-ca']={'file':str(connector_ca)}
        service['secrets'].append('coding-ca');service['environment']['JARVIS_CODING_CA_FILE']='/run/secrets/coding-ca'
    if bot_token:
        if not connector_ca:raise ValueError('existing_local_CA_required_for_connector')
        result['secrets']['coding-bot']={'file':str(bot_token)}
        result['services']['jarvis-telegram']={
            'profiles':['coding-telegram'],'build':{'context':'.','dockerfile':'deploy/CodingBridge.Dockerfile'},
            'image':'jarvis-prototype:coding-bridge-v1',
            'environment':{'JARVIS_CODING_ORIGIN':jarvis_origin,'JARVIS_CODING_BRIDGE_KEY_FILE':'/run/secrets/coding-bridge',
                           'JARVIS_CODING_CA_FILE':'/run/secrets/coding-ca','TELEGRAM_BOT_TOKEN_FILE':'/run/secrets/coding-bot',
                           'JARVIS_TELEGRAM_DATABASE':'/bridge-state/telegram.sqlite3'},
            'secrets':['coding-bridge','coding-ca','coding-bot'],'volumes':['coding-telegram-state:/bridge-state'],
            'networks':['coding-egress'],'read_only':True,'cap_drop':['ALL'],'security_opt':['no-new-privileges:true'],
            'mem_limit':'96m','pids_limit':32,'restart':'unless-stopped'}
        result['networks']={'coding-egress':{'internal':False}}
        result['volumes']={'coding-telegram-state':{}}
    return result


def prepare(args):
    from jarvis.coding.policy import Policy
    root=args.project_directory.resolve();env=args.env_file.resolve();files=[p.resolve() for p in args.overlay]
    if len(files)!=args.require_overlay_count or len(set(files))!=len(files):raise ValueError('explicit_preserved_overlay_list_required')
    for p in [env,*files,args.policy,args.openhands_key,args.bridge_key,args.evidence_key]+([args.ca] if args.ca else [])+([args.bot_token] if args.bot_token else []):
        if not p.is_file():raise ValueError('required_configuration_missing')
    admission=Policy.load(args.policy)
    for p in [args.openhands_key,args.bridge_key,args.evidence_key]:
        if not 32<=len(p.read_text().strip())<=4096:raise ValueError('secret_length_invalid')
    if len({digest(p) for p in [args.openhands_key,args.bridge_key,args.evidence_key]})!=3:raise ValueError('separate_credentials_required')
    value=overlay(args.policy.resolve(),args.openhands_key.resolve(),args.bridge_key.resolve(),args.evidence_key.resolve(),args.openhands_origin,args.ca.resolve() if args.ca else None,args.bot_token.resolve() if args.bot_token else None,args.jarvis_origin)
    target=args.output.resolve()
    content=json.dumps(value,ensure_ascii=False,indent=2)+'\n'
    command=['sudo','docker','compose','--project-directory',str(root),'--project-name',args.project_name,'--env-file',str(env)]
    for file in files:command+=['-f',str(file)]
    commands=[command+['config','--quiet'],command+['-f',str(target),'config','--quiet'],
              command+['-f',str(target),'build','jarvis-web'],command+['-f',str(target),'up','-d','--no-deps','jarvis-web']]
    if args.verify_container:
        raw=subprocess.check_output(['sudo','docker','inspect',args.verify_container],text=True)
        labels=json.loads(raw)[0]['Config']['Labels']
        observed=[str(Path(p).resolve()) for p in labels['com.docker.compose.project.config_files'].split(',')]
        if observed!=[str(p) for p in files] or labels['com.docker.compose.project']!=args.project_name:
            raise ValueError('running_compose_labels_do_not_match_explicit_inputs')
    # Never print resolved Compose JSON: it can contain existing secrets.
    if args.check_compose:subprocess.run(commands[0],check=True,stdout=subprocess.DEVNULL)
    changed=not target.exists() or target.read_text(encoding='utf-8')!=content
    backup=None
    if args.install and changed:
        backup=Path(tempfile.mkdtemp(prefix='jarvis-coding-backup-',dir=args.backup_directory))
        backup.chmod(0o700)
        for index,file in enumerate([env,*files,args.policy,args.openhands_key,args.bridge_key,args.evidence_key]+([target] if target.exists() else [])):
            shutil.copy2(file,backup/(str(index)+'-'+file.name));(backup/(str(index)+'-'+file.name)).chmod(0o600)
        for index,file in enumerate(args.database):
            if not file.is_file():raise ValueError('database_backup_source_missing')
            source=sqlite3.connect('file:'+file.resolve().as_posix()+'?mode=ro',uri=True)
            dest=sqlite3.connect(backup/('database-'+str(index)+'.sqlite3'))
            try:source.backup(dest)
            finally:dest.close();source.close()
            (backup/('database-'+str(index)+'.sqlite3')).chmod(0o600)
        target.parent.mkdir(parents=True,exist_ok=True)
        fd,path=tempfile.mkstemp(dir=target.parent,prefix='.coding-overlay-')
        try:
            with os.fdopen(fd,'w',encoding='utf-8',newline='\n') as output:output.write(content);output.flush();os.fsync(output.fileno())
            os.chmod(path,0o600);os.replace(path,target)
        finally:
            if Path(path).exists():Path(path).unlink()
    return {'mode':'config-install-only' if args.install else 'dry-run','changed':changed,'backup':str(backup) if backup else None,
            'environment_file':str(env),'preserved_overlays':[str(p) for p in files],
            'input_sha256':{str(p):digest(p) for p in [env,*files,args.policy]},
            'overlay':str(target),'commands_for_operator_only':commands,
            'restart_performed':False,'policy_enabled':bool(admission.value.get('sandbox_guard_verified') and admission.value.get('egress_local_only_verified')),'warning':'No deployment or runtime/egress acceptance performed.'}


def parser():
    p=argparse.ArgumentParser();p.add_argument('--project-directory',type=Path,required=True);p.add_argument('--project-name',required=True)
    p.add_argument('--env-file',type=Path,required=True);p.add_argument('--overlay',type=Path,action='append',required=True);p.add_argument('--require-overlay-count',type=int,default=12)
    p.add_argument('--policy',type=Path,required=True);p.add_argument('--openhands-key',type=Path,required=True);p.add_argument('--bridge-key',type=Path,required=True);p.add_argument('--evidence-key',type=Path,required=True)
    p.add_argument('--openhands-origin',required=True);p.add_argument('--output',type=Path,required=True);p.add_argument('--ca',type=Path);p.add_argument('--bot-token',type=Path);p.add_argument('--jarvis-origin',default='https://jarvis.home')
    p.add_argument('--check-compose',action='store_true');p.add_argument('--verify-container');p.add_argument('--install',action='store_true');p.add_argument('--backup-directory',type=Path);p.add_argument('--database',action='append',type=Path,default=[])
    return p


if __name__=='__main__':
    args=parser().parse_args()
    try:print(json.dumps(prepare(args),ensure_ascii=False,indent=2))
    except Exception as error:
        # No config, credentials or provider response in diagnostics.
        print(json.dumps({'error':type(error).__name__,'deployment_performed':False}));raise SystemExit(1)
