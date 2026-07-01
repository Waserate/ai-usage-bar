import json
import os
import sqlite3
import ssl
import time
import urllib.error
import urllib.request
from datetime import datetime, timezone
from pathlib import Path
import re
import tkinter as tk
from tkinter import font as tkfont

WINDOW_BG = "#00ff00"
PILL_FILL = "#17181b"
PILL_BORDER = "#2a2d31"
TEXT = "#f3efe6"
MUTED = "#a8a39b"
CREAM = "#f4e9d8"
ORANGE = "#ff8a3d"
RED = "#ff5c57"
GREEN = "#4ade80"
CLAUDE_BADGE = "#4a9eff"
CODEX_BADGE = "#4ade80"

CODEX_REFRESH_MS = 45_000
CLAUDE_REFRESH_API_MS = 1_800_000
CLAUDE_REFRESH_LOCAL_MS = 300_000
TICK_MS = 1_000
MAX_RECENT_FILES = 80
SEARCH_DAYS = 14

PILL_WIDTH = 314
PILL_HEIGHT = 70
ARC = 18

APP_DIR = Path(__file__).resolve().parent
ASSETS_DIR = APP_DIR / "assets"
CODEX_SESSIONS = Path.home() / ".codex" / "sessions"
CODEX_STATE_DB = Path.home() / ".codex" / "state_5.sqlite"
CODEX_AUTH = Path.home() / ".codex" / "auth.json"
CODEX_USAGE_URL = "https://chatgpt.com/backend-api/wham/usage"
CODEX_LOGO_PATH = ASSETS_DIR / "codex-color.png"
CLAUDE_LOGO_PATH = ASSETS_DIR / "claude-symbol.png"
CLAUDE_PROJECTS = Path.home() / ".claude" / "projects"
CLAUDE_CRED = Path.home() / ".claude" / ".credentials.json"
CLAUDE_CACHE = Path(os.environ.get("TEMP", "/tmp")) / "claude-overlay-cache.json"
CLAUDE_CACHE_TTL = 7200
CLAUDE_OAUTH_CLIENT_ID = "9d1c250a-e61b-44d9-88ed-5944d1962f5e"
CLAUDE_TOKEN_URL = "https://console.anthropic.com/v1/oauth/token"
CLAUDE_USAGE_URL = "https://api.anthropic.com/api/oauth/usage"
CLAUDE_LOCAL_LIMIT_5H = 3_400_000
CLAUDE_LOCAL_LIMIT_7D = 29_000_000
CLAUDE_WEEKLY_RESET_DOW = 1
CLAUDE_WEEKLY_RESET_HOUR = 4

_claude_backoff_until = 0.0
ROLLOUT_FILENAME_RE = re.compile(r"rollout-(\d{4}-\d{2}-\d{2})T(\d{2})-(\d{2})-(\d{2})-")


def parse_iso_timestamp(value):
    try:
        return datetime.fromisoformat(value.replace("Z", "+00:00")).timestamp()
    except Exception:
        return None


def format_compact_remaining(reset_epoch):
    remaining = max(0, int(reset_epoch - time.time()))
    days, rem = divmod(remaining, 86400)
    hours, rem = divmod(rem, 3600)
    minutes, _ = divmod(rem, 60)
    if days > 0:
        return f"{days}d {hours}h"
    return f"{hours}h {minutes}m"


def usage_color(percent):
    if percent >= 90:
        return RED
    if percent >= 75:
        return ORANGE
    return CREAM


def rollout_created_timestamp(path):
    match = ROLLOUT_FILENAME_RE.search(path.name)
    if not match:
        return None
    try:
        dt = datetime.strptime(
            f"{match.group(1)}T{match.group(2)}:{match.group(3)}:{match.group(4)}",
            "%Y-%m-%dT%H:%M:%S",
        )
        return dt.timestamp()
    except Exception:
        return None


def iter_recent_rollouts(limit_days=SEARCH_DAYS, max_files=MAX_RECENT_FILES):
    if not CODEX_SESSIONS.exists():
        return []

    cutoff = time.time() - (limit_days * 86400)
    paths = []
    for path in CODEX_SESSIONS.rglob("rollout-*.jsonl"):
        try:
            stat = path.stat()
        except OSError:
            continue
        if stat.st_mtime >= cutoff:
            created_at = rollout_created_timestamp(path)
            paths.append((created_at if created_at is not None else stat.st_mtime, path))
    paths.sort(key=lambda item: item[0], reverse=True)
    return [path for _, path in paths[:max_files]]


def normalize_rollout_path(raw_path):
    if not raw_path:
        return None
    cleaned = str(raw_path)
    if cleaned.startswith("\\\\?\\"):
        cleaned = cleaned[4:]
    return Path(cleaned)


def iter_recent_rollouts_from_state(max_files=MAX_RECENT_FILES):
    if not CODEX_STATE_DB.exists():
        return []

    rows = []
    try:
        with sqlite3.connect(CODEX_STATE_DB) as con:
            cur = con.cursor()
            for row in cur.execute(
                """
                select id, rollout_path, recency_at_ms, updated_at_ms, recency_at, updated_at
                from threads
                where rollout_path is not null and rollout_path != ''
                order by recency_at_ms desc, updated_at_ms desc, recency_at desc, updated_at desc
                limit ?
                """,
                (max_files,),
            ):
                thread_id, rollout_path, recency_at_ms, updated_at_ms, recency_at, updated_at = row
                path = normalize_rollout_path(rollout_path)
                if not path or not path.exists():
                    continue
                rows.append(
                    (
                        thread_id,
                        path,
                        float(recency_at_ms or 0),
                        float(updated_at_ms or 0),
                        float(recency_at or 0),
                        float(updated_at or 0),
                    )
                )
    except sqlite3.Error:
        return []
    return rows


def extract_latest_token_count(path):
    latest = None
    try:
        with path.open("r", encoding="utf-8", errors="ignore") as handle:
            for line in handle:
                if '"token_count"' not in line:
                    continue
                try:
                    data = json.loads(line)
                except json.JSONDecodeError:
                    continue
                if data.get("type") != "event_msg":
                    continue
                payload = data.get("payload") or {}
                if payload.get("type") != "token_count":
                    continue
                timestamp = parse_iso_timestamp(data.get("timestamp", ""))
                latest = (timestamp, payload)
    except OSError:
        return None
    return latest


def codex_read_auth():
    try:
        with CODEX_AUTH.open("r", encoding="utf-8") as handle:
            return json.load(handle)
    except Exception:
        return None


def codex_api_fetch():
    auth = codex_read_auth()
    tokens = (auth or {}).get("tokens") or {}
    access_token = tokens.get("access_token")
    if not access_token:
        return None

    headers = {
        "Authorization": f"Bearer {access_token}",
        "Accept": "application/json",
        "Content-Type": "application/json",
        "originator": "Codex Desktop",
        "OAI-Language": "en",
        "OAI-Product-Sku": "CODEX",
    }
    account_id = tokens.get("account_id")
    if account_id:
        headers["ChatGPT-Account-ID"] = account_id

    request = urllib.request.Request(CODEX_USAGE_URL, headers=headers)
    try:
        with urllib.request.urlopen(request, context=ssl.create_default_context(), timeout=15) as response:
            return json.loads(response.read().decode())
    except Exception:
        return None


def load_codex_api_usage():
    data = codex_api_fetch()
    rate_limit = (data or {}).get("rate_limit") or {}
    primary = rate_limit.get("primary_window") or {}
    secondary = rate_limit.get("secondary_window") or {}
    if "used_percent" not in primary or "reset_at" not in primary:
        return None
    if "used_percent" not in secondary or "reset_at" not in secondary:
        return None

    return {
        "primary_pct": float(primary["used_percent"]),
        "primary_resets_at": int(primary["reset_at"]),
        "weekly_pct": float(secondary["used_percent"]),
        "weekly_resets_at": int(secondary["reset_at"]),
        "source": "codex_api",
    }


def load_codex_rollout_usage():
    if not CODEX_SESSIONS.exists():
        return {"error": "No Codex sessions"}

    recent_threads = iter_recent_rollouts_from_state()
    if recent_threads:
        candidates = [
            {
                "thread_id": thread_id,
                "path": path,
                "recency_at_ms": recency_at_ms,
                "updated_at_ms": updated_at_ms,
                "recency_at": recency_at,
                "updated_at": updated_at,
            }
            for thread_id, path, recency_at_ms, updated_at_ms, recency_at, updated_at in recent_threads
        ]
    else:
        candidates = [{"thread_id": None, "path": path} for path in iter_recent_rollouts()]

    if not candidates:
        return {"error": "No rollout logs"}

    for candidate in candidates:
        path = candidate["path"]
        latest = extract_latest_token_count(path)
        if not latest:
            continue
        event_timestamp, payload = latest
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
            "source_thread_id": candidate.get("thread_id"),
            "source_file": str(path),
            "source_timestamp": float(event_timestamp or 0),
            "source_rollout_created_at": float(rollout_created_timestamp(path) or 0),
            "source_thread_recency_at_ms": float(candidate.get("recency_at_ms") or 0),
        }

    return {"error": "No usage events"}


def load_codex_usage():
    api_usage = load_codex_api_usage()
    if api_usage:
        return api_usage
    fallback = load_codex_rollout_usage()
    fallback["source"] = fallback.get("source", "rollout_fallback")
    return fallback


def claude_next_weekly_reset():
    now_local = datetime.now()
    days_ahead = (CLAUDE_WEEKLY_RESET_DOW - now_local.weekday()) % 7
    candidate = now_local.replace(
        hour=CLAUDE_WEEKLY_RESET_HOUR,
        minute=0,
        second=0,
        microsecond=0,
    )
    from datetime import timedelta
    candidate = candidate + timedelta(days=days_ahead)
    if candidate <= now_local:
        candidate = candidate + timedelta(days=7)
    return candidate.timestamp()


def claude_prev_weekly_reset():
    return claude_next_weekly_reset() - 7 * 86400


def load_claude_local_usage():
    if not CLAUDE_PROJECTS.exists():
        return None
    now = time.time()
    cutoff_7d = now - 7 * 86400
    events = []

    for path in CLAUDE_PROJECTS.rglob("*.jsonl"):
        try:
            if path.stat().st_mtime < cutoff_7d - 86400:
                continue
            with path.open("r", encoding="utf-8", errors="ignore") as handle:
                for line in handle:
                    if '"usage"' not in line or '"assistant"' not in line:
                        continue
                    try:
                        data = json.loads(line)
                    except Exception:
                        continue
                    ts = parse_iso_timestamp(data.get("timestamp", ""))
                    if ts is None or ts < cutoff_7d:
                        continue
                    usage = data.get("message", {}).get("usage") or {}
                    tokens = (
                        usage.get("input_tokens", 0)
                        + usage.get("output_tokens", 0)
                        + usage.get("cache_creation_input_tokens", 0)
                    )
                    if tokens <= 0:
                        continue
                    events.append((ts, tokens))
        except Exception:
            continue

    if not events:
        return None

    events.sort()
    weekly_start = claude_prev_weekly_reset()
    tok_7d = sum(tokens for ts, tokens in events if ts >= weekly_start)
    reset_7d = claude_next_weekly_reset()

    block_seconds = 5 * 3600
    blocks = []
    for ts, tokens in events:
        if blocks and ts < blocks[-1][1]:
            blocks[-1][2] += tokens
        else:
            start = ts - (ts % 3600)
            blocks.append([start, start + block_seconds, tokens])

    active = None
    for block in blocks:
        if block[0] <= now < block[1]:
            active = block
            break

    if active is None:
        tok_5h = 0
        reset_5h = now
    else:
        tok_5h = active[2]
        reset_5h = active[1]

    return {
        "primary_pct": min(100.0, 100.0 * tok_5h / CLAUDE_LOCAL_LIMIT_5H),
        "primary_resets_at": int(reset_5h),
        "weekly_pct": min(100.0, 100.0 * tok_7d / CLAUDE_LOCAL_LIMIT_7D),
        "weekly_resets_at": int(reset_7d),
        "source": "local",
    }


def claude_read_creds():
    try:
        with CLAUDE_CRED.open("r", encoding="utf-8") as handle:
            return json.load(handle)
    except Exception:
        return None


def claude_write_creds(data):
    try:
        with CLAUDE_CRED.open("w", encoding="utf-8") as handle:
            json.dump(data, handle, indent=2)
        return True
    except Exception:
        return False


def claude_refresh_token():
    creds = claude_read_creds()
    if not creds:
        return None
    inner = creds.get("claudeAiOauth", {})
    refresh_token = inner.get("refreshToken")
    if not refresh_token:
        return None

    body = json.dumps(
        {
            "grant_type": "refresh_token",
            "refresh_token": refresh_token,
            "client_id": CLAUDE_OAUTH_CLIENT_ID,
        }
    ).encode()
    request = urllib.request.Request(
        CLAUDE_TOKEN_URL,
        data=body,
        headers={"Content-Type": "application/json"},
    )
    try:
        with urllib.request.urlopen(request, context=ssl.create_default_context(), timeout=15) as response:
            data = json.loads(response.read().decode())
        access_token = data.get("access_token")
        if not access_token:
            return None
        inner["accessToken"] = access_token
        if data.get("refresh_token"):
            inner["refreshToken"] = data["refresh_token"]
        if data.get("expires_in"):
            inner["expiresAt"] = int((time.time() + data["expires_in"]) * 1000)
        creds["claudeAiOauth"] = inner
        claude_write_creds(creds)
        return access_token
    except Exception:
        return None


def claude_get_token():
    env_token = os.environ.get("CLAUDE_CODE_OAUTH_TOKEN")
    if env_token:
        return env_token
    creds = claude_read_creds()
    if not creds:
        return None
    inner = creds.get("claudeAiOauth", {})
    token = inner.get("accessToken")
    expires_at = inner.get("expiresAt")
    if expires_at and (expires_at / 1000) - time.time() < 300:
        refreshed = claude_refresh_token()
        if refreshed:
            return refreshed
    return token


def claude_read_cache_if_fresh():
    try:
        with CLAUDE_CACHE.open("r", encoding="utf-8") as handle:
            cache = json.load(handle)
        if time.time() - cache["ts"] >= CLAUDE_CACHE_TTL:
            return None
        data = cache["d"]
        resets_at = ((data.get("five_hour") or {}).get("resets_at"))
        if resets_at:
            parsed = parse_iso_timestamp(resets_at)
            if parsed and parsed <= time.time():
                return None
        return data
    except Exception:
        return None


def claude_api_fetch(token):
    global _claude_backoff_until
    if time.time() < _claude_backoff_until:
        return claude_read_cache_if_fresh()

    request = urllib.request.Request(
        CLAUDE_USAGE_URL,
        headers={
            "Authorization": f"Bearer {token}",
            "anthropic-beta": "oauth-2025-04-20",
            "Content-Type": "application/json",
        },
    )
    try:
        with urllib.request.urlopen(request, context=ssl.create_default_context(), timeout=15) as response:
            data = json.loads(response.read().decode())
        with CLAUDE_CACHE.open("w", encoding="utf-8") as handle:
            json.dump({"ts": time.time(), "d": data}, handle)
        return data
    except urllib.error.HTTPError as error:
        if error.code == 429:
            try:
                wait = int(error.headers.get("Retry-After", "600"))
            except Exception:
                wait = 600
            _claude_backoff_until = time.time() + max(wait, 60)
        elif error.code == 401:
            refreshed = claude_refresh_token()
            if refreshed and refreshed != token:
                return claude_api_fetch(refreshed)
    except Exception:
        pass

    return claude_read_cache_if_fresh()


def load_claude_usage():
    token = claude_get_token()
    if token:
        api_data = claude_api_fetch(token)
        if api_data:
            five_hour = api_data.get("five_hour") or {}
            seven_day = api_data.get("seven_day") or {}
            primary_reset = parse_iso_timestamp(five_hour.get("resets_at", ""))
            weekly_reset = parse_iso_timestamp(seven_day.get("resets_at", ""))
            if primary_reset and weekly_reset:
                return {
                    "primary_pct": float(five_hour.get("utilization", 0)),
                    "primary_resets_at": int(primary_reset),
                    "weekly_pct": float(seven_day.get("utilization", 0)),
                    "weekly_resets_at": int(weekly_reset),
                    "source": "api",
                }

    local_data = load_claude_local_usage()
    if local_data:
        return local_data
    return {"error": "No Claude usage"}


class UsageBarApp(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("AI Usage Bar")
        self.overrideredirect(True)
        self.attributes("-topmost", True)
        self.wm_attributes("-transparentcolor", WINDOW_BG)
        self.configure(bg=WINDOW_BG)

        self._drag_x = 0
        self._drag_y = 0
        self._pressed_refresh = False
        self._claude_usage = None
        self._codex_usage = None
        self._next_codex_refresh_at = 0.0
        self._next_claude_refresh_at = 0.0

        self._menu = tk.Menu(
            self,
            tearoff=0,
            bg=PILL_FILL,
            fg=TEXT,
            activebackground=PILL_BORDER,
            activeforeground=TEXT,
        )
        self._menu.add_command(label="Refresh all", command=self.manual_refresh)
        self._menu.add_separator()
        self._menu.add_command(label="Quit", command=self.destroy)

        self._font_main = tkfont.Font(family="Consolas", size=11, weight="bold")
        self._font_time = tkfont.Font(family="Consolas", size=10, weight="bold")
        self._font_badge = tkfont.Font(family="Segoe UI", size=7, weight="bold")
        self._font_refresh = tkfont.Font(family="Segoe UI Symbol", size=12, weight="bold")
        self._claude_logo_image = self._load_logo(CLAUDE_LOGO_PATH, target=20)
        self._codex_logo_image = self._load_logo(CODEX_LOGO_PATH, target=20)

        self.canvas = tk.Canvas(
            self,
            width=PILL_WIDTH,
            height=PILL_HEIGHT,
            bg=WINDOW_BG,
            highlightthickness=0,
            bd=0,
        )
        self.canvas.pack()
        self._build_canvas()
        self._position_default()
        self.manual_refresh()
        self._schedule_refresh()
        self._tick_countdown()

    def _build_canvas(self):
        self._draw_round_rect(1, 1, PILL_WIDTH - 1, PILL_HEIGHT - 1, ARC, fill=PILL_FILL, outline=PILL_BORDER)

        self.claude_logo = self.canvas.create_image(21, 20, image=self._claude_logo_image)
        self.codex_logo = self.canvas.create_image(21, 49, image=self._codex_logo_image)
        self.claude_warn = self.canvas.create_text(36, 20, text="", fill=ORANGE, font=self._font_badge, anchor="center")

        self.claude_items = self._create_row(46, 20)
        self.codex_items = self._create_row(42, 49)

        self.refresh_text = self.canvas.create_text(289, 35, text="↻", fill=MUTED, font=self._font_refresh, anchor="center")
        self._refresh_hitbox = (276, 20, 302, 50)

        self.canvas.bind("<ButtonPress-1>", self._left_click_start)
        self.canvas.bind("<B1-Motion>", self._drag_move)
        self.canvas.bind("<ButtonRelease-1>", self._left_click_end)
        self.canvas.bind("<Button-3>", self._show_menu)
        self.canvas.bind("<Motion>", self._on_motion)

    def _create_row(self, start_x, y):
        session_key = self.canvas.create_text(start_x, y, text="s", fill=TEXT, font=self._font_main, anchor="w")
        session_value = self.canvas.create_text(start_x + 14, y, text="--%", fill=TEXT, font=self._font_main, anchor="w")
        session_time = self.canvas.create_text(start_x + 54, y, text="--h --m", fill=CREAM, font=self._font_time, anchor="w")

        weekly_key = self.canvas.create_text(start_x + 122, y, text="w", fill=TEXT, font=self._font_main, anchor="w")
        weekly_value = self.canvas.create_text(start_x + 136, y, text="--%", fill=TEXT, font=self._font_main, anchor="w")
        weekly_time = self.canvas.create_text(start_x + 168, y, text="--d --h", fill=CREAM, font=self._font_time, anchor="w")

        return {
            "session_key": session_key,
            "session_value": session_value,
            "session_time": session_time,
            "weekly_key": weekly_key,
            "weekly_value": weekly_value,
            "weekly_time": weekly_time,
        }

    def _draw_round_rect(self, x1, y1, x2, y2, radius, fill, outline):
        points = [
            x1 + radius, y1,
            x2 - radius, y1,
            x2, y1,
            x2, y1 + radius,
            x2, y2 - radius,
            x2, y2,
            x2 - radius, y2,
            x1 + radius, y2,
            x1, y2,
            x1, y2 - radius,
            x1, y1 + radius,
            x1, y1,
        ]
        self.canvas.create_polygon(points, smooth=True, fill=fill, outline=outline, splinesteps=24)

    def _load_logo(self, path, target=20):
        try:
            image = tk.PhotoImage(file=str(path))
        except Exception:
            return None

        width = max(1, image.width())
        height = max(1, image.height())
        ratio = max(width / target, height / target, 1)
        step = max(1, int(round(ratio)))
        return image.subsample(step, step)

    def _position_default(self):
        screen_w = self.winfo_screenwidth()
        screen_h = self.winfo_screenheight()
        x = screen_w - PILL_WIDTH - 24
        y = screen_h - PILL_HEIGHT - 48
        self.geometry(f"{PILL_WIDTH}x{PILL_HEIGHT}+{x}+{y}")

    def _show_menu(self, event):
        try:
            self._menu.tk_popup(event.x_root, event.y_root)
        finally:
            self._menu.grab_release()

    def _point_in_refresh(self, x, y):
        x1, y1, x2, y2 = self._refresh_hitbox
        return x1 <= x <= x2 and y1 <= y <= y2

    def _left_click_start(self, event):
        self._drag_x = event.x_root - self.winfo_x()
        self._drag_y = event.y_root - self.winfo_y()
        self._pressed_refresh = self._point_in_refresh(event.x, event.y)

    def _left_click_end(self, event):
        if self._pressed_refresh and self._point_in_refresh(event.x, event.y):
            self.manual_refresh()
        self._pressed_refresh = False

    def _drag_move(self, event):
        if self._pressed_refresh:
            return
        x = event.x_root - self._drag_x
        y = event.y_root - self._drag_y
        self.geometry(f"+{x}+{y}")

    def _on_motion(self, event):
        if self._point_in_refresh(event.x, event.y):
            self.canvas.config(cursor="hand2")
            self.canvas.itemconfigure(self.refresh_text, fill=TEXT)
        else:
            self.canvas.config(cursor="")
            self.canvas.itemconfigure(self.refresh_text, fill=MUTED)

    def _set_error_row(self, items, session_text, weekly_text):
        self.canvas.itemconfigure(items["session_value"], text=session_text, fill=MUTED)
        self.canvas.itemconfigure(items["session_time"], text="", fill=MUTED)
        self.canvas.itemconfigure(items["weekly_value"], text=weekly_text, fill=MUTED)
        self.canvas.itemconfigure(items["weekly_time"], text="", fill=MUTED)

    def _render_row(self, items, usage):
        if not usage or "error" in usage:
            self._set_error_row(items, "err", "err")
            return RED

        primary_pct = max(0.0, min(100.0, float(usage["primary_pct"])))
        weekly_pct = max(0.0, min(100.0, float(usage["weekly_pct"])))
        self.canvas.itemconfigure(items["session_value"], text=f"{primary_pct:.0f}%", fill=TEXT)
        self.canvas.itemconfigure(
            items["session_time"],
            text=format_compact_remaining(int(usage["primary_resets_at"])),
            fill=CREAM,
        )
        self.canvas.itemconfigure(items["weekly_value"], text=f"{weekly_pct:.0f}%", fill=TEXT)
        self.canvas.itemconfigure(
            items["weekly_time"],
            text=format_compact_remaining(int(usage["weekly_resets_at"])),
            fill=CREAM,
        )
        return usage_color(primary_pct)

    def _render_usage(self):
        self._render_row(self.claude_items, self._claude_usage)
        self._render_row(self.codex_items, self._codex_usage)
        if isinstance(self._claude_usage, dict) and self._claude_usage.get("source") == "local":
            self.canvas.itemconfigure(self.claude_warn, text="!")
        else:
            self.canvas.itemconfigure(self.claude_warn, text="")

    def _refresh_claude_if_due(self, manual=False):
        now = time.time()
        if manual or now >= self._next_claude_refresh_at or self._claude_usage is None:
            self._claude_usage = load_claude_usage()
            interval = CLAUDE_REFRESH_API_MS
            if isinstance(self._claude_usage, dict) and self._claude_usage.get("source") == "local":
                interval = CLAUDE_REFRESH_LOCAL_MS
            self._next_claude_refresh_at = now + (interval / 1000)

    def _refresh_codex_if_due(self, manual=False):
        now = time.time()
        if manual or now >= self._next_codex_refresh_at or self._codex_usage is None:
            self._codex_usage = load_codex_usage()
            self._next_codex_refresh_at = now + (CODEX_REFRESH_MS / 1000)

    def refresh_usage(self, manual=False):
        self._refresh_claude_if_due(manual=manual)
        self._refresh_codex_if_due(manual=manual)
        self._render_usage()

    def manual_refresh(self):
        self.refresh_usage(manual=True)

    def _schedule_refresh(self):
        self.refresh_usage(manual=False)
        self.after(CODEX_REFRESH_MS, self._schedule_refresh)

    def _tick_countdown(self):
        if self._claude_usage and "error" not in self._claude_usage:
            self._render_usage()
        elif self._codex_usage and "error" not in self._codex_usage:
            self._render_usage()
        self.after(TICK_MS, self._tick_countdown)


def main():
    app = UsageBarApp()
    app.mainloop()


if __name__ == "__main__":
    main()
