---
name: auto-delegate-openhands
description: Automatically delegate coding, refactoring, debugging, repo edits, or complex multi-step tasks to the OpenHands worker to save chat tokens.
---

# Auto-Delegate to OpenHands

## When to trigger
Trigger automatically whenever the user asks for:
- Writing, editing, or refactoring code across files
- Debugging a repository, fixing tests, or creating PRs/commits
- Any complex, multi-step technical task that would consume heavy context

## Procedure
1. Identify the target repo (check ~/.openclaw/projects.json for aliases like dev1 or jarvis). Ask one brief question if unclear.
2. Do not read or edit the codebase directly in chat.
3. Dispatch immediately:
   python3 ~/.openclaw/skills/openhands-worker/dispatch.py "<clear task prompt>" "<owner/repo>"
4. Reply concisely with the dispatched task ID.
