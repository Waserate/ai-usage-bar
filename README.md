# AI Usage Bar

Small Windows floating overlay for Claude Code and Codex Desktop usage.

It shows two compact rows:

- Claude row: current session usage, weekly usage, and reset countdown.
- Codex row: current 5-hour usage, weekly usage, and reset countdown.
- Shared refresh button: click the circular arrow on the right to fetch now.

The overlay intentionally displays **used percent**. Codex Desktop's account popup displays **remaining percent**, so compare them as `overlay used = 100 - popup remaining`.

## Requirements

- Windows 10/11
- Python 3.10 or newer
- Claude Code already logged in on this machine
- Codex Desktop already logged in on this machine

No third-party Python package is required. The app uses Python standard library `tkinter`.

## Quick Start

Double-click:

```text
run-codex-usage-bar.cmd
```

Or run directly:

```powershell
pythonw .\codex_usage_bar.pyw
```

To create a Desktop shortcut:

```powershell
powershell -ExecutionPolicy Bypass -File .\scripts\create-desktop-shortcut.ps1
```

## Data Sources

Codex:

- Primary source: authenticated Codex Desktop usage endpoint, `https://chatgpt.com/backend-api/wham/usage`.
- Fallback: local Codex rollout logs under `%USERPROFILE%\.codex\sessions`.

Claude:

- Primary source: Claude OAuth usage API using `%USERPROFILE%\.claude\.credentials.json`.
- Fallback: local Claude project logs under `%USERPROFILE%\.claude\projects`.

No API keys are stored in this repository. The app reads each user's own local login/session files.

## Controls

- Left-click and drag: move the overlay.
- Refresh icon: refresh Claude and Codex usage immediately.
- Right-click: menu with refresh and quit.

## Files

- `codex_usage_bar.pyw`: main overlay app.
- `run-codex-usage-bar.cmd`: simple Windows launcher.
- `scripts/create-desktop-shortcut.ps1`: creates a Desktop shortcut.
- `assets/`: bundled logos used by the overlay.

## Troubleshooting

- If Codex shows `err`, open Codex Desktop once and confirm you are logged in.
- If Claude shows `err`, open Claude Code once and confirm usage credentials exist.
- If a number differs from Codex Desktop popup, remember the overlay shows used percent while the popup shows remaining percent.
- If the overlay is hidden behind another window, quit and relaunch it; the app sets itself topmost on startup.
