import json
from pathlib import Path
import shutil
import subprocess
import threading
import unicodedata
import unittest
from unittest.mock import Mock
from uuid import uuid4

import test_voice as fixtures
from jarvis.voice.base import VoiceError
from jarvis.voice.segments import complete_segments
from jarvis.voice.service import VoiceService, spoken


CASES = (
    ('Antes. Ejemplo: `Hola. Mundo` no se lee. Esta frase sí.',
     ['Antes.', 'Ejemplo: no se lee.', 'Esta frase sí.']),
    ('Antes. Código:\n```python\nsecreto. No leer.\n```\nDespués sí. El año próximo no.',
     ['Antes.', 'Código: Después sí.', 'El año próximo no.']),
    ('Antes.\n~~~text\nsecreto.\n~~~\nLa mínima es 7,5 °C. No se confirma lluvia.',
     ['Antes.', 'La mínima es 7,5 grados Celsius.', 'No se confirma lluvia.']),
    ('Antes. [La previsión](https://example.org/a(b) "Título ) interno") no confirma lluvia. Año próximo.',
     ['Antes.', 'La previsión no confirma lluvia.', 'Año próximo.']),
    ('Antes. \\`Hola. Mundo\\` sí se lee. Escapado \\[texto\\] y \\*literal\\*.',
     ['Antes.', '`Hola.', 'Mundo` sí se lee.', 'Escapado [texto] y *literal*.']),
    ('Antes. **No** se confirma lluvia. _Mañana_ hará frío.\n![No leer](https://example.org/a). El año próximo.',
     ['Antes.', 'No se confirma lluvia.', 'Mañana hará frío.', 'El año próximo.']),
    ('Antes. ``secreto ` interior.`` Después. [[metadatos.]] El año próximo.',
     ['Antes.', 'Después.', 'El año próximo.']),
    ('Antes. https://example.org/no-leer.\nEl año próximo. <https://example.org/otra> Después sí.',
     ['Antes.', 'El año próximo.', 'Después sí.']),
    ('Antes.\n# Título\nNo llueve.\n- Mañana hará frío.\n+ El año próximo.',
     ['Antes.', 'Título No llueve.', 'Mañana hará frío.', 'El año próximo.']),
    ('Antes.\n    secreto. No leer.\nDespués sí. No se ha confirmado.',
     ['Antes.', 'Después sí.', 'No se ha confirmado.']),
    ('No. No. El año próximo no.', ['No.', 'No.', 'El año próximo no.']),
)


class SpeechMarkdownTest(unittest.TestCase):
    def test_every_character_and_chunk_partition_keeps_published_prefix(self):
        for source, expected in CASES:
            for step in (1, 2, 3, 7, 31):
                with self.subTest(source=source, step=step):
                    previous = []
                    for end in range(step, len(source)+step, step):
                        prefix = source[:end]
                        try:
                            plain = spoken(prefix, maximum=20000, final=False)
                        except VoiceError as error:
                            self.assertEqual(error.code, 'voice_no_readable_text'); plain = ''
                        pieces = complete_segments(plain)
                        self.assertEqual(pieces[:len(previous)], previous)
                        self.assertEqual(expected[:len(pieces)], pieces)
                        previous = pieces
                    self.assertEqual(complete_segments(spoken(source), final=True), expected)

    def test_open_formats_retain_only_uncertain_tail_and_fail_explicitly_at_end(self):
        for tail in ('`secreto. Dentro', '```python\nsecreto.', '[Texto.](https://example.org',
                     '**secreto. Sin cierre', '![imagen', '[[metadatos.', '``secreto ` .', '\\'):
            with self.subTest(tail=tail):
                source = 'Frase estable. Otra parte '+tail
                self.assertEqual(complete_segments(spoken(source, final=False)), ['Frase estable.'])
                with self.assertRaises(VoiceError) as raised:spoken(source)
                self.assertEqual(raised.exception.code, 'voice_markdown_incomplete')
        for text in ('[referencia][id]', '<script>no leer</script>'):
            with self.assertRaises(VoiceError) as raised:spoken(text)
            self.assertEqual(raised.exception.code, 'voice_markdown_unsupported')
        with self.assertRaises(VoiceError) as raised:spoken('Código:\n```python\nx()\n``` texto')
        self.assertEqual(raised.exception.code,'voice_markdown_incomplete')

    def test_limits_and_unicode(self):
        text = unicodedata.normalize('NFD', 'Mañana no: mínima 7,5 °C; 0 %; 18 km/h. El año próximo.')
        self.assertEqual(spoken(text), 'Mañana no: mínima 7,5 grados Celsius; 0 por ciento; 18 kilómetros por hora. El año próximo.')
        for text in ('`'+'x'*65536+'`', '[a'*18+'x'+']'*18):
            with self.assertRaises(VoiceError) as raised:spoken(text)
            self.assertTrue(raised.exception.code.endswith('_limit'))


class StableSpeechApiTest(unittest.TestCase):
    setUp = fixtures.SpeechApiTest.setUp
    stop = fixtures.SpeechApiTest.stop
    call = fixtures.SpeechApiTest.call
    conversation = fixtures.SpeechApiTest.conversation
    voice = fixtures.SpeechApiTest.voice

    def pending(self):
        cid = self.conversation(self.alice)
        repo = self.server.sessions.owned(self.users['alice'])
        _, mid = repo.begin_turn(cid, 'Prueba pública sintética', str(uuid4()))
        self.server.voice.provider = Mock(synthesize=Mock(return_value=fixtures.audio()))
        return cid, mid, repo, f'/api/conversations/{cid}/speech/{mid}'

    def test_http_character_updates_all_published_segments_keep_identity_and_text(self):
        for source, expected in CASES:
            cid, mid, repo, path = self.pending()
            previous, heard = [], []
            for end in range(1, len(source)+1):
                repo.response(mid, unicodedata.normalize('NFD', source[:end]), 'pending')
                status, state, _ = self.call(path, actor=self.alice)
                self.assertEqual(status, 200, state)
                ids = state['segments']; self.assertEqual(ids[:len(previous)], previous)
                for segment in ids[len(previous):]:
                    body = {'request_id':str(uuid4()), 'conversation_id':cid, 'message_id':mid,
                            'segment_index':segment['index'], 'segment_id':segment['id']}
                    self.assertEqual(self.voice(body, self.alice)[0], 200)
                    heard.append(self.server.voice.provider.synthesize.call_args.args[0])
                self.assertEqual(heard, expected[:len(heard)])
                previous = ids
            repo.response(mid, source, 'complete', 'stop')
            status, state, _ = self.call(path, actor=self.alice)
            self.assertEqual(status, 200, state)
            self.assertEqual(state['segments'][:len(previous)], previous)
            for segment, text in zip(state['segments'], expected):
                self.assertEqual(self.voice({'request_id':str(uuid4()), 'conversation_id':cid,
                    'message_id':mid, 'segment_index':segment['index'], 'segment_id':segment['id']},self.alice)[0],200)
                self.assertEqual(self.server.voice.provider.synthesize.call_args.args[0],text)
            self.assertEqual(len(state['segments']), len(expected))
            self.assertEqual(repo.get(cid)['messages'][-1]['content'],source)

    def test_reload_conflicting_source_and_sticky_failure_without_text_mutation(self):
        cid, mid, repo, path = self.pending()
        repo.response(mid,'Mañana no llueve. El año','pending')
        state = self.call(path,actor=self.alice)[1]
        self.server.voice = VoiceService(self.server.sessions, self.server.voice.provider)
        self.assertEqual(self.call(path,actor=self.alice)[1]['segments'], state['segments'])
        repo.response(mid,'Mañana sí llueve. El año','pending')
        status, failure, _ = self.call(path,actor=self.alice)
        self.assertEqual((status,failure['code']),(409,'voice_source_changed'))
        body={'request_id':str(uuid4()),'conversation_id':cid,'message_id':mid,'segment_index':0}
        self.assertEqual(self.voice(body,self.alice)[0],409)
        repo.response(mid,'Mañana no llueve. El año próximo.','complete','stop')
        self.assertEqual(self.call(path,actor=self.alice)[0],409)
        self.assertEqual(repo.get(cid)['messages'][-1]['finish_reason'],'stop')
        self.assertEqual(self.call(f'/api/conversations/{cid}/delete',{},self.alice)[0],200)
        with self.server.store.connect() as db:
            self.assertEqual(db.execute('SELECT COUNT(*) FROM voice_publications WHERE message_id=?',(mid,)).fetchone()[0],0)

    def test_identity_owner_csrf_source_change_during_tts_and_limits(self):
        cid, mid, repo, path = self.pending()
        repo.response(mid,'Mañana no llueve. El año','pending')
        identity=self.call(path,actor=self.alice)[1]['segments'][0]['id']
        body={'request_id':str(uuid4()),'conversation_id':cid,'message_id':mid,'segment_index':0,'segment_id':identity}
        for actor in (self.bob,self.admin):
            self.assertEqual(self.call(path,actor=actor)[0],404)
            self.assertEqual(self.voice(body,actor)[0],404)
        self.assertEqual(self.voice(body,{**self.alice,'X-CSRF-Token':'bad'},headers_only=True)[0],403)
        self.assertEqual(self.voice({**body,'segment_id':'0'*64},self.alice)[0],409)
        self.assertEqual(self.voice({**body,'message_id':2**64},self.alice)[0],400)
        self.server.voice.provider.synthesize.assert_not_called()
        def synthesize(text, deadline, check, cancelled):
            repo.response(mid,'Otro texto. El año','pending');check()
            return fixtures.audio()
        self.server.voice.provider.synthesize.side_effect=synthesize
        self.assertEqual(self.voice(body,self.alice)[0],409)
        self.assertFalse(self.server.voice.slot.locked())
        self.assertEqual(repo.get(cid)['messages'][-1]['content'],'Otro texto. El año')
        cid, mid, repo, path = self.pending()
        repo.response(mid,'`'+'x'*65536+'`','pending')
        self.assertEqual(self.call(path,actor=self.alice)[0],413)
        with self.server.store.connect() as db:
            self.assertLessEqual(len(db.execute('SELECT source FROM voice_publications WHERE message_id=?',(mid,)).fetchone()[0]),65536)

    @unittest.skipUnless(shutil.which('node'), 'Node required for real HTTP speech queue')
    def test_full_queue_uses_real_http_and_reads_each_segment_once(self):
        cid, mid, repo, path = self.pending()
        source='Antes. Ejemplo: `Hola. Mundo` no se lee. [La previsión](https://example.org) no confirma lluvia. El año próximo.'
        expected=['Antes.','Ejemplo: no se lee.','La previsión no confirma lluvia.','El año próximo.']
        started, done = threading.Event(), threading.Event()
        original=self.server.voice.segment_status
        def status(*args):
            result=original(*args);started.set();return result
        self.server.voice.segment_status=status
        repo.response(mid,'','pending')
        def produce():
            if not started.wait(5):return
            for end in range(1,len(source)+1):
                if done.wait(.012):return
                repo.response(mid,source[:end],'pending')
            repo.response(mid,source,'complete','stop')
        worker=threading.Thread(target=produce);worker.start()
        try:
            result=subprocess.run(['node','tests/browser/stable_speech_http.cjs'],cwd=Path(__file__).resolve().parents[1],
                input=json.dumps({'base':f'http://127.0.0.1:{self.server.server_port}', 'path':path,
                                  'conversation':cid,'message':mid,'headers':self.alice}),
                capture_output=True,text=True,timeout=15)
            self.assertEqual(result.returncode,0,result.stdout+result.stderr)
            report=json.loads(result.stdout)
            self.assertEqual(report['played'],[0,1,2,3]);self.assertTrue(report['startedBeforeTerminal'])
            self.assertEqual(report['pendingResources'],0)
            self.assertEqual([call.args[0] for call in self.server.voice.provider.synthesize.call_args_list],expected)
        finally:
            done.set();worker.join(3)
        self.assertFalse(worker.is_alive())
        self.assertEqual(repo.get(cid)['messages'][-1]['content'],source)

    def test_segment_tts_failure_and_cancel_do_not_cancel_or_rewrite_text(self):
        cid, mid, repo, path = self.pending()
        repo.response(mid,'Primera frase. La segunda','pending')
        identity=self.call(path,actor=self.alice)[1]['segments'][0]['id']
        body={'request_id':str(uuid4()),'conversation_id':cid,'message_id':mid,'segment_index':0,'segment_id':identity}
        self.server.voice.provider.synthesize.side_effect=VoiceError('voice_unavailable')
        self.assertEqual(self.voice(body,self.alice)[0],503)
        self.assertEqual(repo.get(cid)['messages'][-1]['status'],'pending')
        started=threading.Event()
        def synthesize(text, deadline, check, cancelled):
            started.set()
            while not cancelled.wait(.01):check()
            raise VoiceError('voice_cancelled',409)
        self.server.voice.provider.synthesize.side_effect=synthesize
        results=[]
        worker=threading.Thread(target=lambda:results.append(self.voice(body,self.alice)));worker.start()
        try:
            self.assertTrue(started.wait(2))
            self.assertFalse(self.call('/api/voice/cancel',{'request_id':body['request_id']},self.bob)[1]['cancelled'])
            self.assertTrue(self.call('/api/voice/cancel',{'request_id':body['request_id']},self.alice)[1]['cancelled'])
        finally:
            self.server.voice.cancel(self.users['alice']);worker.join(3)
        self.assertFalse(worker.is_alive());self.assertEqual(results[0][0],409)
        self.assertFalse(self.server.voice.slot.locked())
        final='Primera frase. La segunda continúa sin alteración.'
        repo.response(mid,final,'complete','stop')
        self.assertEqual(self.call(path,actor=self.alice)[0],200)
        self.assertEqual(repo.get(cid)['messages'][-1]['content'],final)
