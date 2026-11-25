"""Trusted OpenClaw/Telegram adapter; persistent inbox/replies, no fork watcher."""
import json
from contextlib import contextmanager
from pathlib import Path
import sqlite3
import ssl
import time
from urllib.request import Request, urlopen
from urllib.parse import urlsplit
from urllib.error import HTTPError

from jarvis.coding.policy import TaskError


class BridgeClient:
    def __init__(self, origin, key_file, ca_file=None):
        p=urlsplit(origin)
        if p.scheme!='https' or not p.hostname or p.username or p.path not in ('','/') or p.query or p.fragment:
            raise TaskError('https_jarvis_origin_required')
        self.origin=origin.rstrip('/');self.key=Path(key_file).read_text(encoding='utf-8').strip()
        if len(self.key)<32:raise TaskError('invalid_bridge_secret')
        self.context=ssl.create_default_context(cafile=ca_file)

    def call(self,sender,chat,action,data):
        raw=json.dumps({'sender_id':sender,'chat_id':chat,'action':action,'data':data}).encode()
        request=Request(self.origin+'/api/coding/bridge',raw,headers={'Authorization':'Bearer '+self.key,'Content-Type':'application/json'})
        # No redirect handler: credentials must not be forwarded to another origin.
        from urllib.request import build_opener, HTTPSHandler, HTTPRedirectHandler
        class NoRedirect(HTTPRedirectHandler):
            def redirect_request(self,*args,**kwargs):return None
        try:
            with build_opener(NoRedirect(),HTTPSHandler(context=self.context)).open(request,timeout=8) as response:
                raw=response.read(262145)
                if len(raw)>262144:raise TaskError('bridge_response_too_large')
                return json.loads(raw)
        except HTTPError as error:
            status=error.code;error.close()
            raise TaskError('bridge_http_'+str(status),status) from None


def dispatch(update, client):
    """Input must come from authenticated Bot API or trusted OpenClaw receiver.

    Not a webhook: accepting a public POST of this dict would not verify sender.
    Anonymous/channel/forwarded/group updates never authorize delegation.
    """
    if not isinstance(update,dict) or type(update.get('update_id')) is not int:raise TaskError('invalid_update')
    message=update.get('message',{});sender=message.get('from',{});chat=message.get('chat',{})
    if sender.get('is_bot') is not False or chat.get('type')!='private' or sender.get('id')!=chat.get('id') or message.get('forward_origin'):
        raise TaskError('verified_private_sender_required',403)
    text=message.get('text','')
    if not isinstance(text,str) or len(text)>8192:raise TaskError('invalid_command')
    command,_,rest=text.partition(' ');who,where=sender['id'],chat['id']
    if command=='/pair':return client.call(who,where,'pair',{'code':rest.strip()})
    if command=='/tasks':return client.call(who,where,'list',{})
    if command in ('/task','/cancel','/watch'):return client.call(who,where,{'/task':'get','/cancel':'cancel','/watch':'watch'}[command],{'id':rest.strip()})
    if command=='/code':
        # /code ALIAS PROFILE instruction. Every retry uses Telegram update ID.
        parts=rest.split(' ',2)
        if len(parts)!=3:raise TaskError('usage_code_alias_profile_instruction')
        return client.call(who,where,'submit',{'repository':parts[0],'profile':parts[1],'instruction':parts[2],
                           'idempotency_key':'telegram-update-'+str(update['update_id'])})
    raise TaskError('supported_commands_pair_code_tasks_task_cancel')


def summary(value):
    if 'tasks' in value:return '\n'.join(summary(t) for t in value['tasks'][:20]) or 'Sin tareas.'
    if 'state' in value:
        # No success symbol for timeout, unknown, errors or even unreviewed finish.
        return value['id']+' · '+value['state']+' · tests='+value['tests']['status']+' · review='+str(value['review_ready'])
    return 'Vinculación confirmada.' if value.get('paired') else 'Operación registrada.'


class Receiver:
    def __init__(self, database, client, bot):
        self.path=database;self.client=client;self.bot=bot
        with self.db() as db:
            db.execute('CREATE TABLE IF NOT EXISTS inbox(id INTEGER PRIMARY KEY,sender INTEGER NOT NULL,chat INTEGER NOT NULL,reply TEXT NOT NULL,delivered INTEGER NOT NULL DEFAULT 0)')
            db.execute('CREATE TABLE IF NOT EXISTS receivers(sender INTEGER PRIMARY KEY,chat INTEGER NOT NULL)')
            db.execute('CREATE TABLE IF NOT EXISTS receiver_cursor(id INTEGER PRIMARY KEY CHECK(id=1),value INTEGER NOT NULL)')
            db.execute('INSERT OR IGNORE INTO receiver_cursor VALUES(1,0)')

    @contextmanager
    def db(self):
        db=sqlite3.connect(self.path,timeout=3)
        try:
            with db:yield db
        finally:db.close()

    @property
    def offset(self):
        with self.db() as db:return max(db.execute('SELECT value FROM receiver_cursor WHERE id=1').fetchone()[0],db.execute('SELECT coalesce(max(id)+1,0) FROM inbox').fetchone()[0])

    def accept(self,update):
        ident=update.get('update_id')
        if type(ident) is not int:raise TaskError('invalid_update')
        if ident<self.offset:return
        with self.db() as db:
            if db.execute('SELECT 1 FROM inbox WHERE id=?',(ident,)).fetchone():return
        authorized=False
        try:
            result=dispatch(update,self.client);reply=summary(result);authorized=True
        except TaskError as error:reply=error.code
        # Transport failures propagate; offset is NOT advanced and idempotent
        # submit can be reconciled after reconnect. No exception bodies logged.
        message=update.get('message',{});sender=message.get('from',{}).get('id');chat=message.get('chat',{}).get('id')
        with self.db() as db:
            db.execute('UPDATE receiver_cursor SET value=max(value,?) WHERE id=1',(ident+1,))
            if type(sender) is int and type(chat) is int and sender==chat and message.get('chat',{}).get('type')=='private':
                db.execute('INSERT OR IGNORE INTO inbox(id,sender,chat,reply) VALUES(?,?,?,?)',(ident,sender,chat,reply))
                if authorized:db.execute('INSERT OR REPLACE INTO receivers VALUES(?,?)',(sender,chat))
            db.execute('DELETE FROM inbox WHERE delivered=1 AND id < (SELECT coalesce(max(id),0)-10000 FROM inbox)')

    def deliver(self):
        with self.db() as db:pending=db.execute('SELECT id,chat,reply FROM inbox WHERE delivered=0 ORDER BY id LIMIT 20').fetchall()
        for ident,chat,reply in pending:
            self.bot.send(chat,reply)
            with self.db() as db:db.execute('UPDATE inbox SET delivered=1 WHERE id=?',(ident,))
        with self.db() as db:receivers=db.execute('SELECT sender,chat FROM receivers LIMIT 100').fetchall()
        for sender,chat in receivers:
            try:values=self.client.call(sender,chat,'notifications',{})['notifications']
            except TaskError:continue
            for item in values:
                self.bot.send(chat,item['task']+' · '+item['state'])
                self.client.call(sender,chat,'ack',{'ids':[item['id']]})
        # Delivery is at-least-once: a crash between send and ack can duplicate a
        # notification, never a task or an execution-state transition.


class TelegramBot:
    def __init__(self,token_file):
        token=Path(token_file).read_text(encoding='utf-8').strip()
        import re
        if not re.fullmatch(r'[0-9]+:[A-Za-z0-9_-]{20,100}',token):raise TaskError('invalid_bot_token')
        self.base='https://api.telegram.org/bot'+token+'/'
    def call(self,method,data):
        # Fixed Telegram destination; no webhook/public receiver to forge updates.
        try:
            from urllib.request import build_opener, HTTPRedirectHandler
            class NoRedirect(HTTPRedirectHandler):
                def redirect_request(self,*args,**kwargs):return None
            with build_opener(NoRedirect()).open(Request(self.base+method,json.dumps(data).encode(),headers={'Content-Type':'application/json'}),timeout=30) as response:
                raw=response.read(262145)
                if len(raw)>262144:raise TaskError('telegram_response_too_large')
                result=json.loads(raw)
                if not result.get('ok'):raise TaskError('telegram_unavailable',503)
                return result['result']
        except (OSError,ValueError):raise TaskError('telegram_unavailable',503) from None
    def updates(self,offset):return self.call('getUpdates',{'offset':offset,'timeout':20,'limit':20,'allowed_updates':['message']})
    def send(self,chat,text):return self.call('sendMessage',{'chat_id':chat,'text':text[:4000]})
