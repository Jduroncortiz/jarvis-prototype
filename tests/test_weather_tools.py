from datetime import datetime, timezone
from http.server import ThreadingHTTPServer
import tempfile
import threading
import time
import unittest
from unittest.mock import Mock, patch

from jarvis.auth import AuthStore
from jarvis.conversations import ConversationNotFound
from jarvis.core.sessions import Sessions
from jarvis.models.fake import FakeDeterministicProvider
from jarvis.state import StateStore
from jarvis.tools.execution import Cache, Cancellation, Engine
from jarvis.tools.service import Handler
from jarvis.tools.weather import Weather, weather_plan, FIELDS
from jarvis.tools.web import Fetcher, WebError
from test_web_deadline import transport, TOLERANCE

GEO = {'id': 2800866, 'name': 'Bruselas', 'latitude': 50.85, 'longitude': 4.35, 'timezone': 'Europe/Brussels',
       'country': 'Belgica', 'country_code': 'BE', 'feature_code': 'PPLC'}


def forecast(date='2026-01-02'):
    return {'timezone': GEO['timezone'], 'daily_units': {k: v[0] for k, v in FIELDS.items()},
            'daily': {'time': [date], 'temperature_2m_min': [2], 'temperature_2m_max': [9],
                      'precipitation_probability_max': [75], 'wind_speed_10m_max': [21], 'weather_code': [61]}}


class WeatherToolsTest(unittest.TestCase):
    def test_intent_and_followup_not_isolated_keywords(self):
        self.assertEqual(weather_plan('Que clima hara manana en Bruselas?')['arguments'],
                         {'location': 'Bruselas', 'day_offset': 1})
        self.assertEqual(weather_plan('Y pasado manana?', 'Bruselas, BE')['arguments']['day_offset'], 2)
        self.assertIsNone(weather_plan('Y pasado manana?')['arguments']['location'])
        self.assertIsNone(weather_plan('Explica los cambios del clima de Bruselas en la historia'))
        self.assertEqual(weather_plan('Llovera manana en Madrid?')['arguments']['location'], 'Madrid')

    def test_local_date_not_utc_and_midnight_invalidates_relative_cache(self):
        instant = [datetime(2026, 1, 1, 23, 30, tzinfo=timezone.utc)]
        weather = Weather(Cache(), lambda: instant[0])
        with patch('jarvis.tools.weather.api_json', side_effect=[{'results': [GEO]}, forecast('2026-01-03')]) as api:
            result = weather.execute({'location': 'Bruselas', 'day_offset': 1}, Mock(), 'alice')
        self.assertEqual(result['data']['date'], '2026-01-03')
        self.assertIn('start_date=2026-01-03', api.call_args.args[1])
        self.assertEqual(result['data']['kind'], 'forecast')
        with patch('jarvis.tools.weather.api_json') as api:
            cached = weather.execute({'location': 'Bruselas', 'day_offset': 1}, Mock(), 'alice')
            api.assert_not_called()
        self.assertTrue(cached['sources'][0]['cached'])
        instant[0] = datetime(2026, 1, 2, 23, 30, tzinfo=timezone.utc)
        with patch('jarvis.tools.weather.api_json', return_value=forecast('2026-01-04')) as api:
            next_day = weather.execute({'location': 'Bruselas', 'day_offset': 1}, Mock(), 'alice')
        self.assertEqual(next_day['data']['date'], '2026-01-04')
        self.assertEqual(api.call_count, 1)

    def test_ambiguity_country_filter_and_missing_data(self):
        weather = Weather(Cache(), lambda: datetime(2026, 1, 1, tzinfo=timezone.utc))
        cities = [{**GEO, 'name': 'Santiago', 'country': 'Chile', 'country_code': 'CL'},
                  {**GEO, 'id': 3492914, 'name': 'Santiago', 'country': 'Republica Dominicana', 'country_code': 'DO',
                   'latitude': 19, 'feature_code': 'PPLA'}]
        with patch('jarvis.tools.weather.api_json', return_value={'results': cities}) as api:
            result = weather.execute({'location': 'Santiago', 'day_offset': 1}, Mock(), 'alice')
        self.assertEqual(result['state'], 'clarification')
        self.assertEqual(result['sources'], [])
        self.assertEqual(api.call_count, 1)
        missing = forecast()
        missing['daily']['temperature_2m_min'] = [None]
        missing['daily_units']['wind_speed_10m_max'] = 'mph'
        with patch('jarvis.tools.weather.api_json', side_effect=[{'results': cities}, missing]):
            result = weather.execute({'location': 'Santiago, Chile', 'day_offset': 1}, Mock(), 'alice')
        self.assertIsNone(result['data']['values']['temperature_2m_min'])
        self.assertIsNone(result['data']['values']['wind_speed_10m_max'])
        self.assertIn('no disponible', result['reply'])
        self.assertEqual(result['data']['values']['precipitation_probability_max'], 75)

    def test_invalid_arguments_date_zone_and_network_failure(self):
        weather = Weather(Cache(), lambda: datetime(2026, 1, 1, tzinfo=timezone.utc))
        for args in ({'location': 42, 'day_offset': 1}, {'location': 'Bruselas', 'day_offset': True},
                     {'location': 'Bruselas', 'day_offset': 8}, {'location': 'Bruselas', 'day_offset': 1, 'url': 'http://localhost'}):
            with self.assertRaises(WebError):
                weather.execute(args, Mock(), 'alice')
        with patch('jarvis.tools.weather.api_json', side_effect=[{'results': [GEO]}, forecast('2026-01-04')]):
            with self.assertRaisesRegex(WebError, 'weather_invalid_date'):
                weather.execute({'location': 'Bruselas', 'day_offset': 1}, Mock(), 'alice')
        with patch('jarvis.tools.weather.api_json', side_effect=WebError('network_failed')):
            with self.assertRaisesRegex(WebError, 'network_failed'):
                weather.execute({'location': 'Madrid', 'day_offset': 1}, Mock(), 'alice')

    def test_cache_partition_expiry_and_bound(self):
        now = [0]
        cache = Cache(lambda: now[0])
        cache.put('alice', ('weather', 'city'), {'data': 1}, 600)
        self.assertIsNone(cache.get('bob', ('weather', 'city')))
        now[0] = 601
        self.assertIsNone(cache.get('alice', ('weather', 'city')))
        for i in range(140):
            cache.put('alice', ('read', i), {'data': 1}, 300)
        self.assertEqual(len(cache.entries), 128)

    def test_owned_followup_persists_without_inference(self):
        with tempfile.TemporaryDirectory() as directory:
            store = StateStore(directory)
            auth = AuthStore(store)
            auth.bootstrap('admin', 'synthetic-password-2026')
            auth.create_user('alice', 'synthetic-password-2026')
            auth.create_user('bob', 'synthetic-password-2026')
            users = {u['username']: u['id'] for u in auth.users()}
            auth.update_preferences(users['alice'], {'web_mode': 'automatic'})
            provider = Mock(capabilities=FakeDeterministicProvider.capabilities)
            tools = Mock()
            tools.execute.return_value = {'tool': 'weather', 'state': 'api_data', 'reply': 'Prevision: 9 grados C.',
                                          'weather_location': 'Bruselas, BE', 'found': [], 'read': [], 'sources': [], 'error': None}
            service = Sessions(store, provider, tools, auth)
            cid = service.owned(users['alice']).create()['id']
            events = list(service.stream(cid, 'Que clima hara manana en Bruselas?', owner=users['alice']))
            self.assertEqual(events[-1]['provider'], 'local-tool')
            restarted = Sessions(store, provider, tools, auth)
            list(restarted.stream(cid, 'Y pasado manana?', owner=users['alice']))
            self.assertEqual(tools.execute.call_args.args[0]['arguments'], {'location': 'Bruselas, BE', 'day_offset': 2})
            self.assertEqual(provider.mock_calls, [])
            self.assertEqual(len(restarted.owned(users['alice']).get(cid)['messages']), 4)
            for other in ('bob', 'admin'):
                with self.assertRaises(ConversationNotFound):
                    next(restarted.stream(cid, 'Y pasado manana?', owner=users[other]))
            bob = service.owned(users['bob']).create()['id']
            list(service.stream(bob, 'Que clima hara manana en Bruselas?', owner=users['bob']))
            self.assertEqual(tools.execute.call_count, 2)

    def test_quota_and_cancel_before_registration(self):
        engine = Engine()
        payload = {'partition': 'a' * 64, 'request_id': 'b' * 32, 'tool': 'weather',
                   'arguments': {'location': None, 'day_offset': 1}, 'seconds': 1}
        engine.cancel({'partition': 'c' * 64, 'request_id': payload['request_id']})
        self.assertEqual(engine.execute(payload)['state'], 'clarification')
        engine.cancel({k: payload[k] for k in ('partition', 'request_id')})
        with self.assertRaisesRegex(WebError, 'tool_cancelled'):
            engine.execute(payload)
        payload['request_id'] = 'd' * 32
        for _ in range(29):
            engine.execute(payload)
        with self.assertRaisesRegex(WebError, 'tool_quota_exceeded'):
            engine.execute(payload)
        self.assertFalse(engine.active)

    def test_cancel_headers_body_and_no_abandoned_resources(self):
        for path in ('slow-headers', 'slow-body'):
            with transport() as fixture:
                cancellation = Cancellation()
                outcome = []
                def run():
                    try:
                        Fetcher(time.monotonic() + 10, cancel=cancellation).fetch('http://example.com/' + path)
                    except WebError:
                        outcome.append('cancelled')
                worker = threading.Thread(target=run)
                worker.start()
                limit = time.monotonic() + 1
                while not fixture.server.accepted and time.monotonic() < limit:
                    time.sleep(.01)
                start = time.monotonic()
                cancellation.cancel()
                worker.join(.5 + TOLERANCE)
                self.assertFalse(worker.is_alive())
                self.assertLess(time.monotonic() - start, .5 + TOLERANCE)
                self.assertEqual(outcome, ['cancelled'])
                self.assertFalse(cancellation.guards)
                self.assertTrue(all(not g.timer.is_alive() and g.closed for g in fixture.guards))
                self.assertEqual(Fetcher().fetch('http://example.com/ok')['text'], 'ok')

    def test_service_cancel_bypasses_slot_and_next_operation_works(self):
        server = ThreadingHTTPServer(('127.0.0.1', 0), Handler)
        server.key, server.slot, server.engine = 'k' * 64, threading.Lock(), Engine()
        worker = threading.Thread(target=server.serve_forever, kwargs={'poll_interval': .02})
        worker.start()
        from pathlib import Path
        from jarvis.tools.client import ToolsClient
        with tempfile.TemporaryDirectory() as directory:
            token = Path(directory) / 'key'
            token.write_text(server.key)
            client = ToolsClient(token, host='127.0.0.1', port=server.server_port)
            plan = {'tool': 'weather', 'arguments': {'location': 'Bruselas', 'day_offset': 1}}
            try:
                with transport() as fixture:
                    def slow(arguments, fetcher, partition):
                        fetcher.fetch('http://example.com/slow-headers')
                    with patch.object(server.engine.weather, 'execute', side_effect=slow):
                        results = []
                        operation = threading.Thread(target=lambda: results.append(client.execute(plan, time.monotonic()+10, 'a'*32, 'alice')))
                        operation.start()
                        limit = time.monotonic() + 2
                        while not fixture.server.accepted and time.monotonic() < limit:
                            time.sleep(.01)
                        client.cancel('a'*32, 'bob')
                        self.assertTrue(operation.is_alive())
                        client.cancel('a'*32, 'alice')
                        operation.join(1)
                        self.assertFalse(operation.is_alive())
                        self.assertEqual(results[0]['state'], 'failed')
                    plan['arguments']['location'] = None
                    result = client.execute(plan, time.monotonic()+5, 'b'*32, 'alice')
                    self.assertEqual(result['state'], 'clarification')
                    self.assertFalse(server.slot.locked())
                    self.assertFalse(server.engine.active)
                    self.assertFalse(any(t.name == 'jarvis-tools-client-deadline' for t in threading.enumerate()))
            finally:
                server.shutdown()
                server.server_close()
                worker.join(1)
