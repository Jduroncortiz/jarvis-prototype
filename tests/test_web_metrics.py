import unittest
from jarvis.core.metrics import turn_metrics


class WebMetricsTest(unittest.TestCase):
    def test_content_free_null_unknown_tokens_and_overlapping_times(self):
        evidence = {'resolution': {'inference_usage': [{'phase':'plan','seconds':2,'prompt_tokens':20,'completion_tokens':10}],
                    'trace':[{'kind':'result','timing':{'read_wall_seconds':1,'workers':[{'download_seconds':.8},{'download_seconds':.9}]}},
                             {'kind':'revision','query':'private'}]},
                    'generation':{'attempts':[{'seconds':3,'finish_reason':'length'}]}}
        metrics = turn_metrics(evidence, 6, 4, 'length')
        self.assertEqual(metrics['wall_seconds'], 6)
        self.assertEqual(metrics['tokens']['prompt_tokens'], None)
        self.assertEqual(metrics['protocol_calls'], 1)
        self.assertEqual(metrics['truncated_calls'], 1)
        self.assertEqual(metrics['revisions'], 1)
        self.assertNotIn('private', str(metrics))
