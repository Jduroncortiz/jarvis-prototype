"""Public synthetic decisions: grammar validity never implies evidential validity."""
import json
import time
import unittest
from unittest.mock import Mock

from jarvis.core.adaptive import Resolver
from jarvis.core.decision_schema import decision_schema
from jarvis.models.base import ModelResponse
from test_adaptive_core import Decisions, judgment, page
import test_adaptive_sessions as api

REQUESTS = ('Me gustaría que me dieras un enlace al manual oficial de Python.',
            'I would like you to give me a link to the official Python manual.')
URL = 'https://docs.python.org/3/'
TEXT = 'The official Python documentation includes a tutorial, a library reference and a language reference.'
ANSWER = {'request_kind':'respond','tool':'answer','goal':'general','arguments':{},'delivery':'compose','response':None}


def resolve(decisions, results, message=REQUESTS[0], permit=None, **limits):
    provider=Decisions(decisions)
    execute=Mock(side_effect=results)
    resolver=Resolver(provider,execute,permit or Mock(),lambda:None,Mock(),
        {'steps':3,'queries':3,'inferences':3,**limits},'synthetic',time.monotonic()+10)
    events=list(resolver.run(message))
    return resolver,provider,execute,events


class ReliabilityTest(unittest.TestCase):
    def test_evaluation_is_constrained_and_phase_specific(self):
        schema=decision_schema('evaluate')
        self.assertIsInstance(schema,dict)
        self.assertFalse(schema['additionalProperties'])
        self.assertEqual(set(schema['required']),{'verdict','reason','quotes','inference','next'})
        r,p,_,_=resolve([ANSWER,judgment(quote=TEXT)],[page(TEXT,URL)])
        self.assertEqual(r.reply.count('[[1]]'),1)
        evaluate=p.requests[-1]
        self.assertEqual(evaluate.purpose,'evaluate')
        self.assertEqual(evaluate.response_schema,schema)
        self.assertNotIn('CONTEXT schema',evaluate.message)
        self.assertNotIn('request_kind',evaluate.message)
        self.assertNotIn('task_progress',evaluate.message)

    def test_wrong_answer_recovers_without_revision_inference_es_en(self):
        for message in REQUESTS:
            r,p,execute,events=resolve([ANSWER,judgment(quote=TEXT)],[page(TEXT,URL)],message)
            self.assertEqual(events[-1]['state'],'sources_read')
            self.assertEqual([q.purpose for q in p.requests],['plan','evaluate'])
            self.assertEqual(execute.call_count,1)
            self.assertEqual(execute.call_args.args[0]['tool'],'search')
            self.assertEqual(r.last['used'][0]['url'],URL)
            self.assertTrue(any(e['kind']=='decision_recovery' for e in r.trace))

    def test_blocked_insufficient_and_permission_do_not_invent_resource(self):
        empty={'found':[],'read':[],'errors':['bing:captcha','duckduckgo:blocked']}
        r,p,execute,events=resolve([ANSWER],[empty])
        self.assertEqual(events[-1]['resolution']['reason'],'engines_unavailable')
        self.assertEqual(len(p.requests),1)
        self.assertEqual(execute.call_count,1)
        self.assertNotIn(URL,r.reply)
        r,p,execute,events=resolve([ANSWER,judgment('stop','missing')],[page(TEXT,URL)])
        self.assertEqual(events[-1]['state'],'failed')
        self.assertNotIn(URL,r.reply)
        def denied(action):
            if action['tool']!='answer': raise ValueError('forbidden')
        r,p,execute,events=resolve([ANSWER],[],permit=denied)
        self.assertEqual(events[-1]['state'],'failed')
        execute.assert_not_called()

    def test_unsupported_citation_remains_failure_and_records_decision(self):
        r,p,_,events=resolve([ANSWER,judgment(quote='Invented unsupported content')],[page(TEXT,URL)])
        self.assertEqual(events[-1]['resolution']['reason'],'unsupported_quote')
        self.assertNotIn('Invented unsupported',r.reply)
        failure=next(e for e in r.trace if e['kind']=='failure')
        self.assertEqual(failure['reason'],'unsupported_quote')
        candidate=next(e['candidate'] for e in r.trace if e['kind']=='proposal' and e['phase']=='evaluate')
        self.assertEqual(candidate['verdict'],'enough')
        self.assertNotIn('Invented unsupported',json.dumps(candidate))

    def test_bad_evaluation_shape_has_specific_validation_reason(self):
        # Actual synthetic 4B baseline, not a reconstructed good decision.
        rejected={'goal':'encyclopedia','tool':'answer','arguments':{'question':REQUESTS[0]}}
        r,_,_,events=resolve([ANSWER,rejected],[page(TEXT,URL)])
        self.assertEqual(events[-1]['resolution']['reason'],'evaluation_fields_invalid')
        self.assertEqual(next(e for e in r.trace if e['kind']=='failure')['phase'],'evaluation')

    def test_recovery_obeys_same_budget(self):
        r,p,execute,events=resolve([ANSWER],[],queries=0)
        execute.assert_not_called()
        self.assertEqual(events[-1]['resolution']['reason'],'resolution_budget')
        self.assertEqual(len(p.requests),1)

    def test_invalid_json_is_not_misreported_as_insufficient_evidence(self):
        class InvalidEvaluation(Decisions):
            def generate(self,request):
                if request.purpose=='evaluate':
                    self.requests.append(request)
                    return ModelResponse('controlled','{"verdict":',20,5,'stop')
                return super().generate(request)
        p=InvalidEvaluation([ANSWER])
        r=Resolver(p,Mock(return_value=page(TEXT,URL)),Mock(),lambda:None,Mock(),
                   {'steps':3,'queries':3,'inferences':3},'synthetic',time.monotonic()+5)
        events=list(r.run(REQUESTS[0]))
        self.assertEqual(events[-1]['resolution']['reason'],'json_invalid')
        failure=next(e for e in r.trace if e['kind']=='failure')
        self.assertEqual(failure['phase'],'evaluate')
        self.assertIn('position',failure)

    def test_repair_does_not_grant_destinations_or_discard_long_constraints(self):
        r,p,execute,events=resolve([ANSWER],[],message='Read https://example.org/manual and explain it.')
        self.assertEqual(events[-1]['resolution']['reason'],'unauthorized_destination')
        execute.assert_not_called()  # Not a user/search URL in this resolver's server allowlist.
        r,p,execute,events=resolve([ANSWER],[],message=REQUESTS[1]+' '+('constraint '*30))
        self.assertEqual(events[-1]['resolution']['reason'],'clarification')
        self.assertEqual(r.task['pending']['field'],'resource.query_length')
        execute.assert_not_called()


class ReliabilityApiTest(unittest.TestCase):
    setUp=api.AdaptiveApiTest.setUp
    stop=api.AdaptiveApiTest.stop
    call=api.AdaptiveApiTest.call
    conversation=api.AdaptiveApiTest.conversation
    enable=api.AdaptiveApiTest.enable

    def test_real_authenticated_stream_recovery_provenance_reload_and_isolation(self):
        self.enable()
        for message in REQUESTS:
            for available in (False,True):
                with self.subTest(message=message,available=available):
                    p=self.server.sessions.provider=Decisions([ANSWER,*([judgment(quote=TEXT)] if available else [])])
                    tools=self.server.sessions.tools=Mock(execute=Mock(return_value=page(TEXT,URL) if available else
                        {'found':[],'read':[],'errors':['bing:captcha','duckduckgo:blocked']}))
                    cid=self.conversation(self.alice)
                    status,events,_=self.call('/api/conversations/'+cid+'/stream',{'message':message},self.alice)
                    self.assertEqual(status,200)
                    self.assertEqual(events[-1]['finish_reason'],'stop' if available else 'error')
                    saved=self.call('/api/conversations/'+cid,actor=self.alice)[1]
                    evidence=saved['web_runs'][-1]['evidence']
                    self.assertEqual(evidence['resolution']['counts']['queries'],1)
                    self.assertEqual([r.purpose for r in p.requests],['plan','evaluate'] if available else ['plan'])
                    self.assertEqual(tools.execute.call_count,1)
                    if available:
                        self.assertEqual(evidence['relevant'][0]['url'],URL)
                        self.assertIn('[[1]]',saved['messages'][-1]['content'])
                    else:
                        self.assertNotIn(URL,saved['messages'][-1]['content'])
                    self.assertEqual(self.call('/api/conversations/'+cid,actor=self.bob)[0],404)
                    self.assertEqual(self.call('/api/conversations/'+cid,actor=self.admin)[0],404)
