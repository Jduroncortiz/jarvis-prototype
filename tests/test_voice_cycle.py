import hashlib
import importlib.util
import json
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest
from unittest.mock import patch

from jarvis.recognition.vad import asset

ROOT=Path(__file__).resolve().parents[1]


class VoiceCycleTest(unittest.TestCase):
    @unittest.skipUnless(shutil.which('node'),'Node.js required')
    def test_failure_origins_do_not_reclassify_successful_stt(self):
        result=subprocess.run(['node',str(ROOT/'tests/browser/voice_origins.cjs')],cwd=ROOT,capture_output=True,text=True,timeout=10)
        self.assertEqual(result.returncode,0,result.stdout+result.stderr)

    @unittest.skipUnless(shutil.which('node'),'Node.js required for the browser-neutral FSM')
    def test_state_machine_controlled_scenarios(self):
        result=subprocess.run(['node',str(ROOT/'tests/browser/voice_cycle.cjs')],cwd=ROOT,capture_output=True,text=True,timeout=10)
        self.assertEqual(result.returncode,0,result.stdout+result.stderr)
        self.assertIn('10 controlled scenarios OK',result.stdout)

    def test_only_verified_allowlisted_assets_and_no_download_in_request_path(self):
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory);content=b'fixed test artifact'
            manifest={'packages':[{'files':[{'name':'test.wasm','size':len(content),'sha256':hashlib.sha256(content).hexdigest()}]}],'licenses':[]}
            path=root/'manifest.json';path.write_text(json.dumps(manifest))
            (root/'test.wasm').write_bytes(content)
            with patch('jarvis.recognition.vad.MANIFEST',path),patch.dict('os.environ',{'JARVIS_VAD_DIR':directory}):
                self.assertEqual(asset('test.wasm'),(content,'application/wasm'))
                for name in ('../test.wasm','/test.wasm','test.wasm?url=https://example.org'):
                    with self.assertRaises(FileNotFoundError):asset(name)
                (root/'test.wasm').write_bytes(b'x'*len(content))
                with self.assertRaises(FileNotFoundError):asset('test.wasm')

    def test_vad_packages_have_pinned_versions_and_individual_artifacts(self):
        manifest=json.loads((ROOT/'config/vad.json').read_text())
        self.assertEqual([p['version'] for p in manifest['packages']],['0.0.27','1.22.0'])
        for package in manifest['packages']:
            self.assertTrue(package['integrity'].startswith('sha512-'))
            for item in package['files']:
                self.assertEqual(len(item['sha256']),64)
                self.assertNotIn('/',item['name'])
        source=(ROOT/'src/jarvis/interfaces/vad_capture.js').read_text()
        self.assertIn("baseAssetPath: '/vad/'",source)
        self.assertIn('submitUserSpeechOnPause: false',source)
        self.assertIn('numThreads = 1',source)


if __name__=='__main__':unittest.main()
