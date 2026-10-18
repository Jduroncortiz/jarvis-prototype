from collections import Counter
from http.client import HTTPConnection
import unittest

import test_multiuser as fixtures
from jarvis.interfaces.workspace import Document


class WorkspaceUiTest(unittest.TestCase):
    stop=fixtures.MultiuserTest.stop
    call=fixtures.MultiuserTest.call
    def setUp(self):fixtures.MultiuserTest.setUp(self)

    def page(self,path,actor=None):
        connection=HTTPConnection('127.0.0.1',self.server.server_port,timeout=3)
        try:
            connection.request('GET',path,headers=actor or {'Host':'jarvis.home'})
            response=connection.getresponse()
            return response.status,response.read().decode('utf-8'),dict(response.getheaders())
        finally:connection.close()

    def test_server_renders_authorized_language_and_role_before_client_requests(self):
        self.call('/api/languages',{'ui':'en','response':'es'},self.alice)
        for path in ('/','/conversation','/settings/preferences','/settings/account','/settings/information'):
            status,source,_=self.page(path,self.alice)
            self.assertEqual(status,200)
            self.assertIn('<html lang="en">',source)
            root=Document(source).root
            self.assertIsNone(root.find('model-register'));self.assertIsNone(root.find('services'))
            self.assertIsNone(root.find('administration'))
            ids=[e.attrs['id'] for e in root.walk() if 'id' in e.attrs]
            self.assertTrue(all(n==1 for n in Counter(ids).values()),path)
            self.assertIn('Preferences',source)
        self.assertIn('<html lang="es">',self.page('/settings/preferences',self.bob)[1])

    def test_legacy_routes_have_single_compatible_redirect_and_no_admin_forms_for_user(self):
        for actor in (self.admin,self.alice):
            for legacy in ('/settings','/models','/account','/admin','/index.html'):
                status,_,headers=self.page(legacy,actor)
                self.assertEqual(status,303);self.assertNotEqual(headers['Location'],legacy)
                self.assertEqual(self.page(headers['Location'],actor)[0],200)
        for path in ('/settings/models','/settings/users','/settings/system'):
            self.assertEqual(self.page(path,self.alice)[2]['Location'],'/settings/information')
            status,source,_=self.page(path,self.admin)
            self.assertEqual(status,200)
            ids=[e.attrs['id'] for e in Document(source).root.walk() if 'id' in e.attrs]
            self.assertTrue(all(n==1 for n in Counter(ids).values()),path)
        self.assertEqual(self.page('/settings/models')[2]['Location'],'/login')

    def test_voice_heavy_assets_are_not_eager_and_options_are_initially_disabled(self):
        source=self.page('/',self.admin)[1]
        root=Document(source).root
        assets=[e.attrs.get('src') for e in root.walk() if e.tag=='script']
        self.assertNotIn('/vad/ort.wasm.min.js',assets)
        self.assertNotIn('/vad/vad.bundle.min.js',assets)
        self.assertIn('/workspace-chat.js',assets)
        self.assertIsNotNone(root.find('text-mode'));self.assertIsNotNone(root.find('voice-mode'))
        for path in ('/settings/preferences','/settings/system'):
            forms=[e for e in Document(self.page(path,self.admin)[1]).root.walk() if e.tag=='form']
            self.assertTrue(forms)
            self.assertTrue(all(any(n.tag=='fieldset' and 'disabled' in n.attrs for n in f.walk()) for f in forms))


if __name__=='__main__':unittest.main()
