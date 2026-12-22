import QtQuick
import qs.Commons
import qs.Commons as Commons

// A segmented control: Today / Week / Month.
Rectangle {
  id: root

  property var options: []               // [[key, label], ...]
  property string current: ""
  property color foreground: Commons.Color.popups.text
  signal picked(string key)

  width: parent ? parent.width : implicitWidth
  height: Style.space(28)
  radius: Style.cornerRadius
  color: Util.alpha(foreground, 0.05)
  border.width: 1
  border.color: Util.alpha(foreground, 0.08)

  Row {
    anchors.fill: parent
    anchors.margins: Style.space(3)
    Repeater {
      model: root.options
      delegate: Rectangle {
        required property var modelData
        readonly property bool selected: root.current === modelData[0]
        width: (root.width - Style.space(6)) / Math.max(1, root.options.length)
        height: parent.height
        radius: Math.max(2, Style.cornerRadius - 2)
        color: selected ? Commons.Color.accent : (mouse.containsMouse ? Util.alpha(root.foreground, 0.08) : "transparent")
        Behavior on color { ColorAnimation { duration: Style.duration(120); easing.type: Easing.OutCubic } }
        Text {
          textFormat: Text.PlainText
          anchors.centerIn: parent
          text: modelData[1]
          color: selected ? Commons.Color.popups.background : root.foreground
          opacity: selected ? 1 : 0.75
          font.family: Style.font.family
          font.pixelSize: Style.font.bodySmall
          font.bold: selected
        }
        MouseArea {
          id: mouse
          anchors.fill: parent
          hoverEnabled: true
          cursorShape: Qt.PointingHandCursor
          onClicked: root.picked(modelData[0])
        }
      }
    }
  }
}
