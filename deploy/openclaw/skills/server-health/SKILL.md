---
name: server-health
description: Check jarvis-host CPU, RAM, disk usage, temperatures, and Docker container status in a single low-token call.
---

# jarvis-host Server Health

## When to trigger
Trigger when the user asks about server status, health, resources, memory, disk space, temperatures, or running Docker containers.

## Procedure
1. Run this single command:
   curl -sk https://127.0.0.1:8444/api/system
2. Reply with a compact 4-6 line summary:
   - CPU %, load average, RAM used/total, Disk used/total, and temperature (if present)
   - Any non-running core containers (ignore exited oh-agent-server-* sandboxes, just mention their count if > 0)
