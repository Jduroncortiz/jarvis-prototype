from datetime import datetime, timedelta, timezone
import time
import unittest
from unittest.mock import Mock

from jarvis.core.adaptive import Resolver
from jarvis.core.task import task, current
from test_adaptive_core import Decisions
from jarvis.tools.weather import FIELDS


def forecast(arguments):
    return {'reply': 'Lovaina: minima 10 grados C, maxima 18 grados C; lluvia 40 %.',
            'state': 'api_data', 'data': {'kind': 'forecast', 'location': arguments['location'],
            'timezone': 'UTC', 'date': arguments.get('date') or
            (datetime.now(timezone.utc).date()+timedelta(days=arguments['day_offset'])).isoformat(),
            'request': arguments, 'values': {k: 10 for k in FIELDS},
            'identity': {'name': arguments['location'].split(',')[0], 'aliases': [],
                         'qualifiers': arguments['location'].split(',')[1:]},
            'units': {k: v[0] for k, v in FIELDS.items()}},
            'sources': [{'url': 'https://api.open-meteo.com/v1/forecast', 'provider': 'Open-Meteo',
                         'fetched_at': datetime.now(timezone.utc).isoformat()}]}


class TaskTest(unittest.TestCase):
    def resolver(self, decisions, execute):
        return Resolver(Decisions(decisions), execute, Mock(), lambda: None, Mock(),
                        {'steps': 3, 'queries': 3, 'inferences': 3}, 'test', time.monotonic()+5)

    def test_expiration_and_turn_bound(self):
        state = task('prevision', 'weather', {'location': 'Bruselas', 'day_offset': 1}, 2, now=100)
        self.assertIsNotNone(current(state, 6, now=1900))
        self.assertIsNone(current(state, 7, now=101))
        self.assertIsNone(current(state, 2, now=1901))

    def test_followup_clarification_and_correction_keep_temporal_need(self):
        prior = task('prevision manana Bruselas', 'weather', {'location': 'Bruselas', 'day_offset': 1})
        for message, location in [('Y en Lovaina?', 'Lovaina'), ('Lovaina, Belgica.', 'Lovaina, Belgica'),
                                  ('Me refiero al tiempo.', 'Lovaina, Belgica')]:
            proposed = {'relation': 'continue', 'need': 'prevision manana '+location,
                        'goal': 'weather', 'tool': 'weather', 'arguments': {'location': location}}
            execute = Mock(side_effect=lambda a, _: forecast(a['arguments']))
            resolver = self.resolver([proposed], execute)
            list(resolver.run(message, {'task': prior, 'turn': 1}))
            self.assertEqual(resolver.task['resolved_arguments']['day_offset'], 1)
            prior = resolver.task
            self.assertEqual(prior['entities']['location'], location)
            self.assertEqual(resolver.budget.counts['inferences'], 0 if message == 'Y en Lovaina?' else 1)

    def test_wrong_search_can_reclassify_and_failed_weather_revises(self):
        args = {'location': 'Lovaina', 'day_offset': 0}
        revised = {'location': 'Lovaina, Belgica', 'day_offset': 0}
        execute = Mock(side_effect=[{'read': [], 'errors': ['captcha']},
                                   {'state': 'failed', 'errors': ['network_failed']}, forecast(revised)])
        resolver = self.resolver([{'goal': 'weather', 'tool': 'weather', 'arguments': args},
                                  {'goal': 'weather', 'tool': 'weather', 'arguments': revised}], execute)
        events = list(resolver.run('Cual es el clima de hoy?',
                                  initial={'tool': 'search', 'query': 'clima Lovaina', 'url': None}))
        self.assertEqual(execute.call_count, 3)
        self.assertEqual(events[-1]['state'], 'api_data')
        self.assertTrue(any(e['kind'] == 'reclassification' for e in resolver.trace))

    def test_new_topic_ambiguous_reference_and_explicit_date(self):
        prior = task('prevision', 'weather', {'location': 'Lovaina', 'day_offset': 1})
        execute = Mock()
        resolver = self.resolver([{'relation': 'replace', 'need': 'saludo', 'goal': 'conversation',
                                  'tool': 'answer', 'arguments': {}}], execute)
        list(resolver.run('Hablemos de otra cosa', {'task': prior}))
        self.assertEqual(resolver.task['hypothesis'], 'conversation')
        execute.assert_not_called()
        resolver = self.resolver([{'relation': 'ambiguous', 'need': 'referencia ambigua', 'goal': 'weather',
                                  'tool': 'clarify', 'arguments': {'question': '¿A qué lugar te refieres?'}}], execute)
        list(resolver.run('Y alli?', {'task': prior}))
        self.assertIsNotNone(resolver.task['pending'])
        date = datetime.now(timezone.utc).date().isoformat()
        execute = Mock(side_effect=lambda a, _: forecast(a['arguments']))
        resolver = self.resolver([{'relation': 'continue', 'need': 'prevision fecha explicita', 'goal': 'weather',
                                  'tool': 'weather', 'arguments': {'date': date}}], execute)
        list(resolver.run('Para '+date, {'task': prior}))
        self.assertEqual(resolver.task['constraints']['date'], date)

    def test_revision_does_not_turn_forecast_into_web_evidence(self):
        execute = Mock(return_value={'state': 'failed'})
        resolver = self.resolver([{'goal': 'general', 'tool': 'search', 'arguments': {'query': 'forecast', 'url': None}}], execute)
        list(resolver.run('Prevision', initial={'tool': 'weather', 'arguments': {'location': 'Lovaina', 'day_offset': 1}}))
        self.assertEqual(execute.call_count, 1)
        self.assertIsNotNone(resolver.reply)

    def test_clarifying_new_topic_does_not_borrow_previous_entities(self):
        prior = task('prevision manana Lovaina', 'weather', {'location': 'Lovaina', 'day_offset': 1})
        resolver = self.resolver([{'relation': 'replace', 'need': 'noticias de una entidad ambigua',
                                  'goal': 'current', 'tool': 'clarify',
                                  'arguments': {'question': 'Que entidad quieres consultar?'}}], Mock())
        list(resolver.run('Ahora quiero noticias de esa organizacion', {'task': prior, 'turn': 2}))
        self.assertEqual(resolver.task['need'], 'Ahora quiero noticias de esa organizacion')
        self.assertEqual(resolver.task['entities'], {})
        self.assertEqual(resolver.task['constraints'], {})
        self.assertEqual(resolver.task['turn'], 2)

    def test_read_evaluation_can_request_reclassification_not_only_empty_search(self):
        from test_adaptive_core import judgment, page
        arguments = {'location': 'Lovaina', 'day_offset': 0}
        action = {'tool': 'weather', 'arguments': arguments}
        execute = Mock(side_effect=[page(), forecast(arguments)])
        resolver = self.resolver([judgment('retry', 'irrelevant', action), {'goal': 'weather', **action}], execute)
        events = list(resolver.run('Cual es el clima de hoy en Lovaina?',
                                  initial={'tool': 'search', 'query': 'clima Lovaina', 'url': None}))
        self.assertEqual(events[-1]['state'], 'api_data')
        self.assertEqual(execute.call_count, 2)
        self.assertEqual(resolver.budget.counts['inferences'], 2)

    def test_terminal_controls_cannot_be_escaped_by_another_strategy(self):
        for code in ('tool_quota_exceeded', 'tool_cancelled', 'blocked_destination', 'blocked_peer', 'query_budget_exceeded'):
            execute = Mock(return_value={'state': 'failed', 'errors': [code]})
            resolver = self.resolver([], execute)
            events = list(resolver.run('Busca datos', initial={'tool': 'search', 'query': 'datos', 'url': None}))
            self.assertEqual(events[-1]['resolution']['reason'], 'control_stop')
            self.assertEqual(execute.call_count, 1)
            self.assertEqual(resolver.budget.counts['inferences'], 0)
