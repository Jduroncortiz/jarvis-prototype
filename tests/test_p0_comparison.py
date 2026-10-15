import json
import unittest
from scripts.compare_content_p0 import redact
from jarvis.core.user_context import user_turns
from jarvis.core.adaptive import diagnostic_proposal


class EvidenceTest(unittest.TestCase):
    def test_proposal_diagnostic_keeps_incompatible_contract_but_not_secrets(self):
        value = diagnostic_proposal({'goal': 'conversation', 'tool': 'weather',
            'arguments': {'location': None, 'day_offset': 1, 'query': 'SECRET_VALUE', 'password': 'SECRET_VALUE'},
            'reasoning': 'SECRET_VALUE', 'response': 'SECRET_VALUE'})
        self.assertEqual(value['goal'], 'conversation')
        self.assertEqual(value['tool'], 'weather')
        self.assertEqual(value['arguments']['day_offset'], 1)
        self.assertNotIn('SECRET_VALUE', json.dumps(value))
    def test_private_input_response_and_tool_arguments_never_enter_public_report(self):
        secret = 'PRIVATE_SENTINEL'
        record = {'id': 'private-case', 'private': True, 'message': secret, 'request_sha256': 'hash',
                  'conditions': [{'mode': 'automatic', 'status': 'error', 'response': secret,
                                  'model_requests': [{'messages': [{'role': 'user', 'content': secret}],
                                                      'proposal_shape': {'tool': secret}}],
                                  'actions': [{'action': {'tool': secret, 'arguments': {'query': secret}}}],
                                  'resolution': {'trace': [{'kind': 'plan', 'action': secret}]}}]}
        self.assertNotIn(secret, json.dumps(redact(record)))
        self.assertIn('response_sha256', str(redact(record)))

    def test_user_context_start_id_excludes_prior_topic_and_all_assistant_text(self):
        conversation = {'messages': [{'id': 1, 'role': 'user', 'content': 'old topic'},
                                     {'id': 2, 'role': 'user', 'content': 'sin animales'},
                                     {'id': 3, 'role': 'assistant', 'content': 'with animals'},
                                     {'id': 4, 'role': 'user', 'content': 'corrijo: final abierto'}]}
        quotes = user_turns(conversation, {'start_message_id': 2})
        self.assertEqual(quotes, [{'message_id': 2, 'text': 'sin animales'},
                                  {'message_id': 4, 'text': 'corrijo: final abierto'}])
        self.assertEqual(user_turns(conversation, {'start_message_id': 99}), [])
