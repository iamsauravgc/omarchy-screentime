#!/usr/bin/python3 -I
"""Screen Time tracker for the Omarchy shell plugin.

  screentime.py track           sample the focused window every few seconds and
                                print a JSON report line now and then (run by
                                the plugin's service; "report" on stdin asks for
                                one at once)
  screentime.py report [--json] print today / this week / this month

Counted: the focused app, and in a browser the site named in the tab title.
Not counted: a locked screen, a display that is off, idle time as Omarchy's
idle monitor reports it, and time asleep. Everything stays on this computer in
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
DATA_DIR = os.path.expanduser("~/.local/share/omarchy-screentime")
DB = os.path.join(DATA_DIR, "usage.db")

BROWSERS = {
    "brave-browser": "Brave", "brave": "Brave", "google-chrome": "Chrome",
    "chromium": "Chromium", "firefox": "Firefox", "zen": "Zen",
    "librewolf": "LibreWolf", "vivaldi-stable": "Vivaldi", "microsoft-edge": "Edge",
    "org.qutebrowser.qutebrowser": "qutebrowser",
}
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
MAX_NAME = 40


# ---------------------------------------------------------------- storage

def connect():
    os.makedirs(DATA_DIR, exist_ok=True)
    con = sqlite3.connect(DB, timeout=10)
    con.execute("""CREATE TABLE IF NOT EXISTS usage (
        day TEXT NOT NULL, app TEXT NOT NULL, site TEXT NOT NULL DEFAULT '',
        seconds INTEGER NOT NULL DEFAULT 0, PRIMARY KEY (day, app, site))""")
    con.execute("""CREATE TABLE IF NOT EXISTS hourly (
        day TEXT NOT NULL, hour INTEGER NOT NULL, seconds INTEGER NOT NULL DEFAULT 0,
        PRIMARY KEY (day, hour))""")
    return con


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


def pretty_app(cls):
    c = (cls or "").lower()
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


def focused(env):
    """(app, site) the user is looking at now, or None when not at the screen."""
    if run(["omarchy-shell", "lock", "isLocked"], env).lower() == "true":
        return None
    idle = run_json(["omarchy-shell", "idle", "status"], env)
    if isinstance(idle, dict) and idle.get("idle"):
        return None
    monitors = run_json(["hyprctl", "-j", "monitors"], env) or []
    if monitors and not any(m.get("dpmsStatus", True) for m in monitors):
        return None
    win = run_json(["hyprctl", "-j", "activewindow"], env)
    if not isinstance(win, dict) or not win.get("class"):
        return ("Desktop", "")
    cls = win.get("class", "")
    app = pretty_app(cls)
    site = site_from_title(win.get("title", ""), app) if cls.lower() in BROWSERS else ""
    return (app, site)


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


def period(con, start, end, prev_start, prev_end):
    s, e = start.isoformat(), end.isoformat()
    t = total(con, s, e)
    # Average over the days tracked so far, not days before the first install.
    counted = (end - max(start, first_day(con))).days + 1
    return {"total": t, "previous": total(con, prev_start.isoformat(), prev_end.isoformat()),
            "average": t // max(1, counted),
            "apps": ranked(con, "app", s, e), "sites": ranked(con, "site", s, e)}


def report(con):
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

    week_report = period(con, week_start, today, week_start - dt.timedelta(days=7),
                         today - dt.timedelta(days=7))
    week_report["days"] = day_series(con, week_start, 7, today)

    month_report = period(con, month_start, today, prev_month_start,
                          min(prev_month_end, prev_month_start + dt.timedelta(days=today.day - 1)))
    month_report["days"] = day_series(con, month_start, days_in_month, today)

    return {"generated": int(time.time()), "today": day_report,
            "week": week_report, "month": month_report}


# ---------------------------------------------------------------- main loops

def emit(con):
    try:
        sys.stdout.write(json.dumps(report(con)) + "\n")
        sys.stdout.flush()
    except BrokenPipeError:              # nobody is reading any more
        sys.exit(0)


def track():
    con = connect()
    emit(con)
    last_sample = time.monotonic()
    last_report = last_sample
    while True:
        ready, _, _ = select.select([sys.stdin], [], [], INTERVAL)
        if ready:
            line = sys.stdin.readline()
            if not line:                       # the shell went away
                return
            if line.strip() == "report":
                emit(con)
                last_report = time.monotonic()
            continue
        now = time.monotonic()
        gap = now - last_sample
        last_sample = now
        if gap <= INTERVAL * 3:                # longer gaps are sleep or a stall
            current = focused(hypr_env())
            if current:
                add(con, current[0], current[1], int(round(gap)))
        if now - last_report >= REPORT_EVERY:
            emit(con)
            last_report = now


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
            print(f"{label}: {fmt(p['total'])}")
            for a in p["apps"][:5]:
                print(f"   {a['name']:<22} {fmt(a['seconds'])}")
            for s in p["sites"][:5]:
                print(f"   web: {s['name']:<17} {fmt(s['seconds'])}")
    else:
        print(__doc__)


if __name__ == "__main__":
    main()
