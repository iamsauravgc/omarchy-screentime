#!/usr/bin/python3 -I
"""Screen Time tracker for the Omarchy shell plugin.

  screentime.py track           sample the focused window every few seconds and
                                print a JSON report line now and then (run by
                                the plugin's service; "report" on stdin asks for
                                one at once)
  screentime.py report [--json] print today / this week / this month
  screentime.py limit app|site NAME 1h30m|45m|off
                                set or clear a daily limit
  screentime.py limits          list daily limits and today's use
  screentime.py category app|site NAME work|learning|social|entertainment|communication|other
                                move an app or site to another category
  screentime.py categories      today's time by category, and your choices
  screentime.py forget SITE     erase a website from the history (its time
                                moves to "Other websites")
  screentime.py weekly on|off   the Sunday-evening weekly report notification
  screentime.py break 50m|off   remind me to take a break after this long
                                at the screen without one

Counted: the focused app (an Omarchy web app under its own name), and in a browser the site named in the tab title.
Private and incognito windows count under "Other websites", never by site name.
Not counted: a locked screen, a display that is off, idle time (including when
Stay Awake is enabled), and time asleep. Everything stays on this computer in
~/.local/share/omarchy-screentime/usage.db.
"""
import datetime as dt
import glob
import json
import os
import re
import select
import sqlite3
import subprocess
import sys
import time

INTERVAL = 5            # seconds between samples
REPORT_EVERY = 30       # seconds between unprompted reports
TOP = 8                 # apps / sites listed per period
RECEIPT_LINES = 7       # lines on a printed receipt, the rest summed in the last
DATA_DIR = os.path.expanduser("~/.local/share/omarchy-screentime")
DB = os.path.join(DATA_DIR, "usage.db")

BROWSERS = {
    "brave-browser": "Brave", "brave": "Brave", "google-chrome": "Chrome",
    "chromium": "Chromium", "firefox": "Firefox", "zen": "Zen",
    "librewolf": "LibreWolf", "vivaldi-stable": "Vivaldi", "microsoft-edge": "Edge",
    "org.qutebrowser.qutebrowser": "qutebrowser",
}
BROWSER_NAMES = set(BROWSERS.values())
# Private / incognito windows. Brave and Chrome do not mark them in the window
# title, but such a window opens on a "New Private Tab" / "New Incognito tab"
# page, and Hyprland keeps that first title for the window's whole life.
# Firefox and some others do mark the title itself.
PRIVATE_FIRST_TITLE = re.compile(r"^(New Private Tab|New Incognito Tab|Private Browsing)", re.I)
PRIVATE_TITLE = re.compile(r"\((Incognito|Private)\)\s*$|Private Browsing\s*$", re.I)
PRIVATE_SITE = "Other websites"   # where private browsing time goes: no site name
# Chromium-family browsers save every normal tab's title to Sessions/Session_*
# a few seconds after it changes, and never save private tabs. A page whose title
# is not there is in a private window, however that window was opened.
SESSION_DIRS = {
    "brave-browser": "BraveSoftware/Brave-Browser", "brave": "BraveSoftware/Brave-Browser",
    "google-chrome": "google-chrome", "chromium": "chromium",
    "vivaldi-stable": "vivaldi", "microsoft-edge": "microsoft-edge",
}
SESSION_SUFFIX = {"brave-browser": "Brave", "brave": "Brave", "google-chrome": "Google Chrome",
                  "chromium": "Chromium", "vivaldi-stable": "Vivaldi", "microsoft-edge": "Microsoft Edge"}
SESSION_WAIT = 4          # seconds a known normal window gets for a new page to be saved
APP_NAMES = {
    "foot": "Terminal", "alacritty": "Terminal", "kitty": "Terminal",
    "com.mitchellh.ghostty": "Terminal", "org.omarchy.terminal": "Terminal",
    "code": "VS Code", "code-oss": "VS Code", "cursor": "Cursor",
    "org.gnome.nautilus": "Files", "folio": "Files", "spotify": "Spotify",
    "discord": "Discord", "vesktop": "Discord", "obsidian": "Obsidian",
    "mpv": "mpv", "org.telegram.desktop": "Telegram", "telegramdesktop": "Telegram",
    "steam": "Steam", "signal": "Signal", "slack": "Slack", "zoom": "Zoom",
}
# Sites recognised in a tab title, checked in order.
SITES = [
    ("YouTube", r"YouTube"), ("Netflix", r"\bNetflix$"), ("ChatGPT", r"ChatGPT"),
    ("Claude", r"\bClaude\b"), ("Gmail", r"\bGmail\b"), ("GitHub", r"\bGitHub\b"),
    ("Facebook", r"\bFacebook\b"), ("Instagram", r"\bInstagram\b"),
    ("X", r"(^|\s)/ X$|^X$"), ("Reddit", r"\bReddit\b|\br/\w+"),
    ("WhatsApp", r"WhatsApp"), ("LinkedIn", r"LinkedIn"), ("Twitch", r"\bTwitch\b"),
    ("Stack Overflow", r"Stack Overflow"), ("Wikipedia", r"Wikipedia"),
    ("Google", r"Google Search$|^Google$"), ("Spotify", r"\bSpotify\b"),
]
# Categories, in the order the card offers them. Every app and site falls in
# one: the user's own choice if they made one, else the default below, else
# "other". A browser is not given one: its time goes to the sites it showed.
CATEGORIES = ("work", "learning", "social", "entertainment", "communication", "other")
DEFAULT_CATEGORY = {
    # apps
    "Terminal": "work", "VS Code": "work", "Cursor": "work", "Files": "work",
    "Obsidian": "work", "Zed": "work", "Neovim": "work", "LibreOffice": "work",
    "Discord": "communication", "Telegram": "communication", "Signal": "communication",
    "Slack": "communication", "Zoom": "communication",
    "Spotify": "entertainment", "mpv": "entertainment", "Steam": "entertainment",
    # sites (and Omarchy web apps of the same name)
    "GitHub": "work", "Stack Overflow": "work", "ChatGPT": "work", "Claude": "work",
    "Google": "work", "Wikipedia": "learning",
    "YouTube": "entertainment", "Netflix": "entertainment", "Twitch": "entertainment",
    "Facebook": "social", "Instagram": "social", "X": "social", "Reddit": "social",
    "LinkedIn": "social",
    "WhatsApp": "communication", "Gmail": "communication",
    # more apps and sites, named the way they show in the card
    "Vscode": "work", "Code": "work", "Ghostty": "work", "Kitty": "work",
    "Notion": "work", "Figma": "work", "Jira": "work", "Confluence": "work",
    "Linear": "work", "Vercel": "work", "Supabase": "work", "Google Cloud console": "work",
    "Google Docs": "work", "Google Sheets": "work", "Google Drive": "work",
    "Coursera": "learning", "Udemy": "learning", "Khan Academy": "learning",
    "Duolingo": "learning", "MDN Web Docs": "learning", "freeCodeCamp": "learning",
    "Prime Video": "entertainment", "Disney+": "entertainment", "Hulu": "entertainment",
    "TikTok": "social", "Pinterest": "social", "Threads": "social", "Bluesky": "social",
    "Messenger": "communication", "Outlook": "communication",
}
MAX_NAME = 40
MAX_LIMIT = 24 * 3600
LIMIT_KINDS = ("app", "site")
WEEKLY_HOUR = 20        # the weekly report goes out on Sunday from 20:00
PICKUP_AWAY = 30        # seconds away (locked, idle, display off, asleep) before
                        # coming back counts as a new pickup
BREAK_AWAY = 240        # seconds away that count as a break and end a session
DEFAULT_BREAK = 50      # minutes; the break reminder's default
MAX_BREAK = 240
NOTIFY_GLYPH = "\U000F051B"   # md-timer_outline


# ---------------------------------------------------------------- storage

def secure_storage():
    """Keep the history private to this user: the folder 0700, the database
    and any SQLite side files 0600. Also tightens history recorded by older
    versions, which was created with the default (often world-readable) modes."""
    os.umask(0o077)   # anything created from here on, journals included, is ours only
    os.makedirs(DATA_DIR, mode=0o700, exist_ok=True)
    if os.path.islink(DATA_DIR) or not os.path.isdir(DATA_DIR):
        sys.exit(f"screentime: {DATA_DIR} is not a plain directory; refusing to use it")
    os.chmod(DATA_DIR, 0o700)
    for path in (DB, DB + "-journal", DB + "-wal", DB + "-shm"):
        try:
            fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW)
        except FileNotFoundError:
            continue
        except OSError as e:
            sys.exit(f"screentime: cannot secure {path}: {e}")
        try:
            os.fchmod(fd, 0o600)
        finally:
            os.close(fd)


def connect():
    secure_storage()
    con = sqlite3.connect(DB, timeout=10)
    con.execute("PRAGMA secure_delete=ON")   # erased rows are overwritten, not left behind
    con.execute("""CREATE TABLE IF NOT EXISTS usage (
        day TEXT NOT NULL, app TEXT NOT NULL, site TEXT NOT NULL DEFAULT '',
        seconds INTEGER NOT NULL DEFAULT 0, PRIMARY KEY (day, app, site))""")
    con.execute("""CREATE TABLE IF NOT EXISTS hourly (
        day TEXT NOT NULL, hour INTEGER NOT NULL, seconds INTEGER NOT NULL DEFAULT 0,
        PRIMARY KEY (day, hour))""")
    con.execute("""CREATE TABLE IF NOT EXISTS limits (
        kind TEXT NOT NULL, name TEXT NOT NULL, seconds INTEGER NOT NULL,
        PRIMARY KEY (kind, name))""")
    # One row per notification already sent, so a restart never repeats one.
    con.execute("""CREATE TABLE IF NOT EXISTS sent (key TEXT PRIMARY KEY, at INTEGER NOT NULL)""")
    con.execute("""CREATE TABLE IF NOT EXISTS settings (key TEXT PRIMARY KEY, value TEXT NOT NULL)""")
    # Per day: how many times you came back to the screen, and the longest
    # stretch (seconds) without a break.
    con.execute("""CREATE TABLE IF NOT EXISTS daily (
        day TEXT PRIMARY KEY, pickups INTEGER NOT NULL DEFAULT 0,
        longest INTEGER NOT NULL DEFAULT 0)""")
    # Categories the user picked; anything not listed keeps its default.
    con.execute("""CREATE TABLE IF NOT EXISTS categories (
        kind TEXT NOT NULL, name TEXT NOT NULL, category TEXT NOT NULL,
        PRIMARY KEY (kind, name))""")
    con.commit()
    return con


def setting(con, key, default):
    row = con.execute("SELECT value FROM settings WHERE key=?", (key,)).fetchone()
    return row[0] if row else default


def set_setting(con, key, value):
    con.execute("INSERT INTO settings(key, value) VALUES (?,?) "
                "ON CONFLICT(key) DO UPDATE SET value=excluded.value", (key, str(value)))
    con.commit()


def weekly_enabled(con):
    return setting(con, "weekly", "on") == "on"


def break_minutes(con):
    """Minutes at the screen before a break reminder; 0 means off."""
    try:
        return max(0, min(MAX_BREAK, int(setting(con, "break", DEFAULT_BREAK))))
    except ValueError:
        return DEFAULT_BREAK


def set_break(con, minutes):
    minutes = int(minutes)
    if not 0 <= minutes <= MAX_BREAK:
        return False
    set_setting(con, "break", minutes)
    return True


def set_limit(con, kind, name, seconds):
    """seconds <= 0 clears the limit. Returns False for anything out of range."""
    name = clean(name)
    if kind not in LIMIT_KINDS or not name or name == "Other":
        return False
    seconds = int(seconds)
    if seconds <= 0:
        con.execute("DELETE FROM limits WHERE kind=? AND name=?", (kind, name))
    elif seconds <= MAX_LIMIT:
        con.execute("INSERT INTO limits(kind, name, seconds) VALUES (?,?,?) "
                    "ON CONFLICT(kind, name) DO UPDATE SET seconds=excluded.seconds",
                    (kind, name, seconds))
    else:
        return False
    con.commit()
    return True


def chosen_categories(con):
    return {(k, n): c for k, n, c in con.execute("SELECT kind, name, category FROM categories")
            if c in CATEGORIES}


def category_of(chosen, kind, name):
    """The category of an app or site, or "" for a browser (its sites carry it)."""
    if kind == "app" and name in BROWSER_NAMES:
        return ""
    return chosen.get((kind, name)) or DEFAULT_CATEGORY.get(name, "other")


def set_category(con, kind, name, category):
    """Put an app or site in a category. Picking its default forgets the choice."""
    name = clean(name)
    if (kind not in LIMIT_KINDS or not name or name == "Other" or category not in CATEGORIES
            or (kind == "app" and name in BROWSER_NAMES)):
        return False
    if category == DEFAULT_CATEGORY.get(name, "other"):
        con.execute("DELETE FROM categories WHERE kind=? AND name=?", (kind, name))
    else:
        con.execute("INSERT INTO categories(kind, name, category) VALUES (?,?,?) "
                    "ON CONFLICT(kind, name) DO UPDATE SET category=excluded.category",
                    (kind, name, category))
    con.commit()
    return True


def by_category(con, start, end, chosen):
    """Seconds per category between two days, largest first. Browser time is
    split by the site on screen; everything else goes by app."""
    sums = {}
    for app, site, seconds in con.execute(
            "SELECT app, site, SUM(seconds) FROM usage WHERE day BETWEEN ? AND ? "
            "GROUP BY app, site", (start, end)):
        cat = category_of(chosen, "site", site) if site else category_of(chosen, "app", app)
        cat = cat or "other"
        sums[cat] = sums.get(cat, 0) + seconds
    return [{"name": c, "seconds": s}
            for c, s in sorted(sums.items(), key=lambda kv: -kv[1]) if s > 0]


def forget_site(con, name):
    """Erase a website from the history. Its time stays in the totals but moves
    to "Other websites", and its category, limit and notification marks go.
    Returns the seconds moved, or None if the name was never recorded."""
    name = clean(name)
    if not name or name == PRIVATE_SITE:
        return None
    rows = con.execute("SELECT day, app, seconds FROM usage WHERE site=?", (name,)).fetchall()
    known = rows or con.execute("SELECT 1 FROM categories WHERE kind='site' AND name=? UNION "
                                "SELECT 1 FROM limits WHERE kind='site' AND name=?",
                                (name, name)).fetchone()
    if not known:
        return None
    for day, app, seconds in rows:
        con.execute("""INSERT INTO usage(day, app, site, seconds) VALUES (?,?,?,?)
            ON CONFLICT(day, app, site) DO UPDATE SET seconds = seconds + excluded.seconds""",
                    (day, app, PRIVATE_SITE, seconds))
    con.execute("DELETE FROM usage WHERE site=?", (name,))
    con.execute("DELETE FROM categories WHERE kind='site' AND name=?", (name,))
    con.execute("DELETE FROM limits WHERE kind='site' AND name=?", (name,))
    con.execute("DELETE FROM sent WHERE key LIKE 'limit:%:site:' || ?", (name,))
    con.commit()
    con.execute("VACUUM")                     # rewrite the file without the old pages
    return sum(r[2] for r in rows)


def used_today(con, kind, name, day):
    column = "app" if kind == "app" else "site"
    return con.execute(f"SELECT COALESCE(SUM(seconds),0) FROM usage WHERE day=? AND {column}=?",
                       (day, name)).fetchone()[0]


def limits_today(con):
    day = dt.date.today().isoformat()
    return [{"kind": k, "name": n, "seconds": s, "used": used_today(con, k, n, day)}
            for k, n, s in con.execute("SELECT kind, name, seconds FROM limits ORDER BY kind, name")]


def parse_duration(text):
    text = (text or "").strip().lower()
    if text in ("off", "none", "0", "clear"):
        return 0
    m = re.fullmatch(r"(?:(\d+)\s*h)?\s*(?:(\d+)\s*m(?:in)?)?", text)
    if not m or not any(m.groups()):
        if text.isdigit():
            return int(text) * 60
        raise ValueError(f"not a duration: {text!r} (try 45m, 1h or 1h30m)")
    return int(m.group(1) or 0) * 3600 + int(m.group(2) or 0) * 60


def add(con, app, site, seconds):
    now = dt.datetime.now()
    day = now.date().isoformat()
    con.execute("""INSERT INTO usage(day, app, site, seconds) VALUES (?,?,?,?)
        ON CONFLICT(day, app, site) DO UPDATE SET seconds = seconds + excluded.seconds""",
                (day, app, site, seconds))
    con.execute("""INSERT INTO hourly(day, hour, seconds) VALUES (?,?,?)
        ON CONFLICT(day, hour) DO UPDATE SET seconds = seconds + excluded.seconds""",
                (day, now.hour, seconds))
    con.commit()


# ---------------------------------------------------------------- sampling

def hypr_env():
    env = {k: v for k, v in os.environ.items() if k in ("PATH", "HOME", "XDG_RUNTIME_DIR", "LANG")}
    env.setdefault("PATH", "/usr/local/bin:/usr/bin")
    run = env.get("XDG_RUNTIME_DIR", f"/run/user/{os.getuid()}")
    env["XDG_RUNTIME_DIR"] = run
    sockets = sorted(glob.glob(f"{run}/hypr/*/.socket.sock"), key=os.path.getmtime)
    if sockets:
        env["HYPRLAND_INSTANCE_SIGNATURE"] = os.path.basename(os.path.dirname(sockets[-1]))
    return env


def run(cmd, env):
    try:
        return subprocess.run(cmd, env=env, capture_output=True, text=True, timeout=3).stdout.strip()
    except Exception:
        return ""


def run_json(cmd, env):
    try:
        return json.loads(run(cmd, env) or "null")
    except ValueError:
        return None


def clean(text):
    text = re.sub(r"[\x00-\x1f\x7f]", "", str(text or "")).strip()
    return text[:MAX_NAME]


# Chromium-family browsers name a web app's window "<browser>-<host>__<path>-<profile>",
# e.g. chrome-discord.com__channels_@me-Default (how omarchy-launch-webapp opens them).
WEBAPP_CLASS = re.compile(r"^(?:chrome|chromium|brave|msedge|vivaldi|opera|helium)-([a-z0-9.-]+\.[a-z]{2,})__", re.I)
WEBAPP_HOSTS = {
    "youtube.com": "YouTube", "web.whatsapp.com": "WhatsApp", "chatgpt.com": "ChatGPT",
    "claude.ai": "Claude", "x.com": "X", "mail.google.com": "Gmail", "github.com": "GitHub",
    "app.hey.com": "HEY", "launchpad.37signals.com": "Basecamp", "discord.com": "Discord",
}
_webapps = {"names": None, "loaded": 0.0}


def host_of(url):
    m = re.match(r"^\s*https?://([^/:?#\s]+)", url or "", re.I)
    host = m.group(1).lower() if m else ""
    return host[4:] if host.startswith("www.") else host


def webapp_names():
    """host -> Name from the web-app launchers in ~/.local/share/applications,
    so an Omarchy web app is listed under the name its launcher shows."""
    now = time.time()
    if _webapps["names"] is not None and now - _webapps["loaded"] < 300:
        return _webapps["names"]
    names = {}
    for path in glob.glob(os.path.expanduser("~/.local/share/applications/*.desktop"))[:500]:
        try:
            with open(path, encoding="utf-8", errors="replace") as f:
                text = f.read(20000)
        except OSError:
            continue
        name = re.search(r"^Name=(.+)$", text, re.M)
        exe = re.search(r"^Exec=.*?(?:omarchy-launch-webapp\s+|--app=)[\"']?(https?://\S+?)[\"']?(?:\s|$)", text, re.M)
        if name and exe and host_of(exe.group(1)):
            names.setdefault(host_of(exe.group(1)), clean(name.group(1)))
    _webapps.update(names=names, loaded=now)
    return names


def webapp_name(cls):
    """The name of the web app a window class belongs to, or "" if it is none."""
    m = WEBAPP_CLASS.match(cls or "")
    if not m:
        return ""
    host = host_of("https://" + m.group(1))
    known = webapp_names().get(host) or WEBAPP_HOSTS.get(host)
    if known:
        return known
    labels = [l for l in host.split(".") if l]
    if len(labels) < 2:
        return ""
    sub = labels[0] if len(labels) > 2 and labels[0] not in ("web", "app", "m", "www") else ""
    return clean(labels[-2].capitalize() + (" " + sub.capitalize() if sub else ""))


def pretty_app(cls):
    c = (cls or "").lower()
    web = webapp_name(cls)
    if web:
        return web
    if c in BROWSERS:
        return BROWSERS[c]
    if c in APP_NAMES:
        return APP_NAMES[c]
    name = (cls or "Unknown").split(".")[-1]
    return clean(name.replace("-", " ").replace("_", " ").title()) or "Unknown"


def site_from_title(title, browser):
    t = re.sub(r"^\(\d+\)\s*", "", title or "")                          # "(4) " counters
    t = re.sub(rf"\s+[-–—]\s+{re.escape(browser)}(\s.*)?$", "", t)       # " - Brave"
    for name, pattern in SITES:
        if re.search(pattern, t):
            return name
    parts = re.split(r"\s+[-–—|·]\s+", t)
    last = parts[-1].strip() if len(parts) > 1 else ""
    if last and len(last) <= 30:
        return clean(last)
    return "Other websites"


def focused(env, service_idle=False):
    """(app, site) the user is looking at now, or None when not at the screen."""
    if run(["omarchy-shell", "lock", "isLocked"], env).lower() == "true":
        return None
    idle = run_json(["omarchy-shell", "idle", "status"], env)
    if isinstance(idle, dict):
        if idle.get("idle"):
            return None
        if service_idle and not idle.get("appInhibitors"):
            return None
    elif service_idle:
        return None
    monitors = run_json(["hyprctl", "-j", "monitors"], env) or []
    if monitors and not any(m.get("dpmsStatus", True) for m in monitors):
        return None
    win = run_json(["hyprctl", "-j", "activewindow"], env)
    if not isinstance(win, dict) or not win.get("class"):
        return ("Desktop", "")
    cls = win.get("class", "")
    app = pretty_app(cls)
    site = ""
    if cls.lower() in BROWSERS:
        site = PRIVATE_SITE if is_private(win) else site_from_title(win.get("title", ""), app)
    return (app, site)


def is_private(win):
    """True for a private or incognito browser window: its time is counted, but
    never under the name of the site on screen."""
    if (PRIVATE_FIRST_TITLE.match(win.get("initialTitle") or "")
            or PRIVATE_TITLE.search(win.get("title") or "")):
        return True
    return unsaved_tab(win)


_session_cache = {}       # file -> (mtime, size, bytes)
_normal_windows = set()   # windows that have shown a saved (normal) tab


def session_bytes(cls):
    """Every saved Session_* file of the browser, or None if it keeps none."""
    sub = SESSION_DIRS.get(cls.lower())
    if not sub:
        return None
    root = os.path.join(os.environ.get("XDG_CONFIG_HOME") or os.path.expanduser("~/.config"), sub)
    files = glob.glob(os.path.join(root, "*", "Sessions", "Session_*"))
    if not files:
        return None
    chunks = []
    for path in files:
        try:
            st = os.stat(path)
            hit = _session_cache.get(path)
            if not hit or hit[0] != st.st_mtime or hit[1] != st.st_size:
                with open(path, "rb") as f:
                    hit = (st.st_mtime, st.st_size, f.read())
                _session_cache[path] = hit
            chunks.append(hit[2])
        except OSError:
            continue
    for path in list(_session_cache):
        if path not in files:
            del _session_cache[path]
    return b"".join(chunks)


def unsaved_tab(win):
    """True when a Chromium-family window shows a page the browser has not saved
    to its session, which it never does for private tabs."""
    cls = win.get("class") or ""
    if cls.lower() not in SESSION_DIRS:
        return False
    suffix = re.escape(SESSION_SUFFIX[cls.lower()])
    title = re.sub(rf"\s+[-–—]\s+{suffix}(\s.*)?$", "", win.get("title") or "")
    if not title:
        return False
    needle = title.encode("utf-16-le")
    address = win.get("address") or ""
    # A normal window's new page can take a few seconds to be saved: wait for it.
    tries = SESSION_WAIT if address in _normal_windows else 0
    while True:
        data = session_bytes(cls)
        if data is None:
            return False            # no session files: nothing to tell by
        if needle in data:
            _normal_windows.add(address)
            return False
        if tries <= 0:
            return True
        tries -= 1
        time.sleep(1)


# ---------------------------------------------------------------- sessions

def bump_daily(con, day, pickup=False, longest=0):
    con.execute("""INSERT INTO daily(day, pickups, longest) VALUES (?,?,?)
        ON CONFLICT(day) DO UPDATE SET pickups = pickups + excluded.pickups,
        longest = MAX(longest, excluded.longest)""", (day, 1 if pickup else 0, int(longest)))
    con.commit()


class Sessions:
    """Pickups (coming back to the screen) and the current stretch without a
    break, from the samples taken while you are at the screen. Wall-clock time,
    so time asleep counts as time away."""

    def __init__(self):
        self.last_active = None     # time of the last sample at the screen
        self.start = None           # when the current stretch began
        self.nudges = 0             # break reminders sent this stretch

    def active(self, con, env, now):
        day = dt.date.today().isoformat()
        away = None if self.last_active is None else now - self.last_active - INTERVAL
        if away is None:
            # First sample since the tracker started: a pickup only if it is
            # the first of the day, so restarting the shell does not add one.
            row = con.execute("SELECT pickups FROM daily WHERE day=?", (day,)).fetchone()
            bump_daily(con, day, pickup=not (row and row[0]))
        elif away >= PICKUP_AWAY:
            bump_daily(con, day, pickup=True)
        if away is None or away >= BREAK_AWAY:
            self.start, self.nudges = now, 0
        self.last_active = now
        stretch = now - self.start
        bump_daily(con, day, longest=stretch)
        every = break_minutes(con) * 60
        if every and stretch >= every * (self.nudges + 1):
            self.nudges += 1
            notify(env, "Time for a break",
                   f"You've been at the screen for {short(stretch)} without a break. "
                   "Look away, stand up and stretch for a few minutes.")

    def current(self, now):
        """Seconds in the current stretch, or 0 when away."""
        if self.last_active is None or now - self.last_active > INTERVAL * 3:
            return 0
        return int(now - self.start)


# ---------------------------------------------------------------- notifications

def notify(env, headline, body):
    """Send a desktop notification the way omarchy-notification-send does:
    a direct D-Bus call, so text such as a site name is never read as an option."""
    cmd = ["busctl", "--user", "--", "call",
           "org.freedesktop.Notifications", "/org/freedesktop/Notifications",
           "org.freedesktop.Notifications", "Notify", "susssasa{sv}i",
           "Screen Time", "0", "", headline, body, "0",
           "2", "urgency", "y", "1", "omarchy-glyph", "s", NOTIFY_GLYPH, "-1"]
    try:
        return subprocess.run(cmd, env=env, capture_output=True, timeout=5).returncode == 0
    except Exception:
        return False


def once(con, key, send):
    """Run send() unless a notification under this key already went out."""
    if con.execute("SELECT 1 FROM sent WHERE key=?", (key,)).fetchone():
        return
    if send():
        con.execute("INSERT OR IGNORE INTO sent(key, at) VALUES (?,?)", (key, int(time.time())))
        con.commit()


def check_limits(con, env):
    day = dt.date.today().isoformat()
    for lim in limits_today(con):
        if lim["used"] < lim["seconds"]:
            continue
        name, limit = lim["name"], short(lim["seconds"])
        once(con, f"limit:{day}:{lim['kind']}:{name}", lambda: notify(
            env, f"{name}: daily limit reached",
            f"You've spent {short(lim['used'])} on {name} today. Your limit is {limit}."))


def weekly_summary(con, start):
    end = start + dt.timedelta(days=6)
    s, e = start.isoformat(), end.isoformat()
    t = total(con, s, e)
    before = total(con, (start - dt.timedelta(days=7)).isoformat(), (start - dt.timedelta(days=1)).isoformat())
    counted = (min(end, dt.date.today()) - max(start, first_day(con))).days + 1
    headline = f"Your week: {short(t)}"
    if before:
        pct = round(100 * (t - before) / before)
        headline += " · " + ("same as last week" if pct == 0 else
                             f"{'up' if pct > 0 else 'down'} {abs(pct)}% from last week")
    parts = [f"Daily avg {short(t // max(1, counted))}"]
    apps = [a for a in ranked(con, "app", s, e) if a["name"] != "Other"][:2]
    sites = [x for x in ranked(con, "site", s, e) if x["name"] != "Other"][:2]
    if apps:
        parts.append("Top: " + ", ".join(f"{a['name']} {short(a['seconds'])}" for a in apps))
    if sites:
        parts.append("Web: " + ", ".join(f"{x['name']} {short(x['seconds'])}" for x in sites))
    return t, headline, " · ".join(parts)


def check_weekly(con, env):
    """On Sunday evening, report the week ending today; if that was missed
    (laptop closed), report it at the next chance during the following week."""
    if not weekly_enabled(con):
        return
    now = dt.datetime.now()
    today = now.date()
    if today.weekday() == 6 and now.hour >= WEEKLY_HOUR:
        start = today - dt.timedelta(days=6)
    else:
        start = today - dt.timedelta(days=today.weekday() + 7)       # last week's Monday
        if start < first_day(con) - dt.timedelta(days=6):
            return                                                    # nothing tracked then
    t, headline, body = weekly_summary(con, start)
    if t <= 0:
        return
    once(con, f"weekly:{start.isoformat()}", lambda: notify(env, headline, body))


# ---------------------------------------------------------------- reports

def ranked(con, column, start, end):
    where = "day BETWEEN ? AND ?" + (" AND site != ''" if column == "site" else "")
    rows = con.execute(f"SELECT {column}, SUM(seconds) FROM usage WHERE {where} "
                       f"GROUP BY {column} ORDER BY 2 DESC", (start, end)).fetchall()
    top = [{"name": n, "seconds": s} for n, s in rows[:TOP]]
    rest = sum(s for _, s in rows[TOP:])
    if rest:
        top.append({"name": "Other", "seconds": rest})
    return top


def total(con, start, end):
    return con.execute("SELECT COALESCE(SUM(seconds),0) FROM usage WHERE day BETWEEN ? AND ?",
                       (start, end)).fetchone()[0]


def day_series(con, first, count, today):
    out = []
    for i in range(count):
        d = first + dt.timedelta(days=i)
        out.append({"label": d.strftime("%a"), "day": d.day, "date": d.isoformat(),
                    "seconds": total(con, d.isoformat(), d.isoformat()) if d <= today else 0,
                    "future": d > today})
    return out


def first_day(con):
    row = con.execute("SELECT MIN(day) FROM usage").fetchone()
    return dt.date.fromisoformat(row[0]) if row and row[0] else dt.date.today()


def tagged(rows, chosen, kind):
    for row in rows:
        row["category"] = "" if row["name"] == "Other" else category_of(chosen, kind, row["name"])
    return rows


def period(con, start, end, prev_start, prev_end):
    s, e = start.isoformat(), end.isoformat()
    chosen = chosen_categories(con)
    t = total(con, s, e)
    # Average over the days tracked so far, not days before the first install.
    counted = (end - max(start, first_day(con))).days + 1
    pickups, longest = con.execute(
        "SELECT COALESCE(SUM(pickups),0), COALESCE(MAX(longest),0) FROM daily "
        "WHERE day BETWEEN ? AND ?", (s, e)).fetchone()
    return {"total": t, "previous": total(con, prev_start.isoformat(), prev_end.isoformat()),
            "average": t // max(1, counted),
            "pickups": pickups, "pickupsAverage": round(pickups / max(1, counted)),
            "longest": longest,
            "apps": tagged(ranked(con, "app", s, e), chosen, "app"),
            "sites": tagged(ranked(con, "site", s, e), chosen, "site"),
            "categories": by_category(con, s, e, chosen)}


def whole_minutes(rows, minutes):
    """Give each row whole minutes that add up to exactly `minutes`: round all
    down, then hand the leftovers to the rows that lost the most."""
    for row in rows:
        row["minutes"], row["left"] = divmod(row.pop("seconds"), 60)
    spare = minutes - sum(row["minutes"] for row in rows)
    for row in sorted(rows, key=lambda r: -r["left"])[:max(0, spare)]:
        row["minutes"] += 1
    for row in rows:
        del row["left"]
    return [row for row in rows if row["minutes"] > 0]


def receipt(con, start, end):
    """What a printed receipt lists between two days. Browser time is split into
    its websites, so nothing is counted twice, and both lists add up to the total."""
    s, e = start.isoformat(), end.isoformat()
    rows = [{"name": n, "seconds": sec} for n, sec in con.execute(
        "SELECT CASE WHEN site != '' THEN site ELSE app END AS name, SUM(seconds) FROM usage "
        "WHERE day BETWEEN ? AND ? GROUP BY name HAVING SUM(seconds) > 0 ORDER BY 2 DESC, 1", (s, e))]
    if len(rows) > RECEIPT_LINES:
        rest = sum(r["seconds"] for r in rows[RECEIPT_LINES - 1:])
        rows = rows[:RECEIPT_LINES - 1] + [{"name": "", "rest": True, "seconds": rest}]
    rows.sort(key=lambda r: (r.get("rest", False), r["name"] == PRIVATE_SITE))   # catch-alls last
    minutes = total(con, s, e) // 60
    return {"minutes": minutes, "start": s,
            "items": whole_minutes(rows, minutes),
            "categories": whole_minutes(by_category(con, s, e, chosen_categories(con)), minutes)}


def report(con, sessions=None):
    today = dt.date.today()
    yesterday = today - dt.timedelta(days=1)
    week_start = today - dt.timedelta(days=today.weekday())
    month_start = today.replace(day=1)
    prev_month_end = month_start - dt.timedelta(days=1)
    prev_month_start = prev_month_end.replace(day=1)
    next_month = (month_start + dt.timedelta(days=32)).replace(day=1)
    days_in_month = (next_month - month_start).days

    hours = [0] * 24
    for h, s in con.execute("SELECT hour, seconds FROM hourly WHERE day=?", (today.isoformat(),)):
        if 0 <= h < 24:
            hours[h] = s

    day_report = period(con, today, today, yesterday, yesterday)
    day_report["hours"] = hours
    day_report["currentHour"] = dt.datetime.now().hour
    day_report["session"] = sessions.current(time.time()) if sessions else 0

    day_report["receipt"] = receipt(con, today, today)

    week_report = period(con, week_start, today, week_start - dt.timedelta(days=7),
                         today - dt.timedelta(days=7))
    week_report["days"] = day_series(con, week_start, 7, today)
    week_report["receipt"] = receipt(con, week_start, today)

    month_report = period(con, month_start, today, prev_month_start,
                          min(prev_month_end, prev_month_start + dt.timedelta(days=today.day - 1)))
    month_report["days"] = day_series(con, month_start, days_in_month, today)

    return {"generated": int(time.time()), "today": day_report,
            "week": week_report, "month": month_report,
            "limits": limits_today(con), "weeklyReport": weekly_enabled(con),
            "breakMinutes": break_minutes(con),
            "receiptNames": setting(con, "receipt_names", "on") == "on"}


# ---------------------------------------------------------------- main loops

def emit(con, sessions=None):
    try:
        sys.stdout.write(json.dumps(report(con, sessions)) + "\n")
        sys.stdout.flush()
    except BrokenPipeError:              # nobody is reading any more
        sys.exit(0)


def track():
    con = connect()
    sessions = Sessions()
    state = {"idle": False}
    emit(con, sessions)
    last_sample = time.monotonic()
    last_report = last_sample
    while True:
        ready, _, _ = select.select([sys.stdin], [], [], INTERVAL)
        if ready:
            line = sys.stdin.readline()
            if not line:                       # the shell went away
                return
            if handle_command(con, line.strip(), state):
                emit(con, sessions)
                last_report = time.monotonic()
            continue
        now = time.monotonic()
        gap = now - last_sample
        last_sample = now
        if gap <= INTERVAL * 3:                # longer gaps are sleep or a stall
            env = hypr_env()
            current = focused(env, service_idle=state["idle"])
            if current:
                add(con, current[0], current[1], int(round(gap)))
                sessions.active(con, env, time.time())
                check_limits(con, env)
                check_weekly(con, env)
        if now - last_report >= REPORT_EVERY:
            emit(con, sessions)
            last_report = now


def short(seconds):
    """fmt() without a trailing "00m": 21h, 4h 05m, 35m."""
    text = fmt(seconds)
    return text[:-4] if text.endswith(" 00m") else text


def handle_command(con, line, state=None):
    """Lines from the plugin: "report", or a JSON object such as
    {"cmd": "limit", "kind": "site", "name": "YouTube", "seconds": 3600},
    {"cmd": "category", "kind": "app", "name": "Discord", "category": "social"},
    {"cmd": "weekly", "on": false}, {"cmd": "receiptNames", "on": false}, or {"cmd": "idle", "idle": true}.
    Returns True if the caller should emit a fresh report."""
    if not line or line == "report" or len(line) > 1000:
        return True
    try:
        msg = json.loads(line)
    except ValueError:
        return True
    if not isinstance(msg, dict):
        return True
    if msg.get("cmd") == "idle" and state is not None:
        state["idle"] = bool(msg.get("idle"))
        return False
    if msg.get("cmd") == "limit" and isinstance(msg.get("name"), str):
        try:
            set_limit(con, msg.get("kind"), msg["name"], int(msg.get("seconds", 0)))
        except (TypeError, ValueError):
            pass
    elif msg.get("cmd") == "category" and isinstance(msg.get("name"), str):
        set_category(con, msg.get("kind"), msg["name"], msg.get("category"))
    elif msg.get("cmd") == "weekly":
        set_setting(con, "weekly", "on" if msg.get("on") else "off")
    elif msg.get("cmd") == "receiptNames":
        set_setting(con, "receipt_names", "on" if msg.get("on") else "off")
    elif msg.get("cmd") == "break":
        try:
            set_break(con, int(msg.get("minutes", 0)))
        except (TypeError, ValueError):
            pass
    return True


def fmt(seconds):
    h, m = divmod(int(seconds) // 60, 60)
    return f"{h}h {m:02d}m" if h else f"{m}m"


def main():
    cmd = sys.argv[1] if len(sys.argv) > 1 else "report"
    if cmd == "track":
        track()
    elif cmd == "report":
        r = report(connect())
        if "--json" in sys.argv:
            print(json.dumps(r))
            return
        for key, label in (("today", "Today"), ("week", "This week"), ("month", "This month")):
            p = r[key]
            print(f"{label}: {fmt(p['total'])}   pickups {p['pickups']}"
                  f"   longest stretch {fmt(p['longest'])}")
            if p["categories"]:
                print("   " + ", ".join(f"{c['name']} {fmt(c['seconds'])}" for c in p["categories"]))
            for a in p["apps"][:5]:
                print(f"   {a['name']:<22} {fmt(a['seconds'])}")
            for s in p["sites"][:5]:
                print(f"   web: {s['name']:<17} {fmt(s['seconds'])}")
    elif cmd == "limit" and len(sys.argv) == 5:
        try:
            seconds = parse_duration(sys.argv[4])
        except ValueError as e:
            sys.exit(str(e))
        if not set_limit(connect(), sys.argv[2], sys.argv[3], seconds):
            sys.exit("usage: screentime.py limit app|site NAME 1h30m|45m|off (at most 24h)")
        print(f"{sys.argv[3]}: " + (f"daily limit {fmt(seconds)}" if seconds else "no limit"))
    elif cmd == "limits":
        rows = limits_today(connect())
        if not rows:
            print("No daily limits. Set one with: screentime.py limit site YouTube 1h")
        for r in rows:
            print(f"   {r['kind']:<5}{r['name']:<24} {fmt(r['used'])} of {fmt(r['seconds'])}"
                  + ("   (reached)" if r["used"] >= r["seconds"] else ""))
    elif cmd == "category" and len(sys.argv) == 5:
        if not set_category(connect(), sys.argv[2], sys.argv[3], sys.argv[4].lower()):
            sys.exit("usage: screentime.py category app|site NAME " + "|".join(CATEGORIES))
        print(f"{sys.argv[3]}: {sys.argv[4].lower()}")
    elif cmd == "forget" and len(sys.argv) == 3:
        moved = forget_site(connect(), sys.argv[2])
        if moved is None:
            sys.exit(f"No website called {sys.argv[2]!r} in the history (names are as the card shows them).")
        print(f"Erased {sys.argv[2]}: {fmt(moved)} moved to {PRIVATE_SITE}.")
    elif cmd == "categories":
        con = connect()
        day = dt.date.today().isoformat()
        rows = by_category(con, day, day, chosen_categories(con))
        print("Today by category:" if rows else "No screen time recorded today.")
        for r in rows:
            print(f"   {r['name']:<15} {fmt(r['seconds'])}")
        chosen = chosen_categories(con)
        if chosen:
            print("Your choices:")
            for (kind, name), cat in sorted(chosen.items()):
                print(f"   {kind:<5}{name:<24} {cat}")
    elif cmd == "break" and len(sys.argv) == 3:
        try:
            minutes = parse_duration(sys.argv[2]) // 60
        except ValueError as e:
            sys.exit(str(e))
        if not set_break(connect(), minutes):
            sys.exit(f"usage: screentime.py break 50m|1h|off (at most {MAX_BREAK // 60}h)")
        print("Break reminder: " + (f"after {fmt(minutes * 60)} at the screen" if minutes else "off"))
    elif cmd == "weekly" and len(sys.argv) == 3 and sys.argv[2] in ("on", "off"):
        set_setting(connect(), "weekly", sys.argv[2])
        print(f"Weekly report: {sys.argv[2]}")
    else:
        print(__doc__)


if __name__ == "__main__":
    main()
