---
name: openhands-ops
description: Switch the active OpenHands default LLM profile (gemini-lite, Jarvis-OpenHands, openrouter-backup) or prune exited OpenHands sandbox containers.
---

# OpenHands Operations

## When to trigger
Trigger when the user wants to:
- Check or switch OpenHands' active LLM profile
- Clean up / prune exited oh-agent-server-* sandbox containers

## Procedures
- Check current profiles:
  curl -sk https://127.0.0.1:8444/api/config
- Switch default profile (gemini-lite, Jarvis-OpenHands, or openrouter-backup):
  curl -sk -X POST https://127.0.0.1:8444/api/config/openhands-profile -H "Content-Type: application/json" -d '{"profile":"<PROFILE_NAME>"}'
- Prune exited sandboxes:
  curl -sk -X POST https://127.0.0.1:8444/api/docker/prune-sandboxes

Reply with the updated active profile or the number of removed containers.
