---
title: "Codex Usage Bar Design"
stage: session
topic: codex-usage-bar
created: 2026-06-13
updated: 2026-06-13
tags: [stage/session, topic/codex-usage-bar, topic/windows-widget]
---

# Codex Usage Bar

## Goal

Build a Windows floating usage bar for Codex that stays visible near the system clock and shows:

- Primary usage percent
- Weekly usage percent
- Countdown until the primary window resets

The bar should work without manual checking and should read directly from local Codex session logs on this machine.

## Scope

This first version includes:

- A Python `.pyw` desktop widget for Windows
- Always-on-top floating pill-style bar
- Automatic refresh from local Codex session logs
- Right-click actions for refresh and quit
- Clear fallback state when usage data cannot be read

This first version does not include:

- System tray integration
- Historical charts
- Cross-platform support
- Automatic startup installation

## Chosen Approach

Use a hybrid approach:

- Reuse the proven Tk/customtkinter overlay structure from the local `claude-overlay` project
- Replace the Claude-specific data source with a Codex log reader
- Restyle the layout into a slimmer pill that is closer to the `claude-usage-bar` reference

This was chosen because it minimizes implementation risk while still moving the UI toward the desired visual model.

## Data Source

The widget reads local files under:

- `C:\Users\Admin\.codex\sessions\**\rollout-*.jsonl`

The relevant records are log lines where:

- top-level `type == "event_msg"`
- `payload.type == "token_count"`

The widget should use the newest valid `token_count` event it can find and extract:

- `payload.rate_limits.primary.used_percent`
- `payload.rate_limits.primary.resets_at`
- `payload.rate_limits.secondary.used_percent`
- `payload.rate_limits.secondary.resets_at`

Additional optional fields that may be surfaced later but are not part of the first UI:

- `payload.info.total_token_usage.total_tokens`
- `payload.info.model_context_window`
- `payload.rate_limits.plan_type`

## Data Model

The internal model should normalize log data into one shape:

```text
{
  "primary_pct": number,
  "primary_resets_at": epoch_seconds,
  "weekly_pct": number,
  "weekly_resets_at": epoch_seconds,
  "source_file": string,
  "source_timestamp": epoch_seconds
}
```

If no valid record is found, the loader should return a structured error state rather than fake zero usage.

## Refresh Strategy

- Poll local logs every 45 seconds
- Allow manual refresh from the context menu
- Cache the most recent successful parse in memory for rendering stability

Reasoning:

- Local file reads are cheap
- Codex writes usage updates frequently enough that short polling is useful
- A sub-minute refresh keeps the timer feeling live without overcomplicating the implementation

## UI Design

The widget should be:

- Always on top
- Compact
- Drag-movable
- Positioned near the lower-right edge by default

### Default content

Single-row pill:

`P 44%   W 7%   02:14:33`

Where:

- `P` is primary usage
- `W` is weekly usage
- final value is countdown to the primary reset

### Color rules

- Under 75%: neutral light color
- 75% to 89%: warning orange
- 90% and above: alert red

The primary percentage controls the main accent color because it is the most time-sensitive limit.

### Failure states

If no valid usage record is found:

- show a compact error label such as `No Codex usage data`
- keep the widget responsive
- allow manual refresh

If the log schema appears to change:

- show `Schema changed`
- do not silently display stale or guessed percentages

## Components

Planned files:

- `codex_usage_bar.pyw`
  - app entrypoint
  - window creation
  - refresh loop
  - context menu

- `README.md`
  - install and run instructions

- `ERRORS.md`
  - debugging notes when an approach fails more than twice

Implementation can stay in one script for v1 as long as the parsing and rendering logic remain separated into small functions.

## Parsing Rules

- Search only recent rollout files first, newest modified first
- Stop once a valid and recent `token_count` event is found
- Parse timestamps defensively
- Ignore malformed JSON lines
- Ignore unrelated event types

This avoids scanning the entire Codex history every refresh.

## Error Handling

- Missing `.codex\sessions` directory: show `No Codex sessions`
- No matching `token_count` event: show `No usage events`
- Corrupt lines: skip them and continue
- Unexpected missing fields: treat as invalid record and continue searching

The widget should fail soft and remain visible unless the user quits.

## Testing Strategy

Manual verification for v1:

1. Launch the widget on this machine
2. Confirm it finds current Codex usage from local logs
3. Confirm displayed primary and weekly percentages match recent session records
4. Confirm countdown moves correctly toward the primary reset
5. Confirm warning colors change at the threshold boundaries
6. Confirm refresh and quit work from right-click

Lightweight code-level checks can be added for:

- timestamp parsing
- record extraction from sample lines
- newest-valid-record selection

## Risks

### Internal schema drift

Codex session logs are an internal local format and may change in the future. The implementation should isolate parsing logic so schema updates only affect one area.

### No stable external API

This design intentionally avoids depending on an external Codex usage API because local logs already contain the needed data on this machine.

### UI fidelity vs implementation speed

The first version favors a compact Tk-based pill over a more complex per-pixel translucent renderer. This is a deliberate tradeoff to get a reliable working widget first.

## Success Criteria

The design is successful if:

- the widget starts with one command
- it shows primary and weekly usage without manual checking
- it updates itself from local Codex logs
- it remains readable at a glance near the Windows clock
- it degrades honestly when data is unavailable

## Out of Scope Follow-ups

Possible future improvements:

- tray icon mode
- startup shortcut helper
- richer tooltip with token counts and plan type
- optional context-window display mode
- polished translucent rendering closer to the reference project
