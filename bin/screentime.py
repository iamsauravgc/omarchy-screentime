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
  screentime.py weekly on|off   the Sunday-evening weekly report notification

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
MAX_LIMIT = 24 * 3600
LIMIT_KINDS = ("app", "site")
WEEKLY_HOUR = 20        # the weekly report goes out on Sunday from 20:00
NOTIFY_GLYPH = "\U000F051B"   # md-timer_outline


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
    con.execute("""CREATE TABLE IF NOT EXISTS limits (
        kind TEXT NOT NULL, name TEXT NOT NULL, seconds INTEGER NOT NULL,
        PRIMARY KEY (kind, name))""")
    # One row per notification already sent, so a restart never repeats one.
    con.execute("""CREATE TABLE IF NOT EXISTS sent (key TEXT PRIMARY KEY, at INTEGER NOT NULL)""")
    con.execute("""CREATE TABLE IF NOT EXISTS settings (key TEXT PRIMARY KEY, value TEXT NOT NULL)""")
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
            "week": week_report, "month": month_report,
            "limits": limits_today(con), "weeklyReport": weekly_enabled(con)}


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
            handle_command(con, line.strip())
            emit(con)
            last_report = time.monotonic()
            continue
        now = time.monotonic()
        gap = now - last_sample
        last_sample = now
        if gap <= INTERVAL * 3:                # longer gaps are sleep or a stall
            env = hypr_env()
            current = focused(env)
            if current:
                add(con, current[0], current[1], int(round(gap)))
                check_limits(con, env)
                check_weekly(con, env)
        if now - last_report >= REPORT_EVERY:
            emit(con)
            last_report = now


def short(seconds):
    """fmt() without a trailing "00m": 21h, 4h 05m, 35m."""
    text = fmt(seconds)
    return text[:-4] if text.endswith(" 00m") else text


def handle_command(con, line):
    """Lines from the plugin: "report", or a JSON object such as
    {"cmd": "limit", "kind": "site", "name": "YouTube", "seconds": 3600}
    or {"cmd": "weekly", "on": false}. Anything else is ignored."""
    if not line or line == "report" or len(line) > 1000:
        return
    try:
        msg = json.loads(line)
    except ValueError:
        return
    if not isinstance(msg, dict):
        return
    if msg.get("cmd") == "limit" and isinstance(msg.get("name"), str):
        try:
            set_limit(con, msg.get("kind"), msg["name"], int(msg.get("seconds", 0)))
        except (TypeError, ValueError):
            pass
    elif msg.get("cmd") == "weekly":
        set_setting(con, "weekly", "on" if msg.get("on") else "off")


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
    elif cmd == "weekly" and len(sys.argv) == 3 and sys.argv[2] in ("on", "off"):
        set_setting(connect(), "weekly", sys.argv[2])
        print(f"Weekly report: {sys.argv[2]}")
    else:
        print(__doc__)


if __name__ == "__main__":
    main()
