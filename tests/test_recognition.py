import base64
import io
from pathlib import Path
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from unittest.mock import Mock, patch
from uuid import uuid4
import wave

import test_multiuser as fixtures
from jarvis.recognition.base import RecognitionError, Transcript
from jarvis.recognition.service import RecognitionService
from jarvis.recognition.whisper import Whisper, audio_duration


def wav(seconds=.5, silence=False):
    output = io.BytesIO()
    with wave.open(output,'wb') as file:
        file.setnchannels(1); file.setsampwidth(2); file.setframerate(16000)
        file.writeframes((b'\0\0' if silence else b'\x00\x20')*int(seconds*16000))
    return output.getvalue()


class RecognitionApiTest(unittest.TestCase):
    setUp = fixtures.MultiuserTest.setUp
    stop = fixtures.MultiuserTest.stop
    call = fixtures.MultiuserTest.call
    conversation = fixtures.MultiuserTest.conversation

    def body(self):
        return {'request_id':str(uuid4()),'conversation_id':self.conversation(self.alice),
                'audio':base64.b64encode(wav()).decode('ascii')}

    def test_owner_origin_csrf_revocation_and_no_automatic_chat_or_retention(self):
        body = self.body()
        provider = self.server.recognition.provider = Mock(transcribe=Mock(return_value=Transcript('Mañana, año, mínima: no ocho, dos.',.1,.5)))
        before = self.call('/api/conversations/'+body['conversation_id'],actor=self.alice)[1]
        self.assertEqual(self.call('/api/recognition',body,self.bob)[0],404)
        self.assertEqual(self.call('/api/recognition',body,self.admin)[0],404)
        self.assertEqual(self.call('/api/recognition',body,{**self.alice,'Origin':'http://evil.example'},headers_only=True)[0],403)
        self.assertEqual(self.call('/api/recognition',body,{**self.alice,'X-CSRF-Token':'bad'},headers_only=True)[0],403)
        status,result,_ = self.call('/api/recognition',body,self.alice)
        self.assertEqual(status,200)
        self.assertIn('año',result['text'])
        self.assertEqual(self.call('/api/conversations/'+body['conversation_id'],actor=self.alice)[1],before)
        self.assertEqual(provider.transcribe.call_count,1)
        self.call('/api/logout',{},self.alice)
        self.assertEqual(self.call('/api/recognition',body,self.alice,headers_only=True)[0],401)

    def test_silence_invalid_duration_upload_and_missing_capability(self):
        body = self.body()
        for raw,status in ((wav(silence=True),422),(wav(.01),413),(b'not wav',413),(wav(30.1),413)):
            self.assertEqual(self.call('/api/recognition',{**body,'audio':base64.b64encode(raw).decode()},self.alice)[0],status)
        self.assertEqual(self.call('/api/recognition',{**body,'audio':'not-base64!'},self.alice)[0],400)
        self.assertEqual(self.call('/api/recognition',body,self.alice)[0],503)
        self.assertEqual(self.call('/api/recognition',{**body,'url':'https://example.org'},self.alice)[0],400)
        # Larger than the ordinary 64KiB JSON ceiling, but only on the audio endpoint.
        self.server.recognition.provider=Mock(transcribe=Mock(return_value=Transcript('No.',.1,3)))
        body['audio']=base64.b64encode(wav(3)).decode()
        self.assertEqual(self.call('/api/recognition',body,self.alice)[0],200)
        self.assertEqual(self.call('/api/voice',body,self.alice)[0],413)

    def test_single_slot_cancel_isolation_and_recovery(self):
        body=self.body(); started=threading.Event(); results=[]
        def transcribe(raw,deadline,check,cancel):
            started.set()
            while not cancel.wait(.01):
                check()
            raise RecognitionError('recognition_cancelled',409)
        self.server.recognition.provider=Mock(transcribe=Mock(side_effect=transcribe))
        worker=threading.Thread(target=lambda:results.append(self.call('/api/recognition',body,self.alice)))
        worker.start()
        try:
            self.assertTrue(started.wait(2))
            self.assertFalse(self.call('/api/recognition/cancel',{'request_id':body['request_id']},self.bob)[1]['cancelled'])
            self.assertEqual(self.call('/api/recognition',{**body,'request_id':str(uuid4())},self.alice)[0],429)
            self.assertTrue(self.call('/api/recognition/cancel',{'request_id':body['request_id']},self.alice)[1]['cancelled'])
        finally:
            self.server.recognition.cancel(self.users['alice']); worker.join(3)
        self.assertFalse(worker.is_alive()); self.assertFalse(self.server.recognition.slot.locked())
        self.assertEqual(results[0][0],409)
        self.server.recognition.provider=Mock(transcribe=Mock(return_value=Transcript('No.',.1,.5)))
        self.assertEqual(self.call('/api/recognition',{**body,'request_id':str(uuid4())},self.alice)[0],200)

    def test_disable_account_stops_transcription(self):
        body=self.body(); started=threading.Event(); results=[]
        def transcribe(raw,deadline,check,cancel):
            started.set()
            while not cancel.wait(.01):
                check()
            raise RecognitionError('recognition_cancelled',409)
        self.server.recognition.provider=Mock(transcribe=Mock(side_effect=transcribe))
        worker=threading.Thread(target=lambda:results.append(self.call('/api/recognition',body,self.alice)))
        worker.start()
        try:
            self.assertTrue(started.wait(2))
            self.assertEqual(self.call('/api/admin/users/'+self.users['alice'],{'enabled':False},self.admin)[0],200)
        finally:
            self.server.recognition.cancel(self.users['alice']); worker.join(3)
        self.assertFalse(worker.is_alive());self.assertFalse(self.server.recognition.slot.locked())
        self.assertNotEqual(results[0][0],200)

    def test_both_llm_adapters_are_not_called_for_recognition(self):
        from jarvis.models.local import LocalProvider
        body=self.body()
        self.server.recognition.provider=Mock(transcribe=Mock(return_value=Transcript('No ocho, dos.',.1,.5)))
        before=self.server.sessions.owned(self.users['alice']).get(body['conversation_id'])
        for profile in ('qwen2.5-1.5b-instruct-q4_k_m','qwen35-4b-hauhaucs-q4km'):
            provider=LocalProvider(profile_id=profile)
            provider.stream=Mock();provider.generate=Mock()
            self.server.sessions.provider=provider
            self.assertEqual(self.call('/api/recognition',{**body,'request_id':str(uuid4())},self.alice)[0],200)
            provider.stream.assert_not_called();provider.generate.assert_not_called()
        self.assertEqual(before,self.server.sessions.owned(self.users['alice']).get(body['conversation_id']))


class RecognitionAdapterTest(unittest.TestCase):
    def test_audio_validation(self):
        self.assertEqual(audio_duration(wav()),.5)
        with self.assertRaises(RecognitionError): audio_duration(wav(silence=True))

    def test_missing_or_altered_artifacts_never_spawn(self):
        with tempfile.TemporaryDirectory() as directory,patch('jarvis.recognition.whisper.subprocess.Popen') as popen:
            engine=Whisper(directory,str(Path(directory)/'whisper-cli'))
            for changed in (False,True):
                if changed:
                    (Path(directory)/'cpu-audit.json').write_text('{}')
                with self.assertRaises(RecognitionError):
                    engine.transcribe(wav(),time.monotonic()+1,lambda:None,threading.Event())
            popen.assert_not_called()

    def test_cancel_timeout_failure_reaps_child_and_cleans_audio(self):
        real=subprocess.Popen; children=[];mode=['slow']
        def launch(command,**kwargs):
            child=real([sys.executable,str(Path(__file__).parent/'fixtures/recognition_child.py'),mode[0],*command[command.index('--model'):]],**kwargs)
            children.append(child);return child
        before=set(Path(tempfile.gettempdir()).glob('jarvis-recognition-*'))
        with patch.object(Whisper,'verify',return_value=Path('verified.bin')),patch('jarvis.recognition.whisper.subprocess.Popen',side_effect=launch):
            engine=Whisper('.')
            with self.assertRaises(RecognitionError) as error:
                engine.transcribe(wav(),time.monotonic()+.1,lambda:None,threading.Event())
            self.assertEqual(error.exception.code,'recognition_timeout')
            cancelled=threading.Event();cancelled.set()
            with self.assertRaises(RecognitionError) as error:
                engine.transcribe(wav(),time.monotonic()+1,lambda:None,cancelled)
            self.assertEqual(error.exception.code,'recognition_cancelled')
            cancelled.clear()
            timer=threading.Timer(.1,cancelled.set);timer.start()
            try:
                with self.assertRaises(RecognitionError) as error:
                    engine.transcribe(wav(),time.monotonic()+2,lambda:None,cancelled)
                self.assertEqual(error.exception.code,'recognition_cancelled')
            finally:
                timer.cancel();timer.join()
            for value in ('fail','ok'):
                mode[0]=value
                if value=='fail':
                    with self.assertRaises(RecognitionError):engine.transcribe(wav(),time.monotonic()+2,lambda:None,threading.Event())
                else:
                    result=engine.transcribe(wav(),time.monotonic()+2,lambda:None,threading.Event())
                    self.assertIn('año',result.text)
        self.assertTrue(all(c.poll() is not None for c in children))
        self.assertEqual(before,set(Path(tempfile.gettempdir()).glob('jarvis-recognition-*')))
