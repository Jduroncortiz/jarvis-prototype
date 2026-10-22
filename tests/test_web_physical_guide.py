import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import unittest

ROOT=Path(__file__).resolve().parents[1]


class WebPhysicalGuideTest(unittest.TestCase):
    def test_all_bash_blocks_parse_and_preserve_operator_guards(self):
        text=(ROOT/'docs/web-physical-validation.md').read_text(encoding='utf-8')
        blocks=re.findall(r'```bash\n(.*?)```',text,re.S)
        self.assertGreaterEqual(len(blocks),6)
        candidate=Path('C:/Program Files/Git/bin/bash.exe') if os.name=='nt' else None
        bash=str(candidate) if candidate and candidate.is_file() else shutil.which('bash')
        if not bash:self.skipTest('Bash syntax checker unavailable')
        result=subprocess.run([bash,'-n'],input='\n'.join(blocks),text=True,capture_output=True,timeout=20)
        self.assertEqual(result.returncode,0,result.stderr)
        self.assertIn('--env-file "$ENV_FILE"',text)
        self.assertIn('test "${#FILES[@]}" -eq 12',text)
        self.assertIn('git archive "$TARGET" scripts/evaluate_web_http.py evaluation/web-corpus.json',text)
        builds=re.findall(r'^"\$\{DC\[@\]\}" build (.*)$',text,re.M)
        self.assertEqual(builds,['jarvis-web jarvis-tools'])
        self.assertIn('up -d --no-build --no-deps --force-recreate searxng',text)
        self.assertIn('env.local.before',text)

    @unittest.skipUnless(shutil.which('docker'),'Compose client required')
    def test_effective_repository_services_match_guide_without_building(self):
        files=('docker-compose.yml','docker-compose.local.yml','docker-compose.app.yml','docker-compose.tools.yml',
               'docker-compose.search.yml','docker-compose.voice.yml','docker-compose.recognition.yml','docker-compose.models.yml',
               'docker-compose.home-reset.yml','docker-compose.home.yml','docker-compose.https.yml')
        command=['docker','compose']
        for name in files:command+=['-f',str(ROOT/name)]
        result=subprocess.run(command+['config','--format','json'],capture_output=True,text=True,timeout=30,
                              env={**os.environ,'JARVIS_MODEL_STORE_ID':'validation-only-not-user-store'})
        self.assertEqual(result.returncode,0,result.stderr)
        services=json.loads(result.stdout)['services']
        self.assertEqual(services['jarvis-web']['build']['dockerfile'],'deploy/Recognition.Dockerfile')
        self.assertEqual(services['jarvis-tools']['build']['dockerfile'],'deploy/Tools.Dockerfile')
        search=services['searxng']
        self.assertNotIn('build',search)
        self.assertIn('@sha256:70f100d0',search['image'])
        targets={v['target'] for v in search['volumes']}
        self.assertTrue({'/app/searxng_broker.py','/app/searxng_job.py','/etc/searxng/settings.yml'}<=targets)
        for name in ('jarvis-web','jarvis-tools','searxng'):
            self.assertIn('healthcheck',services[name])
