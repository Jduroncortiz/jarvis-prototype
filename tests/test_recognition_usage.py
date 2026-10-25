import os
import subprocess
import sys
import threading
import time
import unittest
from pathlib import Path
from unittest.mock import patch

from jarvis.recognition.base import RecognitionError
from jarvis.recognition.usage import ChildUsage
from jarvis.recognition.whisper import Whisper
from test_recognition import wav
import test_recognition as fixtures


class UsageTest(unittest.TestCase):
    @unittest.skipUnless(sys.platform=='linux','Linux waitid owns the final sample')
    def test_cancellation_does_not_use_popen_kill_implicit_poll_reap(self):
        child=subprocess.Popen([sys.executable,'-c','import time;time.sleep(20)'])
        usage=ChildUsage(child)
        try:
            with patch.object(child,'kill',side_effect=AssertionError('implicit_poll_reaps_before_sample')):
                usage.reap()
        finally:
            usage.reap()
        self.assertTrue(usage.document()['child_cpu_final'])
        self.assertEqual(usage.document()['signal'],9)

    def test_available_zero_is_distinct_from_missing_sample(self):
        child=subprocess.Popen([sys.executable,'-c','pass'])
        usage=ChildUsage(child)
        def zero():
            usage.cpu=(0.0,0.0)
            return True
        try:
            with patch.object(usage,'sample',side_effect=zero):
                while usage.poll() is None:time.sleep(.01)
        finally:usage.reap()
        self.assertEqual(usage.document()['child_cpu_seconds'],0.0)
        self.assertNotEqual(usage.document()['child_cpu_sample_status'],'unavailable')

    def test_unavailable_sample_is_not_zero_or_falsely_final(self):
        child=subprocess.Popen([sys.executable,'-c','pass'])
        usage=ChildUsage(child)
        try:
            with patch.object(usage,'sample',return_value=False):
                while usage.poll() is None: time.sleep(.01)
        finally: usage.reap()
        row=usage.document()
        self.assertIsNone(row['child_cpu_seconds'])
        self.assertFalse(row['child_cpu_final'])
        self.assertEqual(row['child_cpu_sample_status'],'unavailable')

    def test_already_reaped_child_stops_wall_clock_without_inventing_final_sample(self):
        child=subprocess.Popen([sys.executable,'-c','pass'])
        usage=ChildUsage(child)
        child.wait()  # Reproduce an external poll/reap, not an attributed CPU cause.
        usage.poll()
        first=usage.document()
        time.sleep(.03)
        usage.reap()
        second=usage.document()
        self.assertEqual(first['child_wall_seconds'],second['child_wall_seconds'])
        self.assertFalse(second['child_cpu_final'])
        self.assertIsNone(second['child_cpu_seconds'])
        self.assertEqual(second['child_cpu_sample_reason'],'child_already_reaped')

    def test_child_wall_exit_and_no_global_cpu_attribution(self):
        child=subprocess.Popen([sys.executable,'-c','import time;time.sleep(.1)'])
        usage=ChildUsage(child)
        try:
            while usage.poll() is None: time.sleep(.01)
        finally: usage.reap()
        row=usage.document()
        self.assertEqual(row['exit_code'],0)
        self.assertGreaterEqual(row['child_wall_seconds'],.1)
        if usage.linux:
            self.assertTrue(row['child_cpu_final'])
            self.assertIsInstance(row['child_cpu_seconds'],float)
        else:
            self.assertIsNone(row['child_cpu_seconds'])

    @unittest.skipUnless(sys.platform=='linux','Linux per-child /proc evidence')
    def test_cpu_burn_and_forced_signal_recorded_without_diagnosing_cause(self):
        child=subprocess.Popen([sys.executable,'-c',
            'import time;end=time.process_time()+.2\nwhile time.process_time()<end:pass\ntime.sleep(20)'])
        usage=ChildUsage(child)
        deadline=time.monotonic()+5
        try:
            while (usage.cpu is None or sum(usage.cpu)<.15) and time.monotonic()<deadline:
                usage.poll();time.sleep(.01)
            usage.reap()
        finally: usage.reap()
        row=usage.document()
        self.assertEqual(row['signal'],9)
        self.assertTrue(row['child_cpu_final'])
        self.assertGreaterEqual(row['child_cpu_seconds'],.15)
        self.assertLess(row['child_cpu_seconds'],2)
        self.assertNotIn('cause',row)

    def test_whisper_failure_exposes_only_owned_child_metrics_and_reaps(self):
        original=subprocess.Popen
        children=[]
        def launch(command,**kwargs):
            child=original([sys.executable,str(Path(__file__).parent/'fixtures/recognition_child.py'),'fail',
                            *command[command.index('--model'):]],**kwargs)
            children.append(child)
            return child
        with patch.object(Whisper,'verify',return_value=Path('verified.bin')), \
             patch('jarvis.recognition.whisper.subprocess.Popen',side_effect=launch):
            with self.assertRaises(RecognitionError) as failure:
                Whisper('.').transcribe(wav(),time.monotonic()+2,lambda:None,threading.Event())
        metrics=failure.exception.metrics
        self.assertEqual(failure.exception.code,'recognition_failed')
        self.assertNotEqual(metrics['exit_code'],0)
        self.assertGreater(metrics['child_wall_seconds'],0)
        self.assertEqual(metrics['threads'],2)
        self.assertTrue(all(c.poll() is not None for c in children))
        self.assertNotIn('text',metrics)


class UsageApiTest(unittest.TestCase):
    setUp=fixtures.RecognitionApiTest.setUp
    stop=fixtures.RecognitionApiTest.stop
    call=fixtures.RecognitionApiTest.call
    conversation=fixtures.RecognitionApiTest.conversation
    body=fixtures.RecognitionApiTest.body

    def test_failure_metrics_require_owner_cookie_csrf_and_do_not_create_chat(self):
        from unittest.mock import Mock
        body=self.body()
        provider=self.server.recognition.provider=Mock()
        provider.transcribe.side_effect=RecognitionError('recognition_failed',metrics={
            'exit_code':-9,'child_cpu_seconds':12.3,'child_wall_seconds':8,'child_cpu_final':True})
        self.assertEqual(self.call('/api/recognition',body,self.bob)[0],404)
        self.assertEqual(self.call('/api/recognition',body,self.admin)[0],404)
        provider.transcribe.assert_not_called()
        self.assertEqual(self.call('/api/recognition',body,{**self.alice,'X-CSRF-Token':'bad'},headers_only=True)[0],403)
        status,result,_=self.call('/api/recognition',body,self.alice)
        self.assertEqual(status,503)
        self.assertEqual(result['metrics']['exit_code'],-9)
        self.assertEqual(result['code'],'recognition_failed')
        self.assertEqual(self.call('/api/conversations/'+body['conversation_id'],actor=self.alice)[1]['messages'],[])
        self.assertFalse(self.server.recognition.slot.locked())
