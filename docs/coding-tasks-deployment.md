# Delivery C: installation and physical acceptance (not deployed)

Three chained drafts start at #63 `14551a6…`:
A `codex/persistent-coding-tasks`, B `codex/coding-web-telegram`,
C `codex/coding-task-deployment`. Read [design](coding-tasks-design.md),
[backend](coding-tasks-backend.md), [workflow](coding-tasks-workflow.md).
Existing #61/#62/#63, accounts, conversation DB, models, voice, CA and 12
operator overlays are preserved. No production task, deployment, restart or
remote host command was executed by the agent.

## Admission boundary: do not skip

This installation is **disabled by default**. The pinned OpenHands source
loads project hooks optionally and swallows load errors. Merely copying
`.openhands/hooks.json` is not a security guarantee. Before setting the two
admission flags true, the operator must validate a dedicated OpenHands account
and sandbox launcher that:

1. Has no paid credentials, billing enablement, remote fallback or unrestricted
   internet-capable inference proxy. Only the explicitly allowlisted local
   runtime is reachable from the execution sandbox. Jarvis confirms active model
   and base URL from `/api/v1/settings` and requires NO_GROUPING before POST.
   Those observations do not replace network enforcement. Provider 402/429 stops
   or queues; it never changes provider. Observed usage is not authoritative quota.
2. Resolves a configured repository/base revision, mounts a trusted immutable
   manifest outside the agent's writable tree and runs
   `python3 coding_sandbox_guard.py --root REPO --manifest MANIFEST --initialize`
   **before** any tools; calls it without `--initialize` before subsequent tools.
   Manifest fields: repository, 40-hex base_sha, task_branch (`jarvis/task-UUID`).
   The guard checks origin, starts a separate branch and checks base ancestry.
   An agent-editable hook or branch instruction alone does not enforce this.
   Branch checks are not a shell sandbox: the launcher must isolate filesystem,
   credentials, git transport/protected branches and network independently.
3. Prevents cleanup/reaping of every nonterminal Jarvis conversation UUID,
   including unknown/disconnected/paused/cancel_pending and expired monitor leases.
   There is deliberately **no** automatic cleanup or DELETE in this integration.
   Existing external OpenClaw/OpenHands cleanup must be disabled for these tasks
   or made to consult their protected state. Jarvis cannot silently control an
   unknown external cleanup policy.

The repository provides the guard, service and probes, not an unvalidated patch
to a running launcher. The actual launcher's enforcement and cleanup integration
are mandatory physical prerequisites, still pending without homei5 access.
Do not set flags true simply to make a test pass. If the installed launcher cannot
enforce them, leave delegation disabled. This limitation is an acceptance blocker.

## Prepare without changing checkout/services

On the operator workstation/server, enter a persistent terminal first:

```bash
tmux new-session -A -s jarvis-coding
# If SSH disconnects: ssh again, then tmux attach -t jarvis-coding
set -euo pipefail
umask 077
WORK="$HOME/jarvis-prototype" # Set to the ACTUAL existing checkout.
cd "$WORK"
test -z "$(git status --porcelain)"
ENV_FILE="$WORK/.env.local"; test -r "$ENV_FILE"
CFG="$HOME/.config/jarvis/coding"; install -d -m 700 "$CFG"
```

First review the running project's metadata. Container names are operator inputs;
do not choose the first web/container on a multi-project host:

```bash
sudo docker ps --format '{{.ID}} {{.Names}} {{.Image}}'
read -r -p 'Existing Jarvis web container ID: ' WEB
test -n "$WEB"
PROJECT=$(sudo docker inspect "$WEB" --format '{{index .Config.Labels "com.docker.compose.project"}}')
RUNNING_WORK=$(sudo docker inspect "$WEB" --format '{{index .Config.Labels "com.docker.compose.project.working_dir"}}')
test "$(readlink -f "$WORK")" = "$(readlink -f "$RUNNING_WORK")"
mapfile -t FILES < <(sudo docker inspect "$WEB" --format '{{index .Config.Labels "com.docker.compose.project.config_files"}}' | tr ',' '\n')
test "${#FILES[@]}" -eq 12
for f in "${FILES[@]}"; do test -r "$f"; done
printf '%s\n' "${FILES[@]}" # Verify all 12, order, LAN/HTTPS/voice/recognition.
DC=(sudo docker compose --project-directory "$WORK" --project-name "$PROJECT" --env-file "$ENV_FILE")
for f in "${FILES[@]}"; do DC+=(-f "$f"); done
"${DC[@]}" config --quiet
```

Labels recover filenames, **not** environment variables. Keep `.env.local`,
shell exports and explicit profile/state paths. Do not replace configured model
or paths with defaults. Compose config output can contain secrets; keep private.

Extract the reviewed C revision to a separate directory, leaving live checkout
and services unchanged. Use the exact final C SHA from the PR report:

```bash
read -r -p 'Reviewed full C SHA: ' TARGET
test "${#TARGET}" -eq 40
git fetch origin codex/coding-task-deployment
test "$(git rev-parse "$TARGET^{commit}")" = "$TARGET"
BUNDLE=$(mktemp -d "$HOME/jarvis-coding-review.XXXXXX")
git archive "$TARGET" | tar -x -C "$BUNDLE"
cp -n "$BUNDLE/config/coding-tasks.example.json" "$CFG/policy.json" || test -r "$CFG/policy.json"
# Edit policy.json aliases, actual local profile/base URL and resolved SHA.
# Keep admission flags false until prerequisites above are verified.
# Create THREE DIFFERENT random secret files through the local secret manager.
# OpenHands key is an existing restricted account credential, not a new key
# guessed/generated by Jarvis. Never put secrets into command arguments/Git.
test -r "$CFG/openhands.key"; test -r "$CFG/bridge.key"; test -r "$CFG/evidence.key"
```

Provision read access for container UID/GID 10001 using the existing secret-file
policy (for example operator ownership, group 10001, mode 0640 for these *new*
policy/key files). A host-user-only mode 0600 file is not readable by an
unprivileged bind-mounted web secret unless its owner is UID 10001. Do not change
existing secret owners, recursively chmod state, or loosen CA private-key access.
Verify reading the new files as the actual web UID before enabling the worker;
do not print their contents. The operator still needs access for private backups.

User evidence reports OpenHands image
`ghcr.io/openhands/openhands@sha256:17d0648956f9c181ca4ee18bd8e87a6e1bc1ddeee3862395a92bdb33d38653c8`,
agent-server image
`ghcr.io/openhands/agent-server@sha256:7a308731fed9ba6ace79e97fbab0b6e11fa48b8fe49510c5124163bc03ddf9d5`.
Record `sudo docker inspect` image IDs/RepoDigests for the actual named containers
privately and compare. Do not pull/recreate/restart them to obtain evidence.
Read-only installed contract probe from host:

```bash
PYTHONPATH="$BUNDLE/src" python3 "$BUNDLE/scripts/probe_openhands_contract.py" \
  --origin http://127.0.0.1:3000 --key-file "$CFG/openhands.key" \
  --output "$CFG/installed-api-surface.json"
```

Host 127.0.0.1 does NOT reach homei5 from another machine or container. The user's
other observed binding is **172.17.0.1:3000**. Test that explicit address from
the actual web network with a **read-only** request; retain internal-only web/
runtime and no Docker socket. Host firewall must permit only the intended source
and port. Do not add unrestricted egress to web to make it work. No changes to
host bindings/firewall are performed by the script. If unreachable, installation
stays disabled pending an operator-reviewed restricted connectivity overlay.
For HTTPS endpoints provide existing CA via `--ca`; never disable verification.

## Dry-run, backup and installation (configuration only)

`scripts/deploy_home.py` did not exist in the baseline. This new scoped installer
never runs `up`, `restart`, `stop`, pulls OpenHands or changes its settings.
Its default is dry-run. Build arguments are structured arrays, not shell eval.
Set `CA` to the existing public CA file, not its private key; `STATE_DB` to the
actual web SQLite file, discovered from the preserved mounts, never a guess:

```bash
read -r -p 'Existing public CA path: ' CA; test -r "$CA"
read -r -p 'Existing web SQLite path: ' STATE_DB; test -f "$STATE_DB"
ARGS=(--project-directory "$WORK" --project-name "$PROJECT" --env-file "$ENV_FILE"
  --policy "$CFG/policy.json" --openhands-key "$CFG/openhands.key"
  --bridge-key "$CFG/bridge.key" --evidence-key "$CFG/evidence.key"
  --openhands-origin http://172.17.0.1:3000 --ca "$CA"
  --output "$CFG/compose.coding.json" --verify-container "$WEB" --check-compose
  --database "$STATE_DB" --backup-directory "$CFG")
for f in "${FILES[@]}"; do ARGS+=(--overlay "$f"); done
PYTHONPATH="$BUNDLE/src" python3 "$BUNDLE/scripts/deploy_home.py" "${ARGS[@]}" > "$CFG/plan.json"
# Review the private plan. No services or configuration changed yet.
# Before first rollout, back up model registry/CA/other state with the existing
# web-physical-validation.md procedure and preserve previous image IDs.
PREVIOUS=$(git rev-parse HEAD); printf '%s\n' "$PREVIOUS" > "$CFG/previous-sha"
"${DC[@]}" config --format json > "$CFG/previous-compose.json"
sudo docker inspect "$WEB" > "$CFG/previous-web.json"
# Add the task DB to ARGS on later updates, if it exists.
PYTHONPATH="$BUNDLE/src" python3 "$BUNDLE/scripts/deploy_home.py" "${ARGS[@]}" --install > "$CFG/install.json"
```

`--install` takes private backups of input dotenv, overlays, policy and three
keys, and consistent SQLite backups with SQLite's backup API; then atomically
writes the extra overlay. Repeat install with identical inputs is a no-op.
It does not migrate the account DB or overwrite existing secrets. Ensure backup
permissions/read access under the operator's existing sudo policy; do not chmod
the production state recursively. On later updates include `--database` for
`coding-tasks.sqlite3` and the receiver DB too. Preserve the model/CA backups
already required by the existing guide; the installer does not scan personal files.

No rollout is authorized by this document alone. **After separate operator
approval** and prerequisites, a future local update would be:

```bash
git switch --detach "$TARGET"
NEW=("${DC[@]}" -f "$CFG/compose.coding.json")
"${NEW[@]}" config --quiet
"${NEW[@]}" build jarvis-web
"${NEW[@]}" up -d --no-deps jarvis-web
```

Only web needs rebuilding. Retain the effective Recognition/Voice Dockerfile
selected by the 12 existing overlays. No runtime/model/tools/ingress rebuild,
model download, account bootstrap, activation or OpenHands restart.
For standalone Telegram, pass `--bot-token PRIVATE_FILE` to the config installer
and explicitly enable `--profile coding-telegram` when building/starting only
`jarvis-telegram`, after disabling the competing poller/webhook through its
operator. Its base image is pinned; it has no published port or Docker socket.
Prefer the existing OpenClaw stdin hook when preserving its bot receiver.

## Results and acceptance

Agent writes `.jarvis/result.json` in the configured server-owned workspace;
the adapter reads only that fixed path after `finished`. Agent test commands,
exit statuses and commits are **reported**, not independently verified.
Malformed/missing reports are explicit `result_error`/unavailable evidence,
not a claim of successful tests. Private API results expose provenance.
Separate local collector, only for an authorized isolated test repository:

```bash
# TASK_JSON is an authenticated export of the owner's task snapshot.
# REPO is its independently inspected task checkout; not the live Jarvis tree.
PYTHONPATH="$BUNDLE/src" python3 "$BUNDLE/scripts/collect_coding_evidence.py" \
  --workspace "$REPO" --task "$TASK_JSON" --output "$CFG/independent-result.json" \
  --timeout 300 -- python3 -m unittest discover -s tests
```

Collector refuses wrong branch/dirty tree, binds tests to revision/base and
records actual exit status (124 for test timeout). It does not submit results or
mark reviewed automatically. Inspect changes/tests before setting reviewed true.
An operator-only credential may upload the owner/task-bound envelope to
`POST /api/coding/evidence` over trusted HTTPS. Never share that credential with
the agent/Telegram/browser; normal cookies and bridge credentials cannot attest.
Only explicit independent passing tests, inspected changes and execution finished
can set review_ready. No auto-merge/deployment even then.

Physical acceptance checklist (still pending): one authorized **test** task
submitted through one interface, observed in both, browser background/reload,
connector and web interruption/recovery, same IDs/no second POST, cancel startup
and execution, independent changes/tests, unpaired/normal/other-admin refusal,
expired pairing, failed delivery with execution unchanged, quota failure without
fallback, launcher guard denial and cleanup protection. Record exact installed
SHA/images, API schema hash, times/errors and test revision privately. A paused
old conversation or PR #1 is not completion evidence. Do not use a production
repository merely to obtain this evidence.

Eight consecutive provider failures suspend the monitor, keeping execution
unknown/disconnected or cancellation pending. Web offers “Reanudar seguimiento”;
Telegram `/watch TASK_ID` uses the same owner-only operation. It resets the
monitor retry budget, never creation. Persisted suspension survives restart.
PR references are labelled provider_reported/unverified, not proof of correctness.

## Restoration

Do not roll back code while recoverable tasks lose monitoring. First inventory
nonterminal tasks and retain their DB/UUIDs, guard and cleanup exclusions. Keep
the new monitor running until they are reconciled/cancelled or a compatible
replacement is observing them. Disabling the UI does not stop execution.

Compare original 12 overlays/dotenv with private copies; use the original
`DC` array and preserved env, previous code SHA and exact previous web image.
The new overlay adds no new web network or port. Stop only the optional receiver
if explicitly approved; do not stop OpenHands/shared services. Recreate only web
after restoring its reviewed previous image/config. Never restore an old SQLite
backup over messages/tasks created since backup. Use an isolated copy to test
restoration, or explicitly reconcile later data first. Preserve CA and model
files; remove neither task DB nor outbox/inbox. Config-install rollback alone
is removing the *new extra* overlay from a future command, not editing the 12
existing files. No restore/deployment commands were executed by the agent.

## Validation boundaries

Controlled HTTP/worker/Telegram fixtures and real Edge desktop/mobile emulation
do not validate installed OpenClaw or OpenHands. Local new-connector Docker
build/smoke, if reported, is not the pinned OpenHands runtime. Public registry
source contract inspection is separate from installed `/openapi.json` probing.
No homei5, real Telegram notification, real coding execution, model benchmark,
12th private overlay or €0/network-enforcement acceptance is claimed. Windows
HTTP 10053 incidents stay separate; passing repeats do not establish their cause.
