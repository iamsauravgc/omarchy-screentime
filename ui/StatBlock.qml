import QtQuick
import qs.Commons
import qs.Commons as Commons

// A headline figure with a caption under it, and an optional trend line
// ("▲ 12% vs yesterday") coloured by whether it went up or down.
Column {
  id: root

  property string value: ""
  property string label: ""
  property string trend: ""
  property int trendDirection: 0          // 1 up, -1 down, 0 none
  property bool large: false
  property bool compact: false          // a small figure in a grid
  property color foreground: Commons.Color.popups.text

  spacing: Style.space(1)

  Text {
    textFormat: Text.PlainText
    width: parent.width
    text: root.value
    color: root.foreground
    font.family: Style.font.family
    font.pixelSize: root.large ? Style.font.displayLarge : root.compact ? Style.font.body : Style.font.heading
    font.bold: true
    elide: Text.ElideRight
  }

  Text {
    textFormat: Text.PlainText
    width: parent.width
    text: root.label
    color: root.foreground
    opacity: 0.55
    font.family: Style.font.family
    font.pixelSize: Style.font.caption
    elide: Text.ElideRight
  }

  Text {
    textFormat: Text.PlainText
    width: parent.width
    visible: root.trend !== ""
    text: root.trend
    // More screen time reads as a warning, less as good news.
    color: root.trendDirection > 0 ? Commons.Color.warning
      : root.trendDirection < 0 ? Commons.Color.accent : root.foreground
    opacity: root.trendDirection === 0 ? 0.55 : 0.9
    font.family: Style.font.family
    font.pixelSize: Style.font.caption
    elide: Text.ElideRight
  }
}
