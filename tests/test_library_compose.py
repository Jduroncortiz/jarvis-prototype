import json
import os
from pathlib import Path
import shutil
import subprocess
import unittest


@unittest.skipUnless(shutil.which('docker'),'Compose client required')
class LibraryComposeTest(unittest.TestCase):
    def test_registry_writer_isolated_and_recognition_image_preserved(self):
        root=Path(__file__).resolve().parents[1]
        for https in (False,True):
            with self.subTest(https=https):
                files=['docker-compose.yml','docker-compose.local.yml','docker-compose.app.yml',
                       'docker-compose.tools.yml','docker-compose.search.yml','docker-compose.voice.yml',
                       'docker-compose.recognition.yml']
                if https:files+=['docker-compose.home-reset.yml','docker-compose.home.yml','docker-compose.https.yml']
                command=['docker','compose']
                for name in files+['docker-compose.models.yml']:command+=['-f',name]
                result=subprocess.run(command+['config','--format','json'],cwd=root,capture_output=True,text=True,
                                      env={**os.environ,'JARVIS_MODEL_STORE_ID':'d97ba3b1-8c36-49d7-8fb9-6937227dad86'},timeout=30)
                self.assertEqual(result.returncode,0,result.stderr)
                config=json.loads(result.stdout);services=config['services']
                self.assertTrue(config['networks']['local-only']['internal'])
                self.assertFalse(config['networks']['model-egress'].get('internal',False))
                self.assertEqual(services['jarvis-web']['build']['dockerfile'],'deploy/Recognition.Dockerfile')
                for name in ('jarvis-web','llama-runtime','model-manager'):
                    service=services[name]
                    self.assertFalse(service.get('ports'));self.assertFalse(service.get('privileged',False))
                    self.assertTrue(service['read_only']);self.assertIn('ALL',service['cap_drop'])
                    self.assertNotIn('docker.sock',str(service))
                    mounts={mount['target']:mount for mount in service['volumes']}
                    self.assertEqual(bool(mounts['/registry'].get('read_only')),name!='model-manager')
                    self.assertFalse(mounts['/registry'].get('bind',{}).get('create_host_path',False))
                    if name!='model-manager':self.assertEqual(set(service['networks']),{'local-only'})
                self.assertTrue(next(m for m in services['llama-runtime']['volumes'] if m['target']=='/models')['read_only'])
                self.assertEqual(set(services['model-manager']['networks']),{'local-only','model-egress'})
                self.assertNotIn('jarvis-model-control',{s['source'] for s in services['jarvis-web']['secrets']})
                self.assertIn('jarvis-model-control',{s['source'] for s in services['model-manager']['secrets']})
                self.assertIn('USER 10001:10001',(root/'deploy/ModelManager.Dockerfile').read_text())


if __name__=='__main__':unittest.main()
