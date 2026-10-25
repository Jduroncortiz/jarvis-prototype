"""Coordinator-owned syntax constraints; grammar is not semantic validation or permission."""
from jarvis.tools.catalog import GOALS


def decision_schema(kind, inline=False, reply_chars=900, allow_data=True):
    if kind == 'evaluate':
        actions = []
        for variant in decision_schema('plan')['oneOf']:
            fields = variant['properties']
            if fields['tool']['const'] in ('answer', 'clarify'):
                continue
            actions.append({'type':'object', 'properties':{k:fields[k] for k in ('tool','arguments')},
                            'required':['tool','arguments'], 'additionalProperties':False})
        fields = {
            'verdict': {'enum':['enough','retry','conflict','stop']},
            'reason': {'enum':['supported','irrelevant','missing','stale','conflict','source_error']},
            'quotes': {'type':'array', 'maxItems':3, 'items':{
                'type':'object', 'properties':{
                    'source':{'type':'integer','minimum':0,'maximum':3},
                    'quote':{'type':'string','minLength':8,'maxLength':240},
                    'claim':{'type':'string','minLength':1,'maxLength':320}},
                'required':['source','quote'], 'additionalProperties':False}},
            'inference': {'type':'string','maxLength':320},
            'next': {'oneOf':[{'type':'null'}, *actions]},
        }
        return {'type':'object','properties':fields,'required':list(fields),'additionalProperties':False}
    if kind not in ('plan', 'revise', 'context'):
        return None
    text = lambda maximum: {'type': 'string', 'minLength': 1, 'maxLength': maximum}
    args = {
        'answer': ({}, []),
        'clarify': ({'field': text(64), 'question': text(240)}, ['field', 'question']),
        'clock': ({'message': text(240)}, ['message']),
        'weather': ({'location': {'type': ['string', 'null'], 'minLength': 2, 'maxLength': 120},
                     'day_offset': {'type': 'integer', 'minimum': 0, 'maximum': 7},
                     'date': {'type': 'string', 'pattern': '^[0-9]{4}-[0-9]{2}-[0-9]{2}$'},
                     'weekday': {'type': 'integer', 'minimum': 0, 'maximum': 6}},
                    [] if kind == 'context' else ['location', 'day_offset']),
        'search': ({'query': text(240), 'url': {'type': 'null'},
                    'engine': {'enum': ['both', 'bing', 'duckduckgo']},
                    'search_language': {'enum':['all','en','es','nl','fr','de','en-US','en-GB','es-ES','nl-BE','fr-BE']},
                    'time_range': {'enum':['any','day','month','year']}}, ['query', 'url']),
        'read': ({'query': text(240), 'url': text(2048)}, ['query', 'url']),
        'wikipedia': ({'query': text(240), 'url': {'type': 'null'}}, ['query', 'url']),
    }
    variants = []
    for tool, (properties, required) in args.items():
        goals = list(GOALS) if tool in ('answer', 'clarify') else [g for g, tools in GOALS.items() if tool in tools]
        # Choose the action before its domain; avoid a domain default steering all tools.
        fields = {'request_kind': {'const': 'respond' if tool == 'answer' else 'clarify' if tool == 'clarify' else 'retrieve'},
                  'tool': {'const': tool}, 'goal': {'enum': goals},
                  'arguments': {'type': 'object', 'properties': properties,
                                'required': required, 'additionalProperties': False}}
        if kind == 'context':
            fields['relation'] = {'enum': ['continue', 'replace', 'ambiguous'] if tool == 'clarify' else ['continue', 'replace']}
        if tool == 'weather':
            common = {k: v for k, v in properties.items() if k not in ('date', 'weekday')}
            fields['arguments'] = {'oneOf': [
                {'type': 'object', 'properties': {**common, **({k: properties[k]} if k else {})},
                 'required': [*required, *([k] if k else [])], 'additionalProperties': False}
                for k in (None, 'date', 'weekday')]}
            fields['delivery'] = {'enum': ['data', 'compose']} if allow_data else {'const': 'compose'}
        if tool == 'answer':
            fields['delivery'] = {'const': 'compose'}
            fields['response'] = {'type': ['string', 'null'], 'minLength': 1, 'maxLength': reply_chars} if inline else {'type': 'null'}
        variants.append({'type': 'object', 'properties': fields, 'required': list(fields), 'additionalProperties': False})
        if tool == 'answer' and allow_data:
            data_fields = {**fields, 'goal': {'const': 'weather'}, 'delivery': {'const': 'data'}, 'response': {'type': 'null'}}
            variants.append({'type': 'object', 'properties': data_fields, 'required': list(data_fields), 'additionalProperties': False})
    return {'oneOf': variants}
