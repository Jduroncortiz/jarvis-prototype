import unicodedata
import unittest
from unittest.mock import Mock
from uuid import uuid4
from jarvis.voice.segments import complete_segments
from jarvis.voice.service import spoken
import test_voice as fixtures


class VoiceSegmentsTest(unittest.TestCase):
    setUp=fixtures.SpeechApiTest.setUp
    stop=fixtures.SpeechApiTest.stop
    call=fixtures.SpeechApiTest.call
    conversation=fixtures.SpeechApiTest.conversation
    voice=fixtures.SpeechApiTest.voice
    def test_open_inline_code_cannot_publish_or_change_a_segment_http(self):
        cid=self.conversation(self.alice);repo=self.server.sessions.owned(self.users['alice'])
        _,mid=repo.begin_turn(cid,'Ejemplo inocuo','markdown')
        provider=self.server.voice.provider=Mock(synthesize=Mock(return_value=fixtures.audio()))
        body={'request_id':str(uuid4()),'conversation_id':cid,'message_id':mid,'segment_index':0}
        repo.response(mid,'Ejemplo: `Hola. Mundo','pending')
        self.assertEqual(self.voice(body,self.alice)[0],409)
        provider.synthesize.assert_not_called()
        final='Ejemplo: `Hola. Mundo` no se lee. Esta frase sí.'
        repo.response(mid,final,'complete','stop')
        self.assertEqual(self.voice(body,self.alice)[0],200)
        self.assertEqual(provider.synthesize.call_args.args[0],'Ejemplo: no se lee.')
        self.assertEqual(self.voice({**body,'segment_index':1},self.alice)[0],200)
        self.assertEqual(provider.synthesize.call_args.args[0],'Esta frase sí.')
        self.assertEqual(repo.get(cid)['messages'][-1]['content'],final)

    def test_pending_sentences_are_authorized_stable_and_not_arbitrary_text(self):
        cid=self.conversation(self.alice);repo=self.server.sessions.owned(self.users['alice'])
        _,mid=repo.begin_turn(cid,'Una respuesta de prueba','segments')
        text='No se ha confirmado lluvia. La mínima'
        repo.response(mid,unicodedata.normalize('NFD',text),'pending')
        provider=self.server.voice.provider=Mock(synthesize=Mock(return_value=fixtures.audio()))
        path=f'/api/conversations/{cid}/speech/{mid}'
        self.assertEqual(self.call(path,actor=self.alice)[1]['segment_count'],1)
        for actor in (self.bob,self.admin):self.assertEqual(self.call(path,actor=actor)[0],404)
        body={'request_id':str(uuid4()),'conversation_id':cid,'message_id':mid,'segment_index':0}
        self.assertEqual(self.voice(body,self.alice)[0],200)
        self.assertEqual(provider.synthesize.call_args.args[0],'No se ha confirmado lluvia.')
        self.assertEqual(self.voice({**body,'segment_index':1},self.alice)[0],409)
        self.assertEqual(self.voice({**body,'text':'arbitrary client text'},self.alice)[0],400)
        self.assertEqual(self.voice({**body,'segment_index':True},self.alice)[0],400)
        repo.response(mid,text+' es de 7,5 °C. El año próximo no está confirmado.','complete','stop')
        self.assertEqual(self.call(path,actor=self.alice)[1]['segment_count'],3)
        self.assertEqual(self.voice({**body,'segment_index':2},self.alice)[0],200)
        self.assertIn('año',provider.synthesize.call_args.args[0]);self.assertNotIn(' ano ',provider.synthesize.call_args.args[0])
        self.assertEqual(repo.get(cid)['messages'][-1]['content'],text+' es de 7,5 °C. El año próximo no está confirmado.')

    def test_complete_boundaries_preserve_decimal_units_negation_and_code_exclusion(self):
        text=spoken('Respuesta del modelo (sin verificación externa):\nEl Dr. Pérez dice: no. Mínima 7,5 °C.\n```python\nprint("No leer.")\n```\nEl año próximo no se ha confirmado.', 'es')
        pieces=complete_segments(text,final=True)
        self.assertEqual(pieces[0],'El Dr. Pérez dice: no.')
        self.assertIn('7,5 grados Celsius',pieces[1])
        self.assertIn('año',pieces[2]);self.assertNotIn('print',' '.join(pieces))
        self.assertEqual(complete_segments('Sí. Todavía'),['Sí.'])
        self.assertEqual(complete_segments('No se ha confirmado'),[])
        self.assertEqual(complete_segments('No se ha confirmado.',final=False),[])
        self.assertEqual(complete_segments('No se ha confirmado.',final=True),['No se ha confirmado.'])
        self.assertEqual(complete_segments('The minimum is 7.5 degrees. Next sentence'),['The minimum is 7.5 degrees.'])
