from datetime import datetime, timezone, timedelta
from zoneinfo import ZoneInfo
import tempfile
import unittest
from unittest.mock import Mock, patch
from urllib.parse import parse_qs, urlsplit

from jarvis.auth import AuthStore
from jarvis.state import StateStore
from jarvis.core.sessions import Sessions
from jarvis.models.fake import FakeDeterministicProvider
from jarvis.tools.execution import Cache
from jarvis.tools.weather import Weather
from test_weather_tools import GEO, forecast


LEUVEN={**GEO,'id':2792482,'name':'Lovaina','feature_code':'PPL','country':'Bélgica',
        'latitude':50.87959,'longitude':4.70093}


def geocoder(fetcher,url):
    query=parse_qs(urlsplit(url).query)
    if urlsplit(url).hostname=='api.open-meteo.com':
        return forecast(query['start_date'][0])
    name=query['name'][0]
    if ',' in name:
        return {'results':[]}  # Observed upstream contract failure, not a location exception.
    code=query.get('countryCode',[None])[0]
    if name.casefold() in ('leuven','lovaina'):
        if code not in (None,'BE'):return {'results':[]}
        item={**LEUVEN}
        if query['language']==['en']:item.update(name='Leuven',country='Belgium')
        return {'results':[item,{**item,'id':2783612,'name':'Wilsele','latitude':50.89188},
                           {**item,'id':2792479,'name':'Leuvenstraat','longitude':4.06667}]}
    return {'results':[]}


class WeatherCountryContractTest(unittest.TestCase):
    def test_name_and_country_are_separate_and_alias_identity_resolves(self):
        for label in ('Leuven, BE','Leuven, Bélgica','Leuven, Belgium','Lovaina, BE'):
            with self.subTest(label=label),patch('jarvis.tools.weather.api_json',side_effect=geocoder) as api:
                geo,choices=Weather(Cache()).geocode(label,Mock(),'alice')
                self.assertIsNotNone(geo)
                self.assertEqual(geo['id'],2792482)
                self.assertEqual(choices,[])
                queries=[parse_qs(urlsplit(call.args[1]).query) for call in api.call_args_list]
                self.assertTrue(all(',' not in q['name'][0] for q in queries))
                if label.endswith('BE'):
                    self.assertTrue(all(q['countryCode']==['BE'] for q in queries))

    def test_other_city_code_and_wrong_country_not_chosen(self):
        madrid={**GEO,'id':3117735,'name':'Madrid','country':'España','country_code':'ES'}
        for code,expected in (('ES',3117735),('FR',None)):
            def api(fetcher,url):
                query=parse_qs(urlsplit(url).query)
                self.assertEqual(query['name'],['Madrid'])
                self.assertEqual(query['countryCode'],[code])
                return {'results':[madrid]}
            with patch('jarvis.tools.weather.api_json',side_effect=api):
                geo,choices=Weather(Cache()).geocode('Madrid, '+code,Mock(),'alice')
                self.assertEqual(geo['id'] if geo else None,expected)
                self.assertEqual(choices,[])

    def test_empty_localized_results_can_use_validated_alternate_without_dropping_qualifier(self):
        paris={**GEO,'id':2988507,'name':'Paris','country':'France','country_code':'FR','admin1':'Île-de-France'}
        def api(fetcher,url):
            q=parse_qs(urlsplit(url).query)
            return {'results':[] if q['language']==['es'] else [paris]}
        with patch('jarvis.tools.weather.api_json',side_effect=api):
            geo,_=Weather(Cache()).geocode('Paris, FR',Mock(),'alice')
            self.assertEqual(geo['id'],2988507)
            geo,choices=Weather(Cache()).geocode('Paris, Otra región, FR',Mock(),'alice')
            self.assertIsNone(geo)
            self.assertEqual(choices,[])

    def test_forecast_followup_reload_preserves_location_date_and_owner(self):
        with tempfile.TemporaryDirectory() as directory,patch('jarvis.tools.weather.api_json',side_effect=geocoder):
            store=StateStore(directory);auth=AuthStore(store)
            auth.bootstrap('admin','synthetic-password-2026');auth.create_user('alice','synthetic-password-2026')
            owner=next(u['id'] for u in auth.users() if u['username']=='alice')
            auth.update_preferences(owner,{'web_mode':'automatic'})
            store.update_resolution({'enabled':True})
            instant=datetime.now(timezone.utc)
            today=instant.astimezone(ZoneInfo('Europe/Brussels')).date()
            weather=Weather(Cache(),lambda:instant)
            tools=Mock(execute=Mock(side_effect=lambda plan,end,rid,user:weather.execute(plan['arguments'],Mock(),user)))
            provider=Mock(wraps=FakeDeterministicProvider(),capabilities=FakeDeterministicProvider.capabilities)
            service=Sessions(store,provider,tools,auth)
            cid=service.owned(owner).create()['id']
            first=list(service.stream(cid,'Qué tiempo hará mañana en Leuven, BE?',owner=owner))
            self.assertEqual(first[-1]['finish_reason'],'stop')
            saved=service.owned(owner).get(cid)
            self.assertEqual(saved['task_context']['evidence']['data']['date'],(today+timedelta(days=1)).isoformat())
            reloaded=Sessions(StateStore(directory),provider,tools,AuthStore(StateStore(directory)))
            try:
                second=list(reloaded.stream(cid,'¿Y pasado mañana?',owner=owner))
                self.assertEqual(second[-1]['finish_reason'],'stop')
                final=reloaded.owned(owner).get(cid)
                self.assertEqual(final['task_context']['evidence']['data']['date'],(today+timedelta(days=2)).isoformat())
                self.assertEqual(final['task_context']['evidence']['data']['identity']['id'],2792482)
                self.assertEqual(len(final['messages']),4)
                provider.generate.assert_not_called();provider.stream.assert_not_called()
            finally:
                service.transport.close();reloaded.transport.close()
