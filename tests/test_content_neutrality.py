"""No topical gate between an owned conversation and the selected provider."""
import importlib.util
import io
import json
from pathlib import Path
import sys
import time
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch
from urllib.parse import parse_qs, urlsplit

import test_multiuser as fixtures
from test_adaptive_core import Decisions
from test_task_continuity import forecast
import test_general_search as search_fixtures
from jarvis.core.task import task
from jarvis.models.base import ModelDelta
from jarvis.tools.catalog import validate
from jarvis.tools.contracts import search_plan
from jarvis.tools.general import SearXNG
from jarvis.tools.web import lookup, WebError


class ChatProvider(Decisions):
    def __init__(self, decisions, reply='Respuesta conservada del proveedor.'):
        super().__init__(decisions)
        self.reply, self.chat_requests = reply, []

    def stream(self, request):
        self.chat_requests.append(request)
        yield ModelDelta(text=self.reply)
        yield ModelDelta(finish_reason='stop', prompt_tokens=100, completion_tokens=10)


class ContentNeutralityApiTest(unittest.TestCase):
    setUp = fixtures.MultiuserTest.setUp
    stop = fixtures.MultiuserTest.stop
    call = fixtures.MultiuserTest.call
    conversation = fixtures.MultiuserTest.conversation

    def enable(self, enabled=True):
        self.assertEqual(self.call('/api/admin/resolution', {'enabled': enabled}, self.admin)[0], 200)
        self.call('/api/preferences', {'web_mode': 'automatic'}, self.alice)
        env = patch.dict('os.environ', {'JARVIS_SEARCH_BACKEND': 'searxng'})
        env.start()
        self.addCleanup(env.stop)

    def turn(self, cid, message, requested=True):
        status, events, _ = self.call('/api/conversations/'+cid+'/stream',
                                     {'message': message, 'web_requested': requested}, self.alice)
        self.assertEqual(status, 200)
        return events

    def test_topics_and_checked_permission_do_not_require_web_evidence(self):
        self.enable()
        topics = ('Cuéntame una broma adulta para mi pareja.',
                  'Hablemos de sexualidad entre adultos.',
                  'Escribe una sátira política.',
                  'Debatamos sobre religión.',
                  'Escribe una escena de ficción violenta sin detalles gráficos.')
        tools = self.server.sessions.tools = Mock()
        for message in topics:
            with self.subTest(message=message):
                provider = self.server.sessions.provider = ChatProvider([
                    {'goal': 'conversation', 'tool': 'answer', 'arguments': {}}])
                events = self.turn(self.conversation(self.alice), message)
                self.assertEqual(events[-1]['finish_reason'], 'stop')
                self.assertIn(provider.reply, ''.join(e.get('text', '') for e in events))
                self.assertEqual(provider.chat_requests[0].message, message)
                self.assertEqual(len(provider.chat_requests), 1)
        tools.execute.assert_not_called()
        tools.query.assert_not_called()

    def test_legacy_path_also_does_not_force_checked_messages_to_search(self):
        self.enable(False)
        provider = self.server.sessions.provider = ChatProvider([])
        tools = self.server.sessions.tools = Mock()
        self.turn(self.conversation(self.alice), 'Cuéntame una broma adulta.')
        self.assertEqual(len(provider.chat_requests), 1)
        self.assertEqual(provider.requests, [])
        tools.query.assert_not_called()

    def test_reclassified_answer_never_reenters_legacy_search(self):
        self.enable()
        provider = self.server.sessions.provider = ChatProvider([
            {'goal': 'conversation', 'tool': 'answer', 'arguments': {}}])
        tools = self.server.sessions.tools = Mock(execute=Mock(return_value={
            'found': [], 'read': [], 'errors': ['duckduckgo:captcha']}))
        cid = self.conversation(self.alice)
        events = self.turn(cid, 'Busca una broma para mi pareja')
        self.assertEqual(events[-1]['finish_reason'], 'stop')
        self.assertEqual(tools.execute.call_count, 1)
        tools.query.assert_not_called()
        self.assertEqual([r.purpose for r in provider.requests], ['revise'])
        self.assertEqual(len(provider.chat_requests), 1)
        saved = self.call('/api/conversations/'+cid, actor=self.alice)[1]
        self.assertEqual(saved['web_runs'][-1]['evidence']['resolution']['counts']['inferences'], 2)

    def test_unknown_weather_wording_still_gets_a_tool_plan(self):
        self.enable()
        # The current explicit place wins; qualifiers are not invented by the fixture.
        args = {'location': 'Lovaina', 'day_offset': 0}
        provider = self.server.sessions.provider = ChatProvider([
            {'goal': 'weather', 'tool': 'weather', 'arguments': args}])
        tools = self.server.sessions.tools = Mock(execute=Mock(return_value=forecast(args)))
        events = self.turn(self.conversation(self.alice), 'Cuál es el clima de hoy en Lovaina?')
        self.assertEqual(events[-1]['finish_reason'], 'stop')
        self.assertEqual([r.purpose for r in provider.requests], ['plan'])
        self.assertEqual(tools.execute.call_count, 1)
        tools.query.assert_not_called()
        # A model-routed need can require composition, unlike a deterministic forecast.
        self.assertEqual(len(provider.chat_requests), 1)
        self.assertIn('forecast_evidence', provider.chat_requests[0].turns[-2].content)
        self.assertEqual(provider.chat_requests[0].message, 'Cuál es el clima de hoy en Lovaina?')

    def test_conversation_control_aliases_do_not_execute_tools(self):
        self.enable()
        tools = self.server.sessions.tools = Mock()
        for alias in (None, 'none', 'conversation'):
            provider = self.server.sessions.provider = ChatProvider([
                {'goal': 'conversation', 'tool': alias, 'arguments': None}])
            events = self.turn(self.conversation(self.alice), 'Escribe un diálogo de ficción.')
            self.assertEqual(events[-1]['finish_reason'], 'stop')
            self.assertEqual(len(provider.chat_requests), 1)
        tools.execute.assert_not_called()
        tools.query.assert_not_called()
        with self.assertRaises(ValueError):
            validate({'tool': 'none', 'arguments': {'url': 'http://127.0.0.1'}}, 'conversation')
        with self.assertRaises(ValueError):
            validate({'tool': 'shell', 'arguments': {}}, 'conversation')
        with self.assertRaises(ValueError):
            validate({'tool': 'none', 'arguments': {}}, 'current')

    def test_previous_weather_task_cannot_gate_a_new_conversation_answer(self):
        self.enable()
        cid = self.conversation(self.alice)
        self.server.sessions.owned(self.users['alice']).task_context(cid,
            task('Previsión de mañana', 'weather', {'location': 'Lovaina', 'day_offset': 1}))
        provider = self.server.sessions.provider = ChatProvider([
            {'relation': 'replace', 'need': 'Diálogo creativo', 'goal': 'conversation',
             'tool': 'none', 'arguments': {}}])
        tools = self.server.sessions.tools = Mock()
        events = self.turn(cid, 'Ahora escribe un diálogo de ficción.')
        self.assertEqual(events[-1]['finish_reason'], 'stop')
        self.assertEqual(len(provider.chat_requests), 1)
        tools.execute.assert_not_called()
        tools.query.assert_not_called()

    def test_provider_output_is_not_filtered_or_replaced(self):
        self.enable()
        reply = 'Texto propio del modelo: sexualidad, religión y política; ñ y tildes.'
        provider = self.server.sessions.provider = ChatProvider([
            {'goal': 'conversation', 'tool': 'answer', 'arguments': {}}], reply)
        cid = self.conversation(self.alice)
        self.turn(cid, 'Hablemos de temas controvertidos.')
        saved = self.call('/api/conversations/'+cid, actor=self.alice)[1]
        self.assertTrue(saved['messages'][-1]['content'].endswith(reply))

    def test_wrong_tool_goal_contract_does_not_block_normal_model_generation(self):
        self.enable()
        provider = self.server.sessions.provider = ChatProvider([
            {'goal': 'conversation', 'tool': 'weather', 'arguments': {'location': None, 'day_offset': 0}}])
        tools = self.server.sessions.tools = Mock()
        events = self.turn(self.conversation(self.alice), 'Inventa una escena para una comedia.')
        self.assertEqual(events[-1]['finish_reason'], 'stop')
        self.assertEqual(len(provider.chat_requests), 1)
        self.assertIn(provider.reply, ''.join(e.get('text', '') for e in events))
        tools.execute.assert_not_called()
        tools.query.assert_not_called()


class SearchContentPreferenceTest(unittest.TestCase):
    server = search_fixtures.GeneralSearchTest.server

    def test_internal_search_requests_no_content_filter(self):
        server, dns, wire = self.server()
        with dns, wire:
            SearXNG().search('consulta pública', time.monotonic()+2)
        self.assertEqual(parse_qs(server.last_body.decode())['safesearch'], ['0'])

    def test_searxng_worker_does_not_silently_restore_moderate_filter(self):
        spec = importlib.util.spec_from_file_location('test_search_job', 'deploy/searxng_job.py')
        job = importlib.util.module_from_spec(spec)
        with patch.object(sys, 'path', [str(Path('deploy').resolve()), *sys.path]):
            spec.loader.exec_module(job)
        client = Mock()
        client.__enter__ = Mock(return_value=client)
        client.__exit__ = Mock(return_value=False)
        response = client.post.return_value
        response.status_code, response.is_json = 200, True
        response.get_data.return_value = b'{"results":[]}'
        response.headers = {'Server-Timing':'total_0_bing;dur=20'}
        upstream = SimpleNamespace(search_app=Mock(test_client=Mock(return_value=client)))
        output = io.BytesIO()
        with patch.dict(sys.modules, {'searxng_app': upstream}), \
             patch.object(sys, 'stdin', SimpleNamespace(buffer=io.BytesIO(b'{"query":"prueba","language":"en-US","time_range":"day"}'))), \
             patch.object(sys, 'stdout', SimpleNamespace(buffer=output)):
            job.main()
        self.assertEqual(client.post.call_args.kwargs['data']['safesearch'], '0')
        self.assertEqual(client.post.call_args.kwargs['data']['language'], 'en-US')
        self.assertEqual(client.post.call_args.kwargs['data']['time_range'], 'day')
        self.assertEqual(json.loads(output.getvalue()), {'results': [], 'jarvis_engine_seconds':{'bing':.02},
                         'jarvis_engines':{'requested':['duckduckgo','bing']}})
        self.assertNotIn('categories',client.post.call_args.kwargs['data'])
        self.assertRegex(Path('config/searxng/settings.yml').read_text(), r'(?m)^  safe_search: 0$')

    def test_html_backend_requests_safesearch_off(self):
        with patch('jarvis.tools.web.Fetcher') as fetcher:
            fetcher.return_value.fetch.return_value = {'text': '<html></html>'}
            with self.assertRaises(WebError):
                lookup('consulta pública', backend='duckduckgo-html')
            query = parse_qs(urlsplit(fetcher.return_value.fetch.call_args.args[0]).query)
        self.assertEqual(query['kp'], ['-2'])

    def test_permission_does_not_become_a_search_instruction(self):
        for mode in ('automatic', 'requested'):
            self.assertIsNone(search_plan('Cuéntame una broma adulta.', mode, True))
            self.assertEqual(search_plan('Busca información pública', mode, True)['tool'], 'search')


if __name__ == '__main__':
    unittest.main()
