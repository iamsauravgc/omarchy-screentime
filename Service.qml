import QtQuick
import Quickshell
import Quickshell.Io
import Quickshell.Wayland

// Headless half of Screen Time: keeps the bundled tracker running for as long
// as the shell runs, and holds the latest report it printed. The bar widget
// reads `report` and calls refresh() when its card opens.
Item {
  id: root

  property var shell: null
  property var manifest: null

  property var report: null
  property bool ready: false
  property string error: ""
  property int restartCount: 0
  property bool destroying: false

  readonly property string trackerPath: Qt.resolvedUrl("bin/screentime.py").toString().replace(/^file:\/\//, "")
  // Follow Omarchy's configured idle timeout (or 150s default) independently of Stay Awake.
  readonly property int idleTimeoutSeconds: {
    var cfg = shell && shell.shellConfig && shell.shellConfig.idle ? shell.shellConfig.idle : null
    var s = cfg ? Number(cfg.screensaver) : NaN
    var l = cfg ? Number(cfg.lock) : NaN
    if (s > 0 && l > 0) return Math.min(s, l)
    if (s > 0) return s
    if (l > 0) return l
    return 150
  }

  function syncIdle() {
    if (tracker.running) tracker.write(JSON.stringify({ cmd: "idle", idle: !!idleMonitor.isIdle }) + "\n")
  }

  function refresh() {
    if (tracker.running) tracker.write("report\n")
  }

  // Daily limit for an app or site; seconds <= 0 clears it. The tracker checks
  // the values again before storing them.
  function setLimit(kind, name, seconds) {
    if (!tracker.running || (kind !== "app" && kind !== "site") || typeof name !== "string") return
    tracker.write(JSON.stringify({ cmd: "limit", kind: kind, name: name.slice(0, 40),
                                   seconds: Math.max(0, Math.min(86400, Math.round(seconds) || 0)) }) + "\n")
  }

  // Minutes at the screen before a break reminder; 0 turns it off.
  function setBreakReminder(minutes) {
    if (tracker.running) tracker.write(JSON.stringify({ cmd: "break",
      minutes: Math.max(0, Math.min(240, Math.round(minutes) || 0)) }) + "\n")
  }

  readonly property var categoryIds: ["work", "learning", "social", "entertainment", "communication", "other"]

  // Move an app or site to another category. The tracker checks it again.
  function setCategory(kind, name, category) {
    if (!tracker.running || (kind !== "app" && kind !== "site") || typeof name !== "string"
        || categoryIds.indexOf(category) < 0) return
    tracker.write(JSON.stringify({ cmd: "category", kind: kind, name: name.slice(0, 40),
                                   category: category }) + "\n")
  }

  function setWeeklyReport(on) {
    if (tracker.running) tracker.write(JSON.stringify({ cmd: "weekly", on: !!on }) + "\n")
  }

  // Whether a printed receipt names apps and websites, or only categories.
  function setReceiptNames(on) {
    if (tracker.running) tracker.write(JSON.stringify({ cmd: "receiptNames", on: !!on }) + "\n")
  }

  // The lines of a printed receipt, in whole minutes.
  function cleanReceipt(r) {
    r = r || {}
    function lines(list, max) {
      var out = []
      if (!Array.isArray(list)) return out
      for (var i = 0; i < list.length && out.length < max; i++) {
        var l = list[i]
        if (!l || typeof l.name !== "string") continue
        out.push({ name: l.name.slice(0, 40), rest: l.rest === true, minutes: Math.max(0, Math.round(Number(l.minutes) || 0)) })
      }
      return out
    }
    return {
      minutes: Math.max(0, Math.round(Number(r.minutes) || 0)),
      start: /^\d{4}-\d{2}-\d{2}$/.test(r.start) ? r.start : "",
      items: lines(r.items, 7),
      categories: lines(r.categories, categoryIds.length).filter(function(c) { return categoryIds.indexOf(c.name) >= 0 })
    }
  }

  function cleanLimits(list) {
    var out = []
    if (!Array.isArray(list)) return out
    for (var i = 0; i < list.length && i < 64; i++) {
      var l = list[i]
      if (!l || (l.kind !== "app" && l.kind !== "site") || typeof l.name !== "string") continue
      out.push({ kind: l.kind, name: l.name.slice(0, 40),
                 seconds: Math.max(0, Number(l.seconds) || 0), used: Math.max(0, Number(l.used) || 0) })
    }
    return out
  }

  // Reports are bounded and checked before they reach the UI: names are
  // strings of limited length and every figure is a finite number.
  function cleanList(list) {
    var out = []
    if (!Array.isArray(list)) return out
    for (var i = 0; i < list.length && i < 12; i++) {
      var item = list[i]
      if (!item || typeof item.name !== "string") continue
      out.push({ name: item.name.slice(0, 40), seconds: Math.max(0, Number(item.seconds) || 0),
                 category: categoryIds.indexOf(item.category) >= 0 ? item.category : "" })
    }
    return out
  }

  // Seconds per category: only known category ids, each at most once.
  function cleanCategories(list) {
    var out = [], seen = {}
    if (!Array.isArray(list)) return out
    for (var i = 0; i < list.length && i < categoryIds.length; i++) {
      var c = list[i]
      if (!c || categoryIds.indexOf(c.name) < 0 || seen[c.name]) continue
      seen[c.name] = true
      out.push({ name: c.name, seconds: Math.max(0, Number(c.seconds) || 0) })
    }
    return out
  }

  function cleanNumbers(list, max) {
    var out = []
    if (!Array.isArray(list)) return out
    for (var i = 0; i < list.length && i < max; i++) out.push(Math.max(0, Number(list[i]) || 0))
    return out
  }

  function cleanDays(list) {
    var out = []
    if (!Array.isArray(list)) return out
    for (var i = 0; i < list.length && i < 31; i++) {
      var d = list[i] || {}
      out.push({
        label: String(d.label || "").slice(0, 4),
        day: Math.max(0, Number(d.day) || 0),
        date: String(d.date || "").slice(0, 10),
        seconds: Math.max(0, Number(d.seconds) || 0),
        future: !!d.future
      })
    }
    return out
  }

  function cleanPeriod(p) {
    p = p || {}
    return {
      total: Math.max(0, Number(p.total) || 0),
      previous: Math.max(0, Number(p.previous) || 0),
      average: Math.max(0, Number(p.average) || 0),
      pickups: Math.max(0, Math.round(Number(p.pickups) || 0)),
      pickupsAverage: Math.max(0, Math.round(Number(p.pickupsAverage) || 0)),
      longest: Math.max(0, Number(p.longest) || 0),
      session: Math.max(0, Number(p.session) || 0),
      apps: cleanList(p.apps),
      sites: cleanList(p.sites),
      categories: cleanCategories(p.categories),
      hours: cleanNumbers(p.hours, 24),
      currentHour: Math.max(0, Math.min(23, Number(p.currentHour) || 0)),
      days: cleanDays(p.days),
      receipt: cleanReceipt(p.receipt)
    }
  }

  function ingest(line) {
    if (line.length > 200000) return
    try {
      var data = JSON.parse(line)
      if (!data || typeof data !== "object") return
      root.report = {
        today: cleanPeriod(data.today),
        week: cleanPeriod(data.week),
        month: cleanPeriod(data.month),
        limits: cleanLimits(data.limits),
        weeklyReport: data.weeklyReport !== false,
        receiptNames: data.receiptNames !== false,
        breakMinutes: Math.max(0, Math.min(240, Math.round(Number(data.breakMinutes) || 0)))
      }
      root.ready = true
      root.error = ""
      root.restartCount = 0
    } catch (e) {
      root.error = "Could not read the tracker's report"
    }
  }

  IdleMonitor {
    id: idleMonitor
    enabled: !root.destroying
    timeout: Math.max(1, root.idleTimeoutSeconds)
    respectInhibitors: true
    onIsIdleChanged: root.syncIdle()
  }

  Process {
    id: tracker
    command: ["/usr/bin/python3", "-I", root.trackerPath, "track"]
    clearEnvironment: true
    environment: ({
      "HOME": Quickshell.env("HOME") || "",
      "PATH": Quickshell.env("PATH") || "/usr/local/bin:/usr/bin",
      "XDG_RUNTIME_DIR": Quickshell.env("XDG_RUNTIME_DIR") || "",
      "LANG": "C.UTF-8",
      "LC_ALL": "C.UTF-8"
    })
    running: true
    stdinEnabled: true
    onRunningChanged: if (running) root.syncIdle()
    stdout: SplitParser {
      onRead: function(line) { root.ingest(line) }
    }
    onExited: function(code, status) {
      if (root.destroying) return
      root.error = "The tracker stopped (exit " + code + "); restarting"
      root.restartCount += 1
      restartTimer.interval = Math.min(60000, 2000 * Math.pow(2, Math.min(5, root.restartCount)))
      restartTimer.restart()
    }
  }

  Timer {
    id: restartTimer
    repeat: false
    onTriggered: tracker.running = true
  }

  Component.onDestruction: {
    root.destroying = true
    tracker.running = false
  }
}
