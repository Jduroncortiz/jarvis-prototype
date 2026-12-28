"""Pairing and durable notifications for the trusted Telegram receiver.

Only the connector holding the server-side bridge secret calls this boundary.
It must obtain sender identity from Telegram Bot API, never from message text.
"""
import hashlib
import secrets
from jarvis.coding.policy import TaskError


def identity(value):
    if type(value) is not int or not 0 < value < 2**53:
        raise TaskError('invalid_telegram_identity')
    return str(value)


class Bridge:
    def __init__(self, service):
        self.service=service
        with service.db() as db:
            db.execute('CREATE TABLE IF NOT EXISTS pair_codes(hash TEXT PRIMARY KEY,owner TEXT NOT NULL,expires REAL NOT NULL)')
            db.execute('CREATE TABLE IF NOT EXISTS telegram_pairs(sender TEXT PRIMARY KEY,chat TEXT NOT NULL,owner TEXT UNIQUE NOT NULL)')
            db.execute('CREATE TABLE IF NOT EXISTS bridge_rate(id INTEGER PRIMARY KEY CHECK(id=1),since REAL NOT NULL,count INTEGER NOT NULL)')

    def issue(self, owner):
        self.service.actor(owner)
        code=secrets.token_urlsafe(32)
        with self.service.db() as db:
            db.execute('DELETE FROM pair_codes WHERE owner=? OR expires<=?',(owner,self.service.clock()))
            db.execute('INSERT INTO pair_codes VALUES(?,?,?)',(hashlib.sha256(code.encode()).hexdigest(),owner,self.service.clock()+300))
        return {'code':code,'expires_in':300}

    def unpair(self, owner):
        self.service.actor(owner)
        with self.service.db() as db:
            db.execute('DELETE FROM telegram_pairs WHERE owner=?',(owner,))
            db.execute('DELETE FROM pair_codes WHERE owner=?',(owner,))
        return {'unpaired':True}

    def run(self, body):
        allowed={'sender_id','chat_id','action','data'}
        if not isinstance(body,dict) or set(body)!=allowed:raise TaskError('invalid_bridge_fields')
        sender,chat=identity(body['sender_id']),identity(body['chat_id'])
        if sender!=chat:raise TaskError('telegram_private_chat_required',403)
        action,data=body['action'],body['data']
        if not isinstance(data,dict):raise TaskError('invalid_bridge_data')
        with self.service.db() as db:
            db.execute('BEGIN IMMEDIATE')
            row=db.execute('SELECT * FROM bridge_rate WHERE id=1').fetchone();now=self.service.clock()
            count=row['count'] if row and now-row['since']<60 else 0
            if count>=120:raise TaskError('bridge_rate_limited',429)
            db.execute('INSERT OR REPLACE INTO bridge_rate VALUES(1,?,?)',(row['since'] if row and count else now,count+1))
        # Commit rate accounting even when subsequent authorization is refused.
        with self.service.db() as db:
            db.execute('BEGIN IMMEDIATE')
            if action=='pair':
                code=data.get('code')
                if set(data)!={'code'} or not isinstance(code,str) or len(code)>100:raise TaskError('pairing_invalid',403)
                record=db.execute('SELECT * FROM pair_codes WHERE hash=? AND expires>?',(hashlib.sha256(code.encode()).hexdigest(),now)).fetchone()
                if not record:raise TaskError('pairing_invalid',403)
                self.service.actor(record['owner'])
                existing=db.execute('SELECT owner FROM telegram_pairs WHERE sender=?',(sender,)).fetchone()
                if existing and existing['owner']!=record['owner']:raise TaskError('identity_already_paired',409)
                db.execute('DELETE FROM telegram_pairs WHERE owner=?',(record['owner'],))
                db.execute('INSERT OR REPLACE INTO telegram_pairs VALUES(?,?,?)',(sender,chat,record['owner']))
                db.execute('DELETE FROM pair_codes WHERE hash=?',(record['hash'],))
                return {'paired':True}
            pair=db.execute('SELECT owner FROM telegram_pairs WHERE sender=? AND chat=?',(sender,chat)).fetchone()
        if not pair:raise TaskError('telegram_not_paired',403)
        owner=pair['owner'];self.service.actor(owner)
        if action=='submit':return self.service.submit(owner,data,'telegram')
        if action=='list' and not data:return {'tasks':self.service.list(owner)}
        if action in ('get','cancel','watch') and set(data)=={'id'}:
            return getattr(self.service,action)(owner,data['id'])
        if action=='notifications' and not data:
            with self.service.db() as db:
                return {'notifications':[dict(r) for r in db.execute('SELECT id,task,state,at FROM outbox WHERE owner=? AND delivered=0 ORDER BY id LIMIT 20',(owner,))]}
        if action=='ack' and set(data)=={'ids'} and isinstance(data['ids'],list) and len(data['ids'])<=20 and all(type(i) is int for i in data['ids']):
            with self.service.db() as db:
                for identifier in data['ids']:db.execute('UPDATE outbox SET delivered=1 WHERE id=? AND owner=?',(identifier,owner))
            return {'acknowledged':True}
        raise TaskError('invalid_bridge_action')
