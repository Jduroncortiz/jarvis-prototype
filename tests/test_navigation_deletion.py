import threading
import unittest
from jarvis.models.errors import ModelBusy
import test_multiuser as fixtures


class NavigationDeletionTest(unittest.TestCase):
    setUp = fixtures.MultiuserTest.setUp
    stop = fixtures.MultiuserTest.stop
    call = fixtures.MultiuserTest.call
    conversation = fixtures.MultiuserTest.conversation

    def test_inactive_delete_while_other_generation_and_scoped_audio(self):
        active = self.conversation(self.alice)
        other = self.conversation(self.alice)
        owner = self.users['alice']
        generation = {'id':'run', 'conversation':active, 'owner':owner, 'cancel':threading.Event()}
        self.server.sessions.active = generation
        self.server.sessions.slot.acquire()
        self.addCleanup(self.server.sessions.slot.release)
        for service in (self.server.voice, self.server.recognition):
            service.active = {'owner':owner, 'id':'audio', 'conversation':active, 'cancel':threading.Event()}
        self.assertEqual(self.call('/api/conversations/'+other+'/delete', {}, self.alice)[0], 200)
        self.assertFalse(generation['cancel'].is_set())
        for service in (self.server.voice, self.server.recognition):
            self.assertFalse(service.active['cancel'].is_set())
        self.assertEqual(self.call('/api/conversations/'+active+'/delete', {}, self.alice)[0], 429)
        self.assertFalse(generation['cancel'].is_set())
        self.assertEqual(self.call('/api/conversations/'+active, actor=self.bob)[0], 404)

    def test_delete_cancels_only_matching_conversation_owner_after_success(self):
        cid = self.conversation(self.alice)
        for service in (self.server.voice, self.server.recognition):
            service.active = {'owner':self.users['alice'], 'id':'audio', 'conversation':cid, 'cancel':threading.Event()}
        self.assertEqual(self.call('/api/conversations/'+cid+'/delete', {}, self.bob)[0], 404)
        self.assertFalse(self.server.voice.active['cancel'].is_set())
        self.assertEqual(self.call('/api/conversations/'+cid+'/delete', {}, self.alice)[0], 200)
        self.assertTrue(self.server.voice.active['cancel'].is_set())
        self.assertTrue(self.server.recognition.active['cancel'].is_set())
