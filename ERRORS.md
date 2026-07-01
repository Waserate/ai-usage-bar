# ERRORS

Use this file to log approaches that fail more than twice during implementation or debugging.

## Format

- What did not work
- What worked instead
- Why it failed
- Note for next time

## 2026-07-01 Codex usage source selection

- What did not work
  Choosing the newest modified rollout file, choosing the newest rollout filename, and then using the active thread's latest `token_count.rate_limits` all produced wrong Codex usage values.
- What worked instead
  Use the same Codex Desktop source as the popup: authenticated `GET https://chatgpt.com/backend-api/wham/usage`, then parse `rate_limit.primary_window` and `rate_limit.secondary_window`.
- Why it failed
  Codex can keep appending fresh `token_count` events into older rollout files, and those `token_count.rate_limits` values are not the source used by the Desktop usage popup. The popup uses the `rate-limit-status` query, which fetches `/wham/usage`.
- Note for next time
  Treat rollout jsonl files as fallback/debug streams only. For UI parity with Codex Desktop, read `/backend-api/wham/usage` first and only fall back to rollout logs if auth/API access fails.
