"""Durable lifecycle, bounded single worker and owner-scoped task snapshots."""
from contextlib import contextmanager
import hashlib
import json
import os
from pathlib import Path
import secrets
import sqlite3
import threading
import time
import unicodedata
from uuid import uuid4

from jarvis.coding.policy import TaskError
from jarvis.coding.openhands import uid

TERMINAL = frozenset(('completed','failed','cancelled'))


class TaskService:
    def __init__(self, directory, auth, policy, provider, clock=time.time):
        self.path=Path(directory)/'coding-tasks.sqlite3'
        self.auth,self.policy,self.provider,self.clock=auth,policy,provider,clock
        self.stop=threading.Event();self.worker=None;self.instance=secrets.token_hex(16)
        Path(directory).mkdir(parents=True,exist_ok=True)
        with self.db() as db:
            db.execute('CREATE TABLE IF NOT EXISTS coding_meta(version INTEGER NOT NULL)')
            version=db.execute('SELECT version FROM coding_meta').fetchone()
            if version and version[0]!=1:raise TaskError('unsupported_task_database',503)
            if not version:db.execute('INSERT INTO coding_meta VALUES(1)')
            db.execute('CREATE TABLE IF NOT EXISTS tasks(id TEXT PRIMARY KEY,owner TEXT NOT NULL,key TEXT NOT NULL,fingerprint TEXT NOT NULL,value TEXT NOT NULL,next_poll REAL NOT NULL,lease_until REAL NOT NULL DEFAULT 0,lease_owner TEXT,UNIQUE(owner,key))')
            db.execute('CREATE TABLE IF NOT EXISTS transitions(seq INTEGER PRIMARY KEY AUTOINCREMENT,task TEXT NOT NULL,at REAL NOT NULL,state TEXT NOT NULL,error TEXT)')
            db.execute('CREATE TABLE IF NOT EXISTS outbox(id INTEGER PRIMARY KEY AUTOINCREMENT,task TEXT NOT NULL,owner TEXT NOT NULL,state TEXT NOT NULL,at REAL NOT NULL,delivered INTEGER NOT NULL DEFAULT 0)')
        os.chmod(self.path,0o600)

    @contextmanager
    def db(self):
        db=sqlite3.connect(self.path,timeout=2)
        db.row_factory=sqlite3.Row
        try:
            with db:yield db
        finally:db.close()

    def actor(self, owner):
        with self.auth.store.connect() as db:
            actor=db.execute('SELECT id,role,enabled FROM users WHERE id=?',(owner,)).fetchone()
        if not actor or not actor['enabled'] or actor['role']!='admin':
            raise TaskError('coding_admin_required',403)

    def submit(self, owner, body, source='web'):
        self.actor(owner)
        if source not in ('web','telegram'):raise TaskError('invalid_interface')
        repo,profile=self.policy.resolve(body)
        self.policy.admission()
        fingerprint=hashlib.sha256(json.dumps(body,sort_keys=True,ensure_ascii=False).encode()).hexdigest()
        with self.db() as db:
            db.execute('BEGIN IMMEDIATE')
            old=db.execute('SELECT * FROM tasks WHERE owner=? AND key=?',(owner,body['idempotency_key'])).fetchone()
            if old:
                if old['fingerprint']!=fingerprint:raise TaskError('idempotency_conflict',409)
                return json.loads(old['value'])
            if db.execute('SELECT count(*) FROM tasks WHERE owner=?',(owner,)).fetchone()[0]>=1000:
                raise TaskError('task_storage_limit',429)
            ident=str(uuid4());now=self.clock()
            task={'id':ident,'owner':owner,'source':source,'alias':body['repository'],
                  'repository':repo['repository'],'base_branch':repo['base_branch'],'base_sha':repo.get('base_sha'),
                  'task_branch':'jarvis/task-'+ident,'requested_profile':body['profile'],'confirmed_profile':None,
                  'instruction':unicodedata.normalize('NFC',body['instruction'].strip()),
                  'conversation_id':str(uuid4()),'start_task_id':None,'state':'queued','created':now,'updated':now,
                  'cursor':None,'last_event_id':None,'cancel_requested':False,'cancel_sent':False,
                  'error':None,'failures':0,'execution_finished':False,'changes':[],'commits':[],
                  'tests':{'status':'unavailable','evidence':[]},'review_ready':False,'reported_results':[]}
            db.execute('INSERT INTO tasks(id,owner,key,fingerprint,value,next_poll) VALUES(?,?,?,?,?,?)',
                       (ident,owner,body['idempotency_key'],fingerprint,json.dumps(task),now))
            self._record(db,task)
            return task

    def _record(self, db, task):
        db.execute('INSERT INTO transitions(task,at,state,error) VALUES(?,?,?,?)',(task['id'],self.clock(),task['state'],task['error']))
        db.execute('INSERT INTO outbox(task,owner,state,at) VALUES(?,?,?,?)',(task['id'],task['owner'],task['state'],self.clock()))

    def list(self, owner):
        self.actor(owner)
        with self.db() as db:
            return [json.loads(r[0]) for r in db.execute('SELECT value FROM tasks WHERE owner=? ORDER BY rowid DESC LIMIT 100',(owner,))]

    def get(self, owner, identifier):
        self.actor(owner)
        with self.db() as db:
            row=db.execute('SELECT value FROM tasks WHERE id=? AND owner=?',(identifier,owner)).fetchone()
            if not row:raise TaskError('task_not_found',404)
            return json.loads(row[0])

    def cancel(self, owner, identifier):
        self.actor(owner)
        with self.db() as db:
            db.execute('BEGIN IMMEDIATE')
            row=db.execute('SELECT * FROM tasks WHERE id=? AND owner=?',(identifier,owner)).fetchone()
            if not row:raise TaskError('task_not_found',404)
            task=json.loads(row['value'])
            if task['state'] in TERMINAL:return task
            task['cancel_requested']=True
            task['monitor_suspended']=False;task['failures']=0
            task['state']='cancelled' if task['state']=='queued' else 'cancel_pending'
            task['updated']=self.clock()
            db.execute('UPDATE tasks SET value=?,next_poll=? WHERE id=?',(json.dumps(task),self.clock(),identifier))
            self._record(db,task)
            return task

    def evidence(self, owner, identifier, value, independent=False):
        from jarvis.coding.results import report
        self.actor(owner)
        with self.db() as db:
            db.execute('BEGIN IMMEDIATE')
            row=db.execute('SELECT value,lease_until FROM tasks WHERE id=? AND owner=?',(identifier,owner)).fetchone()
            if not row:raise TaskError('task_not_found',404)
            if row['lease_until']>self.clock():raise TaskError('task_snapshot_busy',409)
            task=json.loads(row[0]);result=report(value,task,independent)
            task['result']=result;task['changes']=result['changed_files'];task['commits']=result['commits'];task['tests']=result['tests']
            task['review_ready']=bool(task['execution_finished'] and result['reviewed'] and task['changes'] and task['tests']['status']=='passed')
            task['updated']=self.clock()
            db.execute('UPDATE tasks SET value=? WHERE id=?',(json.dumps(task),identifier))
            self._record(db,task)
            return task

    def watch(self, owner, identifier):
        """Resume bounded monitoring, never resubmit a provider creation."""
        self.actor(owner)
        with self.db() as db:
            db.execute('BEGIN IMMEDIATE')
            row=db.execute('SELECT value FROM tasks WHERE id=? AND owner=?',(identifier,owner)).fetchone()
            if not row:raise TaskError('task_not_found',404)
            task=json.loads(row[0])
            if task['state'] in TERMINAL:return task
            task['monitor_suspended']=False;task['failures']=0;task['updated']=self.clock()
            db.execute('UPDATE tasks SET value=?,next_poll=? WHERE id=?',(json.dumps(task),self.clock(),identifier))
            return task

    def _save(self, task, delay=None):
        with self.db() as db:
            db.execute('BEGIN IMMEDIATE')
            row=db.execute('SELECT * FROM tasks WHERE id=? AND lease_owner=?',(task['id'],self.instance)).fetchone()
            if not row:return
            current=json.loads(row['value'])
            # A concurrent cancel wins over a stale worker snapshot.
            if current['cancel_requested'] and not task['cancel_requested']:
                task['cancel_requested']=True
                if task['state'] not in TERMINAL:task['state']='cancel_pending'
            task['updated']=self.clock()
            db.execute('UPDATE tasks SET value=?,next_poll=?,lease_until=0,lease_owner=NULL WHERE id=?',
                       (json.dumps(task),self.clock()+(delay or self.policy.poll_seconds),task['id']))
            if current['state']!=task['state'] or current['error']!=task['error']:self._record(db,task)

    def tick(self):
        with self.db() as db:
            db.execute('BEGIN IMMEDIATE')
            rows=db.execute("SELECT * FROM tasks WHERE next_poll<=? AND lease_until<=? AND json_extract(value,'$.state') NOT IN ('completed','failed','cancelled') AND coalesce(json_extract(value,'$.monitor_suspended'),0)=0 ORDER BY next_poll LIMIT 100",
                            (self.clock(),self.clock())).fetchall()
            row=next((r for r in rows if json.loads(r['value'])['state'] not in TERMINAL),None)
            if row is None:return False
            task=json.loads(row['value'])
            active=sum(json.loads(r[0])['state'] not in TERMINAL|{'queued'} for r in db.execute('SELECT value FROM tasks'))
            if task['state']=='queued' and active>=self.policy.max_active:
                db.execute('UPDATE tasks SET next_poll=? WHERE id=?',(self.clock()+self.policy.poll_seconds,task['id']))
                return False
            db.execute('UPDATE tasks SET lease_owner=?,lease_until=? WHERE id=?',(self.instance,self.clock()+60,task['id']))
            if task['state']=='queued':
                task['state']='creating'
                db.execute('UPDATE tasks SET value=? WHERE id=?',(json.dumps(task),task['id']))
                self._record(db,task)
                create=True
            else:create=False
        delay=None
        post_attempted=False
        try:
            if create:
                self.actor(task['owner'])
                # Commit BEFORE POST. If interrupted after admission/preflight,
                # recovery conservatively probes the UUID, never creates again.
                self.policy.admission()
                profile=self.policy.profiles.get(task['requested_profile'])
                repo=self.policy.repositories.get(task['alias'])
                if not profile or not repo or repo['repository']!=task['repository'] or repo['base_branch']!=task['base_branch']:
                    raise TaskError('admission_configuration_changed',403)
                task['profile_preflight']=self.provider.preflight(profile)
                with self.db() as db:
                    current=db.execute('SELECT value FROM tasks WHERE id=?',(task['id'],)).fetchone()
                if json.loads(current[0])['cancel_requested']:
                    task['cancel_requested']=True;task['state']='cancelled'
                    self._save(task);return True
                self.actor(task['owner'])
                post_attempted=True
                start=self.provider.create(task)
                task['start_task_id']=uid(start.get('id'))
                task['state']='starting'
            else:
                if task['start_task_id'] and task['state'] in ('starting','creating','unknown','cancel_pending','disconnected'):
                    start=self.provider.start(task['start_task_id'])
                    if start.get('status')=='ERROR':
                        task['state']='failed';task['error']='provider_start_failed'
                    elif start.get('app_conversation_id'):
                        if uid(start['app_conversation_id'])!=task['conversation_id']:raise TaskError('provider_identity_mismatch',502)
                        task['state']='running'
                    else:
                        task['state']='cancel_pending' if task['cancel_requested'] else 'starting'
                        self._save(task);return True
                if task['state']!='failed':
                    conversation=self.provider.conversation(task['conversation_id'])
                    if uid(conversation.get('id'))!=task['conversation_id'] or conversation.get('selected_repository')!=task['repository']:
                        raise TaskError('provider_identity_mismatch',502)
                    sandbox=conversation.get('sandbox_status')
                    execution=conversation.get('execution_status')
                    task['observed']={'sandbox':sandbox,'execution':execution,'at':self.clock()}
                    model=conversation.get('llm_model')
                    if isinstance(model,str) and 0<len(model)<=200:
                        task['confirmed_profile']={'model':model,'observed_at':self.clock(),
                                                   'matches_requested':model==self.policy.profiles.get(task['requested_profile'],{}).get('model')}
                    numbers=conversation.get('pr_number',[])
                    if isinstance(numbers,list):
                        task['references']=[{'url':'https://github.com/'+task['repository']+'/pull/'+str(n),
                                              'provenance':'provider_reported','verified':False}
                                             for n in numbers[:10] if type(n) is int and 0<n<10**9]
                    if task['cancel_requested'] and execution=='finished' and sandbox=='RUNNING':
                        task['state']='completed';task['execution_finished']=True
                    elif task['cancel_requested']:
                        if sandbox=='PAUSED':task['state']='cancelled'
                        else:
                            task['state']='cancel_pending'
                            if not task['cancel_sent']:
                                self.provider.cancel(task,conversation)
                                task['cancel_sent']=True
                    elif sandbox=='PAUSED':task['state']='paused'
                    elif execution=='finished':
                        task['state']='completed';task['execution_finished']=True
                        if hasattr(self.provider,'result'):
                            from jarvis.coding.results import report
                            try:
                                result=report(self.provider.result(task,self.policy.repositories[task['alias']]),task)
                                task['result']=result;task['changes']=result['changed_files'];task['commits']=result['commits'];task['tests']=result['tests']
                            except TaskError as error:task['result_error']=error.code
                    elif execution=='error':task['state']='failed';task['error']='execution_error'
                    elif execution=='running':task['state']='running'
                    else:task['state']='unknown'
                    # Never follow conversation_url or session_api_key from provider.
                    page=self.provider.events(task['conversation_id'],task['cursor'])
                    events=page['items']
                    if events:task['last_event_id']=str(events[-1].get('id',''))[:100]
                    task['cursor']=page.get('next_page_id') or task['cursor']
                    # Provider prose is deliberately not promoted into test evidence.
            task['failures']=0
            if task['state']!='failed':task['error']=None
        except TaskError as error:
            task['failures']+=1;task['error']=error.code
            if create:
                task['state']='unknown' if post_attempted else 'queued'
                if not post_attempted and error.status in (400,403):task['state']='failed'
            else:task['state']='cancel_pending' if task['cancel_requested'] else 'disconnected'
            delay=min(300,self.policy.poll_seconds*2**min(task['failures'],6))
            if task['failures']>=8:task['monitor_suspended']=True
        except Exception:
            # No exception text: provider bodies may contain keys or task content.
            task['state']='unknown';task['error']='worker_internal_error';delay=60
            task['failures']+=1
            if task['failures']>=8:task['monitor_suspended']=True
        self._save(task,delay)
        return True

    def start(self):
        if self.worker:return
        def run():
            while not self.stop.is_set():
                try:self.tick()
                except (sqlite3.Error,OSError):pass
                self.stop.wait(1)
        self.worker=threading.Thread(target=run,name='jarvis-coding-tasks',daemon=True)
        self.worker.start()

    def close(self):
        self.stop.set()
        if self.worker:self.worker.join(45)
