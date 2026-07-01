# Codex Usage Bar Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Build a Windows floating Codex usage bar that reads local Codex session logs and displays primary usage, weekly usage, and a countdown to the primary reset.

**Architecture:** A single Python `.pyw` app will separate log parsing from UI rendering. The parser will scan recent Codex rollout logs for the newest `token_count` event, normalize it into one small data model, and the Tk/customtkinter UI will render a compact pill-style widget that refreshes on a timer.

**Tech Stack:** Python 3, customtkinter, local JSONL parsing on Windows

---

### Task 1: Scaffold the project files

**Files:**
- Create: `C:\Users\Admin\codex-usage-bar\codex_usage_bar.pyw`
- Create: `C:\Users\Admin\codex-usage-bar\README.md`

- [ ] **Step 1: Create the main script with imports, constants, and entrypoint**

```python
import customtkinter as ctk
import json
import time
from pathlib import Path

def main():
    app = UsageBarApp()
    app.mainloop()

if __name__ == "__main__":
    main()
```

- [ ] **Step 2: Create the README with install and run instructions**

```markdown
# Codex Usage Bar

## Install

```powershell
pip install customtkinter
```

## Run

```powershell
pythonw codex_usage_bar.pyw
```
```

### Task 2: Implement the Codex log reader

**Files:**
- Modify: `C:\Users\Admin\codex-usage-bar\codex_usage_bar.pyw`

- [ ] **Step 1: Write the parsing helpers**

```python
CODEX_SESSIONS = Path.home() / ".codex" / "sessions"

def iter_rollout_files(limit_days=7):
    cutoff = time.time() - (limit_days * 86400)
    files = []
    for path in CODEX_SESSIONS.rglob("rollout-*.jsonl"):
        try:
            stat = path.stat()
        except OSError:
            continue
        if stat.st_mtime >= cutoff:
            files.append((stat.st_mtime, path))
    files.sort(reverse=True)
    for _, path in files:
        yield path
```

- [ ] **Step 2: Extract the newest valid token_count record**

```python
def parse_usage_record(path):
    with path.open("r", encoding="utf-8", errors="ignore") as handle:
        latest = None
        for line in handle:
            try:
                data = json.loads(line)
            except json.JSONDecodeError:
                continue
            if data.get("type") != "event_msg":
                continue
            payload = data.get("payload") or {}
            if payload.get("type") != "token_count":
                continue
            latest = payload
        return latest
```

- [ ] **Step 3: Normalize the selected record**

```python
def load_latest_usage():
    for path in iter_rollout_files():
        payload = parse_usage_record(path)
        if not payload:
            continue
        rate_limits = payload.get("rate_limits") or {}
        primary = rate_limits.get("primary") or {}
        secondary = rate_limits.get("secondary") or {}
        if "used_percent" not in primary or "resets_at" not in primary:
            continue
        if "used_percent" not in secondary or "resets_at" not in secondary:
            continue
        return {
            "primary_pct": float(primary["used_percent"]),
            "primary_resets_at": int(primary["resets_at"]),
            "weekly_pct": float(secondary["used_percent"]),
            "weekly_resets_at": int(secondary["resets_at"]),
            "source_file": str(path),
        }
    return {"error": "No usage events"}
```

### Task 3: Build the floating pill UI

**Files:**
- Modify: `C:\Users\Admin\codex-usage-bar\codex_usage_bar.pyw`

- [ ] **Step 1: Add a compact bar widget**

```python
class UsageBarApp(ctk.CTk):
    def __init__(self):
        super().__init__()
        self.overrideredirect(True)
        self.attributes("-topmost", True)
        self.configure(fg_color="#101010")
```

- [ ] **Step 2: Render the text labels**

```python
self.value_label = ctk.CTkLabel(
    self,
    text="Loading Codex usage...",
    font=("Segoe UI Semibold", 14),
    text_color="#f4f1ea",
)
self.value_label.pack(padx=14, pady=10)
```

- [ ] **Step 3: Add drag behavior and right-click menu**

```python
self.bind("<ButtonPress-1>", self._start_drag)
self.bind("<B1-Motion>", self._on_drag)
self.bind("<Button-3>", self._show_menu)
```

### Task 4: Connect refresh and countdown behavior

**Files:**
- Modify: `C:\Users\Admin\codex-usage-bar\codex_usage_bar.pyw`

- [ ] **Step 1: Add countdown formatting**

```python
def format_countdown(reset_epoch):
    remaining = max(0, int(reset_epoch - time.time()))
    hours, rem = divmod(remaining, 3600)
    minutes, seconds = divmod(rem, 60)
    return f"{hours:02d}:{minutes:02d}:{seconds:02d}"
```

- [ ] **Step 2: Add periodic refresh**

```python
def schedule_refresh(self):
    self.refresh_usage()
    self.after(45000, self.schedule_refresh)
```

- [ ] **Step 3: Update the UI from normalized usage**

```python
def refresh_usage(self):
    usage = load_latest_usage()
    if "error" in usage:
        self.value_label.configure(text=usage["error"])
        return
    text = f"P {usage['primary_pct']:.0f}%   W {usage['weekly_pct']:.0f}%   {format_countdown(usage['primary_resets_at'])}"
    self.value_label.configure(text=text)
```

### Task 5: Verify and run

**Files:**
- Modify: `C:\Users\Admin\codex-usage-bar\README.md`

- [ ] **Step 1: Install dependency**

Run: `pip install customtkinter`
Expected: package already installed or installation succeeds

- [ ] **Step 2: Launch the app**

Run: `pythonw C:\Users\Admin\codex-usage-bar\codex_usage_bar.pyw`
Expected: floating bar appears near the lower-right area of the screen

- [ ] **Step 3: Verify current values**

Run: inspect `C:\Users\Admin\.codex\sessions\2026\06\13\rollout-*.jsonl`
Expected: displayed primary and weekly percentages match the newest `token_count` event

- [ ] **Step 4: Verify manual refresh and quit**

Run: right-click the widget
Expected: menu shows refresh and quit, and both actions work
