# Coding task delivery: checks and limits

Code tested: `7e0ef8d8a81a281c346bcb3bf252e3d1eec46466`. Later documentation-only
commits do not change that implementation. [Structured results](../evaluation/coding-task-delivery.json).

| Check | Actual result |
|---|---|
| Exact A `699b595…` archive | 11/11 pass, 5.873 s |
| B `743d190…` initial | 18/18 pass, 9.691 s |
| Exact B archive, later | 17 pass, **1 WinError10053**, 10.765 s |
| Final integrated Windows | 562 total, **559 pass / 3 skip**, 413.235 s |
| New controlled Linux tests | 31 total, **30 pass / 1 skip**, 20.190 s |
| Real Edge desktop + mobile emulation | Recovery, visibility, retry identity, cancel and isolation pass |
| Docker connector | Build and no-network/nonroot import smoke pass |
| Compose | Eleven versioned overlays + generated coding overlay pass; private twelfth not available |
| Static | `git diff --check`, JS syntax, seven Bash guide blocks pass |

Final Windows skips are existing symlink privilege and two Linux-specific
recognition usage tests, not new feature acceptance. A previous full run had
556 tests, 550 pass, 3 skip and 3 errors: two Git-fixture environment errors and
one Windows HTTP abort. Git fixtures now isolate credential-helper environment.
An early receiver SQLite connection leak was actually corrected and retested.
Linux first lacked Git (two errors); a disposable derived test image with Git
2.43.0 allowed them to run. The remaining Linux skip is the Compose client;
the corresponding real host Compose invocation passed. None is hidden as success.

Windows HTTP abort remains unresolved. In exact B archive's
`CodingHttpTest.test_authenticated_api_real_csrf_and_isolation`, expected 403
for `Origin: http://evil.test`, observed `ConnectionAbortedError [WinError 10053]`:

```text
test_coding_tasks.py:133 -> call:116 -> HTTPConnection.getresponse
-> HTTPResponse.begin -> _read_status -> socket.recv_into
```

Earlier full run similarly failed `CompletionApiTest.test_timeout_resume_authorization_reload_and_idempotency`
at an expected rejected-Origin 403. Later integrated passing is evidence for that
run only, not a diagnosis of the transport abort. Origin/CSRF, recognition usage
assertions and existing timeouts have not been weakened. Private full logs remain
in ignored `.validation`; public report includes hashes and synthetic summaries,
not private runtime captures, credentials or user transcripts.

Reproduce in an isolated checkout with Git, existing hashed requirements from
README and Python 3.12/3.13. Unix environment uses `:`; Windows PowerShell uses `;`:

```bash
PYTHONPATH=src:tests python3 -m unittest test_coding_tasks test_coding_bridge test_coding_delivery -v
PYTHONPATH=src:tests python3 -m unittest discover -s tests -v
node --check src/jarvis/interfaces/coding-tasks.js
git diff --check
```

For real Edge checks install Playwright **1.56.1 only in a development directory**
and set NODE_PATH to its node_modules; no browser/Node production dependency:

```bash
npm install --prefix .validation/coding-browser --ignore-scripts --no-audit --no-fund playwright@1.56.1
NODE_PATH="$PWD/.validation/coding-browser/node_modules" PYTHONPATH=src:tests python3 tests/browser/coding_tasks_browser.py
```

That harness creates synthetic accounts and a temporary SQLite store, starts a
loopback Jarvis server and closes it afterwards. It does not use production state
or send Telegram messages. Requires installed Edge; mobile is emulation, not a
phone. Linux controlled Docker checks use a local validation image with Python,
Argon2id and Git, network none and source mounted read-only. Connector build is
`docker build -f deploy/CodingBridge.Dockerfile -t jarvis-coding-bridge:validation .`;
it is not an OpenHands runtime execution.

No GGUF, Piper, Whisper or actual OpenHands coding task was launched for these
checks. No homei5 acceptance, model speed or €0 egress enforcement is inferred
from mocks, HTTP 200, JSON validity, image build or passing counts. The final
authorized test task scenario and immutable launcher/cleanup boundary remain
blocking prerequisites. See [deployment and restoration](coding-tasks-deployment.md).
