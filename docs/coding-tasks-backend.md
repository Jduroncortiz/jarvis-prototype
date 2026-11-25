# Delivery A: persistent backend

Opt-in, administrator-only, owner-isolated task service. Same SQLite-backed
service serves both interfaces; it does not use the conversational task state.
No model inference for submit/poll/cancel. Disabled unless
`JARVIS_CODING_POLICY_FILE`, `JARVIS_OPENHANDS_ORIGIN` and
`JARVIS_OPENHANDS_KEY_FILE` are configured. Origin is a server-owned private
numeric endpoint, never a browser-provided destination. HTTPS verifies CA trust.
The adapter never follows returned conversation URLs/session credentials.

Read the [baseline and trade-offs](coding-tasks-design.md) before enabling it.
API uses existing cookies, Origin, JSON and CSRF protections:

- `GET /api/coding/tasks`: own latest 100 tasks and configured aliases/profiles.
- `POST /api/coding/tasks`: exact fields repository (alias), profile,
  instruction, idempotency_key (16–100 ASCII URL-safe characters).
- `GET /api/coding/tasks/{id}` and `POST .../{id}/cancel` with `{}`.

Repository/base branch are resolved from policy; overrides/paths are rejected.
Base SHA is recorded if explicitly resolved by the operator, otherwise null.
`task_branch` is separate from base. Runtime branch enforcement requires the
admission guard; instructions alone are not security. Maximum 1 active task by
default (configurable up to 4), 1,000 stored tasks per owner, snapshots up to 100,
20 events/poll, 256 KiB/response, absolute 5 s per provider request, backoff capped
at 300 s. A 60 s database lease prevents concurrent polling/reposts. No raw event
transcripts or provider exception bodies in logs. No credentials in task payloads.

States: queued, creating, starting, running, unknown, disconnected, paused,
cancel_pending, cancelled, failed, completed. A monitoring error does not mean
execution stopped. Only explicit execution `finished` means execution completed;
PR existence, null status and sandbox PAUSED do not. Test/review status remains
unavailable until separately evidenced. A recovered creating task probes its
precommitted conversation UUID instead of repeating POST. If the provider never
accepted it, it remains unknown; operator reconciliation is necessary. There is
no unsupported exactly-once claim or automatic destructive cleanup.

Cancellation before creation is local. After creation it waits for the sandbox
identity and proves exclusive conversation ownership before supported pause.
It is not DELETE and never stops shared services. Pending cancellation remains
pending during transport failure. Pause confirmation means execution is paused,
not that the code/tests are successful or all sandbox files deleted.

Controlled checks: `PYTHONPATH=src:tests python -m unittest test_coding_tasks -v`.
Initial result: 10 tests pass, including real loopback HTTP/auth between adapter
and synthetic OpenHands contract server. No pinned OpenHands container execution,
real repository task, installed OpenAPI or homei5 acceptance yet. The digest's
source revision was obtained from public registry metadata, not inferred from
current upstream docs. [Pinned model/router source](https://github.com/OpenHands/OpenHands/tree/f4bfa7f9498110d3f193d9eea4f954305fdc70ac/openhands/app_server).

Database is separate `coding-tasks.sqlite3`; it does not migrate account/chat
tables or change `PRAGMA user_version` in the existing database. It is created
transactionally, version checked and mode 0600. Use SQLite backup while live, not
copying a busy database. Keep it on the existing persistent protected state
volume. Never discard it while tasks are recoverable.
