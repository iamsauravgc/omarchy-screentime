import QtQuick
import qs.Commons
import qs.Commons as Commons

// Card title in the accent on the left, a quiet detail on the right.
Item {
  id: root

  property string title: ""
  property string detail: ""
  property color foreground: Commons.Color.popups.text

  width: parent ? parent.width : implicitWidth
  implicitHeight: Math.max(titleText.implicitHeight, detailText.implicitHeight)

  Text {
    id: titleText
    textFormat: Text.PlainText
    anchors.left: parent.left
    anchors.verticalCenter: parent.verticalCenter
    width: Math.min(implicitWidth, parent.width - detailText.implicitWidth - Style.space(8))
    text: root.title
    color: Commons.Color.accent
    font.family: Style.font.family
    font.pixelSize: Style.font.body
    font.bold: true
    elide: Text.ElideRight
  }

  Text {
    id: detailText
    textFormat: Text.PlainText
    anchors.right: parent.right
    anchors.verticalCenter: parent.verticalCenter
    text: root.detail
    color: root.foreground
    opacity: 0.6
    font.family: Style.font.family
    font.pixelSize: Style.font.bodySmall
  }
}
