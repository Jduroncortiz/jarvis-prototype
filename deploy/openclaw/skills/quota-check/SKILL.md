---
name: quota-check
description: Check current OpenRouter spend and today's Gemini API requests, 429 rate limits, and fallback count.
---

# Quota & Rate-Limit Check

## When to trigger
Trigger when the user asks about API quotas, tokens left, rate limits, 429 errors, or OpenRouter usage.

## Procedure
1. Run this single command:
   curl -sk https://127.0.0.1:8444/api/quotas
2. Reply concisely with:
   - OpenRouter total & daily spend
   - Today's Google requests and 429s per model
   - Total fallbacks triggered today
