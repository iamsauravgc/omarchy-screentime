import QtQuick
import qs.Commons
import qs.Commons as Commons

// Crisp vertical bars, one per value, with sparse labels under them and a
// dashed average line. Hovering a bar sets hoveredIndex so the card can name
// it. Bars are Rectangles snapped to whole pixels, so they stay sharp on a
// fractional-scale display.
Item {
  id: root

  property var values: []
  property var labels: []               // shown under the bars; "" leaves a gap
  property int highlightIndex: -1       // the current hour or day
  property int futureFrom: -1           // bars from here on have not happened yet
  property real average: -1             // draws a dashed line; < 0 hides it
  property color barColor: Commons.Color.accent
  property color foreground: Commons.Color.popups.text
  property real chartHeight: Style.space(70)
  readonly property int hoveredIndex: hover.hovered ? Math.floor(hover.point.position.x / Math.max(1, slot)) : -1

  readonly property int count: Array.isArray(values) ? values.length : 0
  readonly property real slot: count > 0 ? width / count : width
  readonly property real gap: Math.max(1, Math.round(slot * 0.22))
  readonly property real maxValue: {
    var m = 0
    for (var i = 0; i < count; i++) m = Math.max(m, values[i])
    return Math.max(m, average, 1)
  }

  width: parent ? parent.width : implicitWidth
  implicitHeight: chartHeight + labelRow.height + Style.space(4)

  HoverHandler { id: hover }

  // Baseline
  Rectangle {
    x: 0
    y: root.chartHeight
    width: root.width
    height: 1
    antialiasing: false
    color: Util.alpha(root.foreground, 0.14)
  }

  Repeater {
    model: root.count
    delegate: Rectangle {
      required property int index
      readonly property real v: root.values[index] || 0
      readonly property bool future: root.futureFrom >= 0 && index >= root.futureFrom
      readonly property bool hot: index === root.hoveredIndex || (root.hoveredIndex < 0 && index === root.highlightIndex)
      x: Math.round(index * root.slot + root.gap / 2)
      width: Math.max(1, Math.round(root.slot - root.gap))
      height: future || v <= 0 ? 2 : Math.max(2, Math.round((root.chartHeight - Style.space(4)) * v / root.maxValue))
      y: root.chartHeight - height
      radius: Math.min(width / 2, Style.space(2))
      antialiasing: false
      color: future || v <= 0 ? Util.alpha(root.foreground, 0.12) : root.barColor
      opacity: future ? 1 : hot ? 1 : 0.72
    }
  }

  // Average line, dashed
  Row {
    visible: root.average > 0
    y: Math.round(root.chartHeight - (root.chartHeight - Style.space(4)) * root.average / root.maxValue)
    spacing: Style.space(3)
    Repeater {
      model: Math.ceil(root.width / Style.space(7))
      delegate: Rectangle {
        width: Style.space(4)
        height: 1
        antialiasing: false
        color: Util.alpha(root.foreground, 0.45)
      }
    }
  }

  Item {
    id: labelRow
    y: root.chartHeight + Style.space(4)
    width: root.width
    height: Style.font.caption + Style.space(2)
    Repeater {
      model: root.count
      delegate: Text {
        required property int index
        readonly property string label: Array.isArray(root.labels) ? String(root.labels[index] || "") : ""
        visible: label !== ""
        textFormat: Text.PlainText
        x: Math.round(index * root.slot + root.slot / 2 - implicitWidth / 2)
        text: label
        color: root.foreground
        opacity: index === root.highlightIndex ? 0.9 : 0.5
        font.family: Style.font.family
        font.pixelSize: Style.font.caption
        font.bold: index === root.highlightIndex
      }
    }
  }
}
