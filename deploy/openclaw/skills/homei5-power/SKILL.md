---
name: homei5-power
description: Shut down the homei5 Ubuntu server when the user asks casually via Telegram (e.g., "turn off the PC", "shut down homei5", "power off").
---

# homei5 Power Control

## When to trigger
Trigger when the user expresses casual intent to shut down or power off homei5 / the server / the PC.

## Safety Rule (Mandatory)
- Never shut down on the first message.
- Always ask first: "Confirm: shut down homei5 now? (yes/no)"
- Only proceed after explicit confirmation.

## Execution (after confirmation)
1. Run delayed shutdown in the background so the reply finishes sending:
   nohup sh -c 'sleep 4 && sudo /sbin/shutdown -h now' >/dev/null 2>&1 &
2. Reply immediately: "Shutting down homei5 now. Goodnight!"
