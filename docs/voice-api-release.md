# HV-AI-03 voice API release record

## Candidate and scope

Starting Jarvis HEAD was `0181aa7cc722acbaeaf0547acbcfbebadee3e678` on
`codex/coding-task-deployment`, clean and two commits ahead of its tracked
remote. The voice API implementation is in `src/jarvis/interfaces/voice_api.py`,
routed before browser authentication in `account_http.py`. The optional secret
overlay is `docker-compose.voice-api.yml`. This record and the focused secret
and deduplication fixes are the only changes prepared for this release. No
unrelated changes existed between the recorded implementation and starting HEAD.

The scoped Bearer credential enables GET `/api/v1/voice/capabilities` and POST
`/api/v1/voice/query`. Conversation history is in memory, bound to credential
principal and client ID, capped at 64 conversations and 12 turns, with a one
hour idle TTL. Request replies are cached by principal, client ID and request
ID, capped at 256 entries. A repeated ID with different effective text,
context or conversation ID returns 409. One inference request can run at a
time; another returns 429. A query without a conversation ID starts a new
conversation. Restart loses both histories and deduplication cache. Browser
`/api/chat` still requires its browser session and origin controls.

## Local verification and limits

The exact base plus voice overlay passed Compose config and built with
`deploy/Dockerfile` from the repository root. Required build inputs are
`requirements.auth.txt`, `requirements.tools-local.txt`, `src/` and `config/`.
The image includes pinned Python dependencies and timezone data. An isolated
`jarvis-web` container used the `fake-test` provider and a temporary Docker
secret, without publishing a host port. HTTP checks passed `/health`, `/ready`,
capabilities, valid and invalid Bearer auth, query, follow-up, duplicate,
conflicting request ID, conversation isolation and reset. Browser `/api/chat`
rejected a Bearer-only request. A separate local-provider container without
an inference runtime returned `/ready` 503, capabilities `ready=false`, and
query 503 `model_unavailable`. Existing voice API unit tests cover 429 busy,
disabled auth and validation. No real model inference was claimed.

The supplied HomeVoice 2.3.0-alpha.16 commit
`7ccde5d1e27f56bc848f62c17ef5910aebcda7b3` could not be fetched from
the connected HomeVoice repository, and no local Android checkout was found.
The Jarvis-side HTTP shape is verified, but exact client parsing, retry,
conversation-reset and error handling remain an integration gate. Obtain the
exact HomeVoice source or an authorized checkout before acceptance.

## Controlled delivery procedure (Operator steps)

1. Publish the exact candidate commit to GitHub only after approval. Record
   its full SHA, branch and immutable release identity. Do not infer identity
   from a branch name.
2. In an independent release checkout at that SHA, verify a clean tree and
   the SHA, then verify every actual Compose file, its order, environment file,
   Dockerfiles, source files, dependency locks and secret path exists. Run
   `docker compose` with those exact files and project name using `config
   --quiet`. Preserve all existing overlays and unpublished checkout work.
3. Identify the existing runtime by explicit container ID and inspect its
   Compose labels: project, working directory, ordered config files and image
   digest. Record the current revision, host paths, state mounts, model profile,
   ingress binding and working rollback command. Do not assume the documented
   example paths are installed paths.
4. Back up the actual web state, runtime state and configuration with a tested
   restore path. Provision a distinct, nonempty voice secret outside Git and
   `JARVIS_VOICE_TOKEN_PATH` pointing to its readable file. Preserve existing
   admin/runtime secrets and model files. A missing Compose secret blocks
   startup; an empty configured secret leaves the voice API disabled. Restrict
   ingress to approved HTTPS or private LAN/VPN transport. The base ingress
   binds `127.0.0.1:8080`; deployed overrides must be inspected.
5. Build and install only the intended services with the recorded Compose
   project and exact file set, appending `docker-compose.voice-api.yml` at the
   reviewed position. Do not replace a running project by guessing its name.
   Verify container image digest, `/health` 200, `/ready` 200, authenticated
   capabilities `ready=true`, one query and follow-up, invalid token 401,
   browser login/chat and existing model profile. Use disposable client IDs.
6. Connect HomeVoice alpha.16 over its approved transport. Verify the actual
   client request/response contract and evaluate a dialogue, reset, retry,
   busy and provider-unavailable behavior. Record observed version and result.
7. On failure, restore the verified previous image and exact Compose file set
   under the same known project. Restore backed-up state/configuration only
   when required by the observed migration; verify previous health, browser
   flow and model profile. Keep the candidate and evidence for diagnosis.

Only the local build and isolated probes above were performed. Publication,
production identity, backups, installation, HomeVoice connection, dialogue
evaluation and rollback rehearsal require Operator access and authorization.
