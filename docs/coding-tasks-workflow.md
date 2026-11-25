# Delivery B: web and Telegram

Depends on Delivery A (`codex/persistent-coding-tasks`). `/tasks` is an
administrator-only view linked from the existing workspace. It recovers the
owner's server snapshots on load, pageshow, foreground and online events. Polls
never submit. A lost submission keeps its idempotency key and original payload
in owner-scoped **sessionStorage**, with a visible retry notice. No credentials
or session tokens are stored there. Errors retain the last rendered state.
Different tabs have independent intentional submissions; equal text is not
deduplicated. Task IDs, not chat selection or audio state, identify operations.
The page neither invokes nor changes voice, models or conversations.

Pairing: authenticated administrator clicks “Vincular Telegram”; sends the
single-use 256-bit code to the bot in a private `/pair CODE` command within five
minutes. Server maps verified sender **and** private chat to that account.
Group/channel/forwarded/bot messages are refused. `/api/coding/unpair` revokes
the link. Disabling/demoting the account immediately revokes task access from
both interfaces. Pairing is not Telegram login or a public webhook.

Two compatible connector modes, **choose one**:

1. Existing OpenClaw receiver invokes `PYTHONPATH=src python
   scripts/openclaw_dispatch.py` with the authenticated Telegram update JSON on
   stdin. Its service account alone reads the bridge secret. No fork watcher.
   Adapt the old invocation to this thin hook; no historical dispatcher source
   was present, so exact compatibility with undocumented positional arguments is
   not claimed. Never forward a public/unverified JSON body to this hook.
2. `PYTHONPATH=src python scripts/telegram_tasks.py` polls Bot API itself and
   persists update IDs/replies. Do not run it concurrently with OpenClaw's poller
   or an active webhook for the same bot. No implicit webhook deletion.

Commands: `/code ALIAS PROFILE instruction`, `/tasks`, `/task TASK_ID`,
`/cancel TASK_ID`. No hardcoded recipient. Submit retries use Telegram update ID,
so reconnect/restart cannot create another task for the same update. Receiver
database persists inbox and unsent replies; server outbox persists lifecycle
notifications. Failure to send does not change execution outcome. Delivery is
at-least-once: crash after Telegram accepted send but before ack can repeat a
notification, not execution. Task list remains authoritative. Notifications say
the actual state; no success checkmark for unknown/failed/timeout.

Connector environment (all secret paths outside Git):
`JARVIS_CODING_ORIGIN=https://jarvis.home`,
`JARVIS_CODING_BRIDGE_KEY_FILE`, `JARVIS_CODING_CA_FILE` (existing trusted CA),
and for standalone polling `TELEGRAM_BOT_TOKEN_FILE`,
`JARVIS_TELEGRAM_DATABASE` (protected persistent SQLite path).
Web service reads the same bridge key file. It is separate from OpenHands and
all Jarvis internal service secrets. Bridge endpoints accept that machine
credential only, not cookies; browser endpoints still require session/Origin/
CSRF. The trusted receiver is a privileged identity-verification boundary.
TLS validation stays enabled; no `verify=False`, arbitrary destination, paid
service or automatic billing enablement.

Controlled validation: `PYTHONPATH=src:tests python -m unittest
test_coding_tasks test_coding_bridge -v`. Includes real authenticated Jarvis HTTP,
pair expiry, cross-owner refusal, notification failure independent of execution,
receiver restart and duplicate update. Browser/mobile tests and real Telegram,
OpenClaw 2026.11.6 and homei5 acceptance must be reported separately. No messages
were sent to a real Telegram user as part of this implementation.

Real Edge desktop and mobile-emulation checks passed against isolated Jarvis
HTTP with a controlled provider: accepted POST/lost response, same-key retry,
reload, foreground, back navigation, visible cards without horizontal overflow,
cancellation and a second administrator denied access. Reproduce with Node
Playwright 1.56.1 installed outside production and Edge available:
`PYTHONPATH=src:tests python tests/browser/coding_tasks_browser.py`.
This is not Android hardware, real OpenHands or Telegram integration.

An initial Windows run failed with WinError 10053 while checking a rejected
Origin in `CodingHttpTest.test_authenticated_api_real_csrf_and_isolation`:
`HTTPConnection.getresponse → HTTPResponse.begin → _read_status → socket.recv_into`.
Expected HTTP 403, observed transport abort. A subsequent complete focused run
passed (17 tests, 8.124 s); the abort remains uninvestigated, not dismissed by the
repeat and no Origin/CSRF relaxation was made. A separate early receiver SQLite
connection leak was reproduced at temp-directory cleanup, fixed by explicit
context-managed close, and retested. These are distinct incidents.
