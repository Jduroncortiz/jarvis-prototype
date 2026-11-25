# Persistent coding tasks: baseline and design

Starting revision: `14551a6df01bffe53b0d895f6988826b5a6b1f49` (#63).
The working tree was clean; remote branch matched. No coding-task backend,
OpenClaw dispatcher or `scripts/deploy_home.py` existed in this checkout.
`core/task.py` is conversational context, not an execution service; it is retained.

Three chained drafts: A durable backend/adapter; B authenticated web/Telegram;
C deployment, evidence and physical acceptance. No production actions.

Use a separate SQLite database under the existing protected state directory,
with transactional outbox/state transitions and a single leased worker. Web and
Telegram share this service, without LLM lifecycle calls. Account authorization
is checked against Jarvis on every operation. Administrators see only their own
tasks. Provider credentials never enter browser payloads.

Creation is deliberately at-most-once *attempted*, not exactly-once guaranteed.
A committed `creating` row precedes POST. An uncertain response/restart becomes
`unknown`; monitoring uses the client-generated conversation UUID. No automatic
second POST. Missing evidence is not failure or success. Cancellation is pending
until the dedicated sandbox is observed paused; shared sandboxes are not stopped.
No cleanup/delete operation is provided for recoverable tasks.

OpenHands digest supplied by user:
`sha256:17d0648956f9c181ca4ee18bd8e87a6e1bc1ddeee3862395a92bdb33d38653c8`.
Registry metadata (queried, not a container run) identifies source revision
`f4bfa7f9498110d3f193d9eea4f954305fdc70ac`. Contracts checked in that revision:
`openhands/app_server/app_conversation/{app_conversation_models,app_conversation_router}.py`,
`event/event_router.py`, `sandbox/sandbox_router.py`, and `settings/settings_router.py`.
The API accepts a caller conversation UUID, selected repository/base branch,
initial content and private flag; it returns a start-task, not completion.
No generic cancellation endpoint exists there. Sandbox pause is supported but
requires proof the sandbox belongs exclusively to this task. Event pagination
uses `page_id`/`next_page_id`; never interpret agent prose as verified tests.

Important compromise: the pinned server checks out `selected_branch` directly.
A prompt asking for a separate branch is not enforcement. Admission therefore
requires an operator-installed sandbox guard (Delivery C), a dedicated OpenHands
account and local-only inference/network policy. This feature stays disabled
until the operator validates that boundary. Jarvis cannot sandbox OpenHands
using its unprivileged web container. No Docker socket or arbitrary runtime URL.

User-reported homei5 evidence (not verified by agent): OpenClaw 2026.11.6
`06afb10`; host OpenHands bindings 127.0.0.1 and 172.17.0.1 port 3000; agent-server
digest `7a308731fed9ba6ace79e97fbab0b6e11fa48b8fe49510c5124163bc03ddf9d5`.
A historical paused sandbox/null execution/PR #1 does not prove completion.
Host access, installed OpenAPI and actual hook enforcement remain unvalidated.
