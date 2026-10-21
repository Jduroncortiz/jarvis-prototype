from pathlib import Path
import shutil
import subprocess
import unittest


class SpeechQueueTest(unittest.TestCase):
    @unittest.skipUnless(shutil.which('node'), 'Node required')
    def test_order_limits_cancellation_and_failure(self):
        root=Path(__file__).resolve().parents[1]
        result=subprocess.run(['node','tests/browser/speech_queue.cjs'],cwd=root,capture_output=True,text=True,timeout=10)
        self.assertEqual(result.returncode,0,result.stdout+result.stderr)
        self.assertIn('5 controlled scenarios OK',result.stdout)
        self.assertIn('6 immutable identity/pause/error scenarios OK',result.stdout)
