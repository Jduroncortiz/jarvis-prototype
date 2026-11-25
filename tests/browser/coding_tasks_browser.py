"""Real Edge UI against isolated Jarvis; controlled task provider, no OpenHands."""
import os
from pathlib import Path
import subprocess
import sys

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from test_coding_tasks import CodingHttpTest


def main():
    fixture=CodingHttpTest('test_authenticated_api_real_csrf_and_isolation')
    fixture.setUp()
    try:
        fixture.server.public_origin='http://127.0.0.1:'+str(fixture.server.server_port)
        env={**os.environ,'CODING_TEST_ORIGIN':fixture.server.public_origin}
        return subprocess.call(['node',str(Path(__file__).with_name('coding_tasks_browser.cjs'))],env=env)
    finally:fixture.doCleanups()


if __name__=='__main__':sys.exit(main())
