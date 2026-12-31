import QtQuick
import Quickshell
import Quickshell.Io

// Turns the period on screen into a picture: draws the receipt out of sight,
// saves it in the Pictures folder and copies it to the clipboard. Lives in the
// open card, because an item can only be drawn while its window is showing.
Item {
  id: root

  property var host: null
  property string outcome: ""           // "", "printing", "copied", "saved" or "failed"
  property var job: null                // what is being printed, fixed at the click

  // Clipped to nothing rather than hidden: a hidden item is drawn blank.
  width: 0
  height: 0
  clip: true

  // Private to this user, and gone once the picture is in place.
  readonly property string draft: (Quickshell.env("XDG_RUNTIME_DIR") || "/tmp") + "/omarchy-screentime-receipt.png"

  function start() {
    if (outcome === "printing" || !host || !host.current || (host.tab !== "today" && host.tab !== "week")) return
    job = { tab: host.tab, period: host.current, limits: host.limits, names: host.receiptNames }
    outcome = "printing"
    settle.ticks = 0
    settle.restart()
    giveUp.restart()
  }

  function finish(result) {
    giveUp.stop()
    settle.stop()
    job = null
    outcome = result
  }

  Loader {
    id: sheet
    active: root.job !== null
    sourceComponent: Receipt {
      host: root.host
      tab: root.job ? root.job.tab : "today"
      period: root.job ? root.job.period : null
      limits: root.job ? root.job.limits : []
      names: root.job ? root.job.names : true
    }
  }

  // A few frames for the fonts and the layout to settle.
  Timer {
    id: settle
    property int ticks: 0
    interval: 60
    repeat: true
    onTriggered: {
      if (!sheet.item || !sheet.item.fontsReady || ++ticks < 3) return
      stop()
      var ok = sheet.item.grabToImage(function(result) {
        if (root.outcome !== "printing") return
        if (result.saveToFile(root.draft)) store.running = true
        else root.finish("failed")
      }, Qt.size(sheet.item.width, sheet.item.height))
      if (!ok) root.finish("failed")
    }
  }

  Timer { id: giveUp; interval: 10000; onTriggered: root.finish("failed") }

  Process {
    id: store
    // Paths and names are arguments, never part of the script.
    command: ["/bin/sh", "-c",
      'dir=$(xdg-user-dir PICTURES 2>/dev/null)\n'
      + 'if [ -z "$dir" ] || [ "$dir" = "$HOME" ]; then dir="$HOME/Pictures"; fi\n'
      + 'mkdir -p -- "$dir" && mv -- "$1" "$dir/$2" || { rm -f -- "$1"; exit 1; }\n'
      + 'wl-copy --type image/png <"$dir/$2" >/dev/null 2>&1 || exit 3\n',
      "sh", root.draft,
      "screen-time-" + (root.job && root.job.tab === "week" ? "week-" : "") + root.stamp + ".png"]
    onExited: function(code) { root.finish(code === 0 ? "copied" : code === 3 ? "saved" : "failed") }
  }
  readonly property string stamp: job ? Qt.formatDateTime(new Date(), "yyyy-MM-dd-HHmmss") : ""
}
