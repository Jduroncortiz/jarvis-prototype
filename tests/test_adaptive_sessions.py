from datetime import datetime, timedelta, timezone
import json
from pathlib import Path
import tempfile
import threading
import time
import unittest
from unittest.mock import Mock, patch

import test_multiuser as fixtures
from test_adaptive_core import Decisions, judgment, page, search
from jarvis.auth import AuthStore
from jarvis.core.sessions import Sessions
from jarvis.models.fake import FakeDeterministicProvider
from jarvis.state import StateStore
from jarvis.tools.weather import Weather


class AdaptiveApiTest(unittest.TestCase):
    setUp = fixtures.MultiuserTest.setUp
    stop = fixtures.MultiuserTest.stop
    call = fixtures.MultiuserTest.call
    conversation = fixtures.MultiuserTest.conversation

    def enable(self):
        self.assertEqual(self.call('/api/admin/resolution', {'enabled':True}, self.admin)[0], 200)
        self.call('/api/preferences', {'web_mode':'automatic'}, self.alice)
        env = patch.dict('os.environ', {'JARVIS_SEARCH_BACKEND':'searxng'}); env.start(); self.addCleanup(env.stop)

    def run_turn(self, cid, message, actor=None):
        status, events, _ = self.call('/api/conversations/'+cid+'/stream', {'message':message}, actor or self.alice)
        self.assertEqual(status,200)
        return events

    def test_trace_private_two_users_reload_and_no_history_to_model(self):
        self.enable()
        provider = Decisions([{'goal':'general', **search()}, judgment()])
        self.server.sessions.provider = provider
        self.server.sessions.tools = Mock(execute=Mock(return_value=page()))
        cid = self.conversation(self.alice)
        self.run_turn(cid, 'Me interesa saber que prepara NASA para su siguiente viaje')
        status, result, _ = self.call('/api/conversations/'+cid, actor=self.alice)
        trace = result['web_runs'][-1]['evidence']['resolution']
        self.assertEqual(trace['counts']['inferences'],2)
        self.assertEqual(self.call('/api/conversations/'+cid, actor=self.bob)[0],404)
        self.assertEqual(self.call('/api/conversations/'+cid, actor=self.admin)[0],404)
        self.assertEqual(self.call('/api/conversations/'+cid+'/stream', {'message':'private'}, self.bob)[0],404)
        self.assertNotIn('password', json.dumps(trace))
        self.assertEqual(len(provider.requests),2)
        store = StateStore(self.directory.name)
        reloaded = Sessions(store, FakeDeterministicProvider(), auth=AuthStore(store))
        self.assertEqual(reloaded.owned(self.users['alice']).get(cid)['web_runs'][-1]['evidence']['resolution'], trace)
        self.assertTrue(store.resolution()['enabled'])
        with store.connect() as db:
            self.assertEqual(db.execute('SELECT version FROM resolution_settings').fetchone()[0],1)

    def test_admin_limits_csrf_origin_validation_busy_and_persistence(self):
        for actor in (self.alice,self.bob):
            self.assertEqual(self.call('/api/admin/resolution', {'enabled':True}, actor)[0],403)
        self.assertEqual(self.call('/api/admin/resolution', {'enabled':True}, self.admin, {'X-CSRF-Token':'bad'})[0],403)
        self.assertEqual(self.call('/api/admin/resolution', {'enabled':True}, self.admin, {'Origin':'http://evil.example'})[0],403)
        for value in ({'steps':True},{'steps':7},{'inferences':0},{'destination':'https://evil.example'}):
            self.assertEqual(self.call('/api/admin/resolution',value,self.admin)[0],400)
        self.server.sessions.slot.acquire()
        try:self.assertEqual(self.call('/api/admin/resolution',{'enabled':True},self.admin)[0],429)
        finally:self.server.sessions.slot.release()
        self.enable()
        self.assertTrue(StateStore(self.directory.name).resolution()['enabled'])

    def test_network_permission_cannot_be_changed_by_proposed_plan(self):
        self.enable()
        self.call('/api/preferences', {'web_mode':'requested'}, self.alice)
        provider = Decisions([{'goal':'general', **search()}])
        self.server.sessions.provider = provider
        tools = self.server.sessions.tools = Mock()
        cid = self.conversation(self.alice)
        self.run_turn(cid,'Ponme al dia sobre NASA')
        self.assertTrue(all(r.purpose == 'chat' for r in provider.requests))
        tools.execute.assert_not_called()

    def test_owned_cancel_during_tool_releases_slot_and_next_turn(self):
        self.enable()
        started, cancelled = threading.Event(), threading.Event()
        def execute(*args):
            started.set(); cancelled.wait(2)
            return {'found':[],'read':[],'errors':['tool_cancelled']}
        tools = Mock(execute=Mock(side_effect=execute), cancel=Mock(side_effect=lambda *_:cancelled.set()))
        self.server.sessions.tools = tools
        provider = self.server.sessions.provider = Decisions([])
        cid = self.conversation(self.alice)
        outcome=[]
        worker=threading.Thread(target=lambda:outcome.extend(self.run_turn(cid,'Busca NASA'))); worker.start()
        self.assertTrue(started.wait(2))
        request = self.server.sessions.active['id']
        self.assertFalse(self.call('/api/cancel',{'request_id':request},self.bob)[1]['cancelled'])
        self.assertFalse(cancelled.is_set())
        self.assertEqual(self.call('/api/cancel',{'request_id':request},self.alice)[0],200)
        worker.join(3); self.assertFalse(worker.is_alive())
        self.assertEqual(outcome[-1]['finish_reason'],'cancelled')
        self.assertFalse(self.server.sessions.slot.locked())
        result=self.call('/api/conversations/'+cid,actor=self.alice)[1]
        self.assertEqual(result['web_runs'][-1]['evidence']['resolution']['reason'],'cancelled')
        self.server.sessions.provider=FakeDeterministicProvider()
        self.run_turn(cid,'Que hora es en Bruselas?')

    def test_legacy_chat_authenticated_persists_owned_trace(self):
        self.enable()
        self.server.sessions.provider=Decisions([judgment()])
        self.server.sessions.tools=Mock(execute=Mock(return_value=page()))
        status,result,_=self.call('/api/chat',{'message':'Busca NASA Artemis'},self.alice)
        self.assertEqual(status,200)
        self.assertIn('NASA anuncia',result['reply'])
        cid=result['navigation']['conversation_id']
        self.assertEqual(self.call('/api/conversations/'+cid,actor=self.bob)[0],404)
        self.assertEqual(self.call('/api/chat',{'message':'Busca NASA Artemis'})[0],401)

    def test_cancel_during_planning_and_next_request_no_abandoned_worker(self):
        self.enable()
        started, cancelled = threading.Event(), threading.Event()
        provider = FakeDeterministicProvider()
        def generate(request):
            started.set(); cancelled.wait(2)
            from jarvis.models.base import ModelResponse
            return ModelResponse('controlled',json.dumps({'goal':'general',**search()}),100,30,'stop')
        provider.generate=Mock(side_effect=generate)
        provider.cancel=Mock(side_effect=lambda *_:cancelled.set())
        self.server.sessions.provider=provider
        self.server.sessions.tools=Mock()
        cid=self.conversation(self.alice); events=[]
        worker=threading.Thread(target=lambda:events.extend(self.run_turn(cid,'Me interesa el proximo viaje espacial')))
        worker.start()
        try:
            self.assertTrue(started.wait(2))
            request=self.server.sessions.active['id']
            self.assertTrue(self.call('/api/cancel',{'request_id':request},self.alice)[1]['cancelled'])
        finally:
            cancelled.set(); worker.join(3)
        self.assertFalse(worker.is_alive())
        self.assertEqual(events[-1]['finish_reason'],'cancelled')
        self.server.sessions.tools.execute.assert_not_called()
        self.assertFalse(self.server.sessions.slot.locked())
        provider.cancel.assert_called_once()
        self.server.sessions.provider=FakeDeterministicProvider()
        self.run_turn(cid,'Que hora es en Bruselas?')


class AdaptivePersistenceTest(unittest.TestCase):
    def test_additive_backup_restore_state_and_fixed_acceptance_cases(self):
        with tempfile.TemporaryDirectory() as d:
            store=StateStore(d); auth=AuthStore(store); auth.bootstrap('admin','synthetic-test-password-2026'); owner=auth.users()[0]['id']
            services=store.services(); preferences=auth.preferences(owner)
            import sqlite3
            store.resolution()
            backup=sqlite3.connect(str(Path(d)/'backup.sqlite3'))
            with store.connect() as db:db.backup(backup)
            backup.close()
            store.update_resolution({'enabled':True,'steps':4})
            self.assertEqual(store.services(),services)
            self.assertEqual(auth.preferences(owner),preferences)
            import shutil
            shutil.copyfile(Path(d)/'backup.sqlite3',store.path)
            self.assertFalse(StateStore(d).resolution()['enabled'])
        corpus=json.loads(Path('config/adaptive-cases.json').read_text())
        self.assertEqual([x['id'] for x in corpus['cases']],list(range(1,21)))
        self.assertIn('Lovaina',corpus['cases'][0]['message'])
