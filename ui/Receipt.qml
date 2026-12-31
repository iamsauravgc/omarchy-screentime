import QtQuick
import QtQuick.Effects
import qs.Commons
import qs.Commons as Commons

// Screen time as a shop receipt, drawn at the size it is saved: apps and
// websites as the items, the period's total, and a barcode made of its hours.
// Its colours and fonts are its own, not the theme's: it is a picture to keep
// or share, so it looks the same for everyone.
Rectangle {
  id: root

  property var host: null               // BarWidget: fmt, categoryLabel
  property string tab: "today"          // "today" or "week"
  property var period: null             // the report for that tab
  property var limits: []
  property bool names: true             // false: categories only

  readonly property bool week: tab === "week"
  readonly property var receipt: period ? period.receipt : ({ minutes: 0, start: "", items: [], categories: [] })
  readonly property var formats: Qt.locale(Commons.I18n.formatLocale)
  readonly property color ink: "#111111"
  readonly property color faint: "#666666"
  readonly property color red: "#e3262e"
  readonly property string mono: monoFont.name
  readonly property string display: displayFont.name
  readonly property bool fontsReady: monoFont.status !== FontLoader.Loading
    && monoBoldFont.status !== FontLoader.Loading && displayFont.status !== FontLoader.Loading

  width: 1080
  height: Math.max(1080, Math.ceil(paper.height) + 60)
  color: "#1f3cff"
  LayoutMirroring.enabled: false
  LayoutMirroring.childrenInherit: true

  Commons.Translations { id: strings; directory: Qt.resolvedUrl("../i18n") }
  FontLoader { id: monoFont; source: Qt.resolvedUrl("../fonts/MartianMono-Regular.ttf") }
  FontLoader { id: monoBoldFont; source: Qt.resolvedUrl("../fonts/MartianMono-SemiBold.ttf") }
  FontLoader { id: displayFont; source: Qt.resolvedUrl("../fonts/FamiljenGrotesk-Bold.ttf") }

  function day(iso) { return new Date(iso + "T12:00:00") }
  function time(minutes) { return host ? host.fmt(minutes * 60) : "" }
  function longDate(date) { return formats.toString(date, "d MMMM") }

  readonly property string dateLine: {
    if (!receipt.start) return ""
    var first = day(receipt.start)
    if (!week) return formats.toString(first, "dddd d MMMM")
    var last = new Date(first)
    last.setDate(last.getDate() + 6)
    return strings.t("receipt.dates").arg(longDate(first)).arg(longDate(last))
  }

  readonly property var categoryLines: receipt.categories.map(function(c) {
    return { name: host ? host.categoryLabel(c.name) : c.name, minutes: c.minutes }
  })
  readonly property var itemLines: !names ? categoryLines : receipt.items.map(function(i) {
    return { name: i.rest ? strings.t("receipt.rest") : i.name, minutes: i.minutes }
  })

  readonly property var facts: {
    if (!period) return []
    if (!week) return [
      [strings.t("pickupsShort"), Commons.I18n.formatNumber(period.pickups)],
      [strings.t("receipt.longest"), host ? host.fmt(period.longest) : ""]]
    var best = null
    for (var i = 0; i < period.days.length; i++)
      if (!best || period.days[i].seconds > best.seconds) best = period.days[i]
    return [
      [strings.t("dailyAverage"), host ? host.fmt(period.average) : ""],
      [strings.t("receipt.busiest"), best && best.date ? formats.standaloneDayName(day(best.date).getDay(), Locale.LongFormat) : "–"]]
  }

  // The rubber stamp: a limit you went over, or how the week compares.
  readonly property string stamp: {
    if (!period) return ""
    if (week && period.previous >= 60) {
      var more = Math.round((period.total - period.previous) / 60)
      return more === 0 ? strings.t("receipt.same")
        : strings.t(more > 0 ? "receipt.more" : "receipt.less").arg(time(Math.abs(more)))
    }
    if (!week && limits.length) {
      var worst = null, reached = false
      for (var i = 0; i < limits.length; i++) {
        var over = limits[i].used - limits[i].seconds
        reached = reached || over >= 0
        if (over >= 60 && (!worst || over > worst.over)) worst = { name: limits[i].name, over: over }
      }
      if (worst) return names ? strings.t("receipt.overNamed").arg(time(Math.floor(worst.over / 60))).arg(worst.name)
                              : strings.t("receipt.over").arg(time(Math.floor(worst.over / 60)))
      if (!reached) return strings.t("receipt.kept")
    }
    return categoryLines.length ? strings.t("receipt.mostly").arg(categoryLines[0].name) : ""
  }

  // "8h 05m" cut into figures and units, so the units can be set smaller.
  // (Digits by range: QML's JavaScript has no \p{Nd}.)
  readonly property string digits: "0-9\u0660-\u0669\u06f0-\u06f9\u0966-\u096f\u09e6-\u09ef"
  readonly property var totalParts: time(receipt.minutes).match(new RegExp("[" + digits + "]+|[^\\s" + digits + "]+", "g")) || []

  component Line: Item {
    property string label: ""
    property string value: ""
    property bool small: false
    property color labelColor: small ? "#555555" : root.ink
    width: parent ? parent.width : 0
    height: small ? 34 : 43
    Text {
      anchors.verticalCenter: parent.verticalCenter
      width: parent.width - amount.implicitWidth - 24
      textFormat: Text.PlainText
      text: parent.label
      elide: Text.ElideRight
      maximumLineCount: 1
      color: parent.labelColor
      font.family: root.mono
      font.pixelSize: parent.small ? 20 : 23
    }
    Text {
      id: amount
      anchors.right: parent.right
      anchors.verticalCenter: parent.verticalCenter
      textFormat: Text.PlainText
      text: parent.value
      color: root.ink
      font.family: root.mono
      font.weight: Font.DemiBold
      font.pixelSize: parent.small ? 20 : 23
    }
  }

  component Dashes: Item {
    width: parent ? parent.width : 0
    height: 3
    clip: true
    Row {
      spacing: (parent.width - 55 * 6) / 54
      Repeater { model: 55; Rectangle { width: 6; height: 3; color: root.ink } }
    }
  }

  component Gap: Item { width: 1 }

  Item {
    id: paper
    x: 160
    width: 760
    height: body.y + body.height + 30

    layer.enabled: true
    layer.effect: MultiEffect {
      shadowEnabled: true
      shadowColor: "#0a1a8c"
      shadowOpacity: 0.6
      shadowBlur: 1
      blurMax: 48
      shadowVerticalOffset: 24
    }

    Rectangle { width: parent.width; height: parent.height - 13; color: "white" }
    // The torn edge: a row of squares standing on their corners.
    Item {
      y: parent.height - 13.5
      width: parent.width
      height: 14
      clip: true
      Repeater {
        model: 29
        Rectangle {
          required property int index
          readonly property real pitch: paper.width / 29
          width: pitch / Math.SQRT2
          height: width
          x: (index + 0.5) * pitch - width / 2
          y: -height / 2
          rotation: 45
          antialiasing: true
          color: "white"
        }
      }
    }

    Column {
      id: body
      x: 56
      y: 50
      width: parent.width - 112

      Text {
        width: parent.width
        horizontalAlignment: Text.AlignHCenter
        textFormat: Text.PlainText
        text: strings.t("receipt.title")
        color: root.ink
        font.family: root.display
        font.weight: Font.Bold
        font.pixelSize: 62
        font.letterSpacing: -2.6
        lineHeight: 64
        lineHeightMode: Text.FixedHeight
      }
      Gap { height: 10 }
      Text {
        width: parent.width
        horizontalAlignment: Text.AlignHCenter
        textFormat: Text.PlainText
        elide: Text.ElideRight
        text: root.dateLine
        color: root.faint
        font.family: root.mono
        font.pixelSize: 20
      }
      Gap { height: 24 }

      Dashes {}
      Gap { height: 14 }
      Repeater {
        model: root.itemLines
        Line { required property var modelData; label: modelData.name; value: root.time(modelData.minutes) }
      }
      Gap { height: 14 }

      Dashes { visible: root.names }
      Gap { height: 14; visible: root.names }
      Repeater {
        model: root.names ? root.categoryLines : []
        Line { required property var modelData; small: true; label: modelData.name; value: root.time(modelData.minutes) }
      }
      Gap { height: 14; visible: root.names }

      Dashes {}
      Item {
        width: parent.width
        height: 138
        Text {
          anchors.verticalCenter: parent.verticalCenter
          textFormat: Text.PlainText
          text: strings.t("receipt.total")
          color: root.ink
          font.family: root.mono
          font.weight: Font.DemiBold
          font.pixelSize: 27
        }
        Row {
          anchors.right: parent.right
          anchors.verticalCenter: parent.verticalCenter
          Repeater {
            model: root.totalParts
            Text {
              id: part
              required property string modelData
              required property int index
              readonly property bool figure: new RegExp("^[" + root.digits + "]").test(modelData)
              anchors.baseline: parent.top
              anchors.baselineOffset: 98
              rightPadding: figure ? 2 : index < root.totalParts.length - 1 ? 14 : 0
              textFormat: Text.PlainText
              text: modelData
              color: root.ink
              font.family: root.display
              font.weight: Font.Bold
              font.pixelSize: figure ? 116 : 62
              font.letterSpacing: figure ? -6 : -2
            }
          }
          height: 116
        }
      }

      Repeater {
        model: root.facts
        Line { required property var modelData; small: true; labelColor: root.ink; label: modelData[0]; value: modelData[1] }
      }
      Gap { height: 16 }

      Rectangle {
        visible: root.stamp !== ""
        width: parent.width
        height: stampText.implicitHeight + 36
        color: "transparent"
        border.width: 4
        border.color: root.red
        Text {
          id: stampText
          anchors.centerIn: parent
          width: parent.width - 40
          horizontalAlignment: Text.AlignHCenter
          textFormat: Text.PlainText
          wrapMode: Text.Wrap
          maximumLineCount: 2
          elide: Text.ElideRight
          text: root.stamp
          color: root.red
          font.family: root.mono
          font.weight: Font.DemiBold
          font.pixelSize: 23
        }
      }
      Gap { height: 32 }

      // Today: one bar per hour, as wide as the time in it. Week: a stripe per
      // hour, grouped by day.
      Row {
        id: barcode
        readonly property var slots: !root.period ? [] : root.week
          ? root.period.days.map(function(d) { return d.seconds / 3600 })
          : root.period.hours.map(function(s) { return Math.min(1, s / 3600) })
        readonly property real slotWidth: slots.length ? parent.width / slots.length : 0
        // Ten hours fill a day's space; a longer day packs its stripes closer.
        readonly property real pitch: Math.min(9, (slotWidth - 8) / Math.max(1, Math.max.apply(null, slots.concat([1]))))
        height: 178
        Repeater {
          model: barcode.slots
          Item {
            id: slot
            required property real modelData
            width: barcode.slotWidth
            height: 178
            Rectangle {
              visible: !root.week && slot.modelData >= 1 / 60
              width: Math.max(2, slot.modelData * slot.width * 0.82)
              height: parent.height
              antialiasing: true
              color: root.ink
            }
            Repeater {
              model: root.week ? Math.round(slot.modelData) || (slot.modelData >= 1 / 60 ? 1 : 0) : 0
              Rectangle {
                required property int index
                x: index * barcode.pitch
                width: barcode.pitch * 5 / 9
                height: slot.height
                antialiasing: true
                color: root.ink
              }
            }
          }
        }
      }
      Gap { height: 8 }
      Row {
        id: labels
        readonly property var texts: {
          if (root.week) return !root.period ? [] : root.period.days.map(function(d) {
            return d.date ? root.formats.standaloneDayName(root.day(d.date).getDay(), Locale.ShortFormat) : ""
          })
          var half = /a/i.test(root.formats.timeFormat(Locale.ShortFormat))
          return [0, 6, 12, 18].map(function(h) {
            return root.formats.toString(new Date(2026, 0, 1, h), half ? "h ap" : "HH:mm")
          })
        }
        Repeater {
          model: labels.texts
          Text {
            required property string modelData
            width: body.width / labels.texts.length
            textFormat: Text.PlainText
            text: modelData
            color: root.faint
            font.family: root.mono
            font.pixelSize: 16
          }
        }
      }
      Gap { height: 24 }
      Item {
        width: parent.width
        height: 24
        Text {
          textFormat: Text.PlainText
          text: strings.t("receipt.footer")
          color: root.faint
          font.family: root.mono
          font.pixelSize: 17
        }
        Text {
          anchors.right: parent.right
          textFormat: Text.PlainText
          text: "omarchy-screentime"
          color: root.faint
          font.family: root.mono
          font.pixelSize: 17
        }
      }
    }
  }
}
