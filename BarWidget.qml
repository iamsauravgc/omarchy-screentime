import QtQuick
import Quickshell
import qs.Commons
import qs.Commons as Commons
import qs.Ui
import "ui"

// Screen Time: today's total in the bar; click for a card with today, this
// week and this month: headline figures, an hourly or daily chart, and where
// the time went by app and by website.
BarWidget {
  id: root
  moduleName: "io.github.iamsauravgc.screentime"

  readonly property var service: bar && bar.shell ? bar.shell.serviceFor("io.github.iamsauravgc.screentime") : null
  readonly property var report: service ? service.report : null
  readonly property bool ready: !!service && !!service.ready && !!report

  property string tab: "today"
  property string list: "apps"          // the breakdown shown: apps, sites or categories
  property bool showAll: false          // every row, not just the top few
  property bool settingsOpen: false
  readonly property int topRows: 5
  onTabChanged: showAll = false
  onListChanged: showAll = false
  onOpenedChanged: if (!opened) { settingsOpen = false; showAll = false }

  // The list on screen: websites or categories only when there are some.
  readonly property string shownList: !current ? "apps"
    : list === "sites" && current.sites.length ? "sites"
    : list === "categories" && current.categories.length ? "categories" : "apps"
  readonly property var shownItems: {
    if (!current) return []
    if (shownList === "sites") return current.sites
    if (shownList === "apps") return current.apps
    var out = []
    for (var i = 0; i < current.categories.length; i++) {
      var c = current.categories[i]
      out.push({ name: c.name, seconds: c.seconds, color: categoryColor(c.name),
                 label: categoryIcon(c.name) + "  " + categoryLabel(c.name) })
    }
    return out
  }

  // Categories: fixed ids from the tracker, shown with an icon, a translated
  // name and a colour of their own so they read the same in every period.
  readonly property var categoryIds: ["work", "learning", "social", "entertainment", "communication", "other"]
  readonly property var categoryIcons: ({
    work: "\u{F00D6}", learning: "\u{F0474}", social: "\u{F000E}",
    entertainment: "\u{F040C}", communication: "\u{F0B79}", other: "\u{F07C3}"
  })
  readonly property string browserIcon: "\u{F059F}"
  function categoryIcon(id) { return categoryIcons[id] || browserIcon }
  function categoryLabel(id) { return id ? strings.t("cat." + id) : strings.t("cat.browser") }
  function categoryColor(id) {
    var at = { work: 0, learning: 2, entertainment: 3, social: 5, communication: 6 }[id]
    return at === undefined ? Util.alpha(fg, 0.3) : palette[at]
  }
  function cycleCategory(kind, name, current, backwards) {
    if (!service || !current) return
    var at = categoryIds.indexOf(current)
    var next = categoryIds[(Math.max(0, at) + (backwards ? categoryIds.length - 1 : 1)) % categoryIds.length]
    service.setCategory(kind, name, next)
  }

  // The card lives in Panel.qml; these forward its lifecycle so a click, Escape
  // and `omarchy-shell shell summon io.github.iamsauravgc.screentime` all work.
  readonly property bool opened: panelLoader.item ? panelLoader.item.opened === true : false
  readonly property bool popoutSwitchClosing: panelLoader.item ? panelLoader.item.popoutSwitchClosing === true : false

  readonly property var current: ready ? report[tab] : null
  readonly property int todaySeconds: ready ? report.today.total : 0
  readonly property color fg: Commons.Color.popups.text

  // Daily limits: presets an hourglass click steps through, in seconds.
  readonly property var limitSteps: [0, 900, 1800, 3600, 7200, 10800]
  readonly property var limits: ready ? report.limits : []
  readonly property bool weeklyReport: ready ? report.weeklyReport : true
  readonly property bool receiptNames: ready ? report.receiptNames : true
  readonly property int breakMinutes: ready ? report.breakMinutes : 0
  readonly property var limitsByKey: {
    var m = {}
    for (var i = 0; i < limits.length; i++) m[limits[i].kind + ":" + limits[i].name] = limits[i].seconds
    return m
  }
  readonly property int limitsReached: {
    var n = 0
    for (var i = 0; i < limits.length; i++) if (limits[i].used >= limits[i].seconds) n++
    return n
  }

  // "1h", "1h 30m", "45m": a limit is always whole minutes.
  function fmtLimit(seconds) {
    var mins = Math.round((seconds || 0) / 60)
    if (mins >= 60 && mins % 60 === 0) return strings.t("hours").arg(Commons.I18n.formatNumber(mins / 60))
    return fmt(seconds)
  }

  function limitFor(kind, name) { return limitsByKey[kind + ":" + name] || 0 }

  function cycleLimit(kind, name, backwards) {
    if (!service) return
    var now = limitFor(kind, name)
    var at = limitSteps.indexOf(now)
    if (at < 0) at = 0
    var next = limitSteps[(at + (backwards ? limitSteps.length - 1 : 1)) % limitSteps.length]
    service.setLimit(kind, name, next)
  }
  function clearLimit(kind, name) { if (service) service.setLimit(kind, name, 0) }

  function open() { if (panelLoader.item) panelLoader.item.open(); if (service) service.refresh() }
  function close() { if (panelLoader.item) panelLoader.item.close() }
  function toggle() { if (opened) close(); else open() }
  function closeForPopoutSwitch() { if (panelLoader.item) panelLoader.item.closeForPopoutSwitch() }

  function injectPanel() {
    if (!panelLoader.item) return
    panelLoader.item.bar = root.bar
    panelLoader.item.anchorItem = button
    panelLoader.item.hostWidget = root
  }
  onBarChanged: injectPanel()

  Loader {
    id: panelLoader
    active: true
    source: Qt.resolvedUrl("Panel.qml")
    visible: false
    onLoaded: {
      root.injectPanel()
      Qt.callLater(root.injectPanel)
    }
  }

  function fmt(seconds) {
    var mins = Math.floor((seconds || 0) / 60)
    var h = Math.floor(mins / 60)
    var m = mins % 60
    if (h > 0) return strings.t("hoursMinutes").arg(Commons.I18n.formatNumber(h)).arg((m < 10 ? "0" : "") + m)
    return strings.t("minutes").arg(Commons.I18n.formatNumber(m))
  }

  // A run of colours around the theme's accent, for apps and websites.
  readonly property var palette: {
    var a = Commons.Color.accent
    var out = []
    var hue = a.hslHue < 0 ? 0.55 : a.hslHue
    var sat = Math.max(0.45, a.hslSaturation)
    var light = Math.min(0.68, Math.max(0.5, a.hslLightness))
    for (var i = 0; i < 8; i++) out.push(Qt.hsla((hue + i * 0.125) % 1, sat, light, 1))
    return out
  }

  function trendText(now, before, key) {
    if (!before) return ""
    var pct = Math.round(100 * (now - before) / before)
    if (pct === 0) return strings.t("trendSame").arg(strings.t(key))
    return (pct > 0 ? "▲ " : "▼ ") + strings.t("trend").arg(Math.abs(pct)).arg(strings.t(key))
  }

  function trendDirection(now, before) {
    if (!before || now === before) return 0
    return now > before ? 1 : -1
  }

  function peakHour(hours) {
    var best = -1, at = -1
    for (var i = 0; i < hours.length; i++) if (hours[i] > best) { best = hours[i]; at = i }
    return best > 0 ? at : -1
  }

  function hourLabel(h) { return (h < 10 ? "0" : "") + h + ":00" }

  readonly property var chartValues: {
    if (!current) return []
    if (tab === "today") return current.hours
    var out = []
    for (var i = 0; i < current.days.length; i++) out.push(current.days[i].seconds)
    return out
  }

  readonly property var chartLabels: {
    if (!current) return []
    var out = []
    if (tab === "today") {
      for (var h = 0; h < 24; h++) out.push(h % 6 === 0 ? (h < 10 ? "0" : "") + h : "")
    } else if (tab === "week") {
      for (var i = 0; i < current.days.length; i++) out.push(current.days[i].label)
    } else {
      for (var j = 0; j < current.days.length; j++) {
        var d = current.days[j].day
        out.push(d === 1 || d % 7 === 1 ? String(d) : "")
      }
    }
    return out
  }

  readonly property int chartHighlight: {
    if (!current) return -1
    if (tab === "today") return current.currentHour
    for (var i = 0; i < current.days.length; i++) if (current.days[i].future) return i - 1
    return current.days.length - 1
  }

  function chartDetail(index) {
    if (!current || index < 0 || index >= chartValues.length) return ""
    if (tab === "today") return hourLabel(index) + " · " + fmt(chartValues[index])
    var d = current.days[index]
    if (tab === "week") return d.label + " · " + fmt(d.seconds)
    return Qt.formatDate(new Date(d.date + "T12:00:00"), "d MMM") + " · " + fmt(d.seconds)
  }

  implicitWidth: button.implicitWidth
  implicitHeight: button.implicitHeight

  Translations { id: strings; directory: Qt.resolvedUrl("i18n") }

  WidgetButton {
    id: button
    anchors.fill: parent
    bar: root.bar
    text: "󰔛 " + (root.ready ? root.fmt(root.todaySeconds) : "–")
    active: root.limitsReached > 0
    tooltipText: !root.ready ? strings.t("starting")
      : root.limitsReached > 0 ? strings.t("tooltip").arg(root.fmt(root.todaySeconds)) + "\n"
        + strings.tn("limitsReached", root.limitsReached).arg(root.limitsReached)
      : strings.t("tooltip").arg(root.fmt(root.todaySeconds))
        + (root.report.today.session >= 60 ? "\n" + strings.t("sinceBreak").arg(root.fmt(root.report.today.session)) : "")
    onPressed: function(mouseButton) { if (mouseButton === Qt.LeftButton) root.toggle() }
  }
}
