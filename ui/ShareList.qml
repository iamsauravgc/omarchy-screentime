import QtQuick
import qs.Commons
import qs.Commons as Commons

// Where the time went: one stacked bar split by share, then a legend row per
// entry with its colour, name, time and percentage.
Column {
  id: root

  property var items: []                // [{ name, seconds }]
  property var palette: []
  property color foreground: Commons.Color.popups.text
  property var formatTime: function(s) { return String(s) }
  property string otherLabel: "Other"

  readonly property real sum: {
    var t = 0
    for (var i = 0; i < items.length; i++) t += items[i].seconds
    return Math.max(1, t)
  }

  function colorFor(i) {
    if (items[i] && items[i].name === "Other") return Util.alpha(foreground, 0.3)
    return palette.length ? palette[i % palette.length] : Commons.Color.accent
  }

  width: parent ? parent.width : implicitWidth
  spacing: Style.space(8)

  // Stacked share bar
  Item {
    width: root.width
    height: Style.space(8)
    Rectangle {
      anchors.fill: parent
      radius: height / 2
      color: Util.alpha(root.foreground, 0.08)
    }
    Row {
      id: stack
      anchors.fill: parent
      spacing: 1
      Repeater {
        model: root.items.length
        delegate: Rectangle {
          required property int index
          width: Math.max(2, Math.floor((root.width - (root.items.length - 1)) * root.items[index].seconds / root.sum))
          height: stack.height
          radius: index === 0 || index === root.items.length - 1 ? height / 2 : 1
          color: root.colorFor(index)
        }
      }
    }
  }

  // Legend
  Column {
    width: root.width
    spacing: Style.space(5)
    Repeater {
      model: root.items.length
      delegate: Item {
        required property int index
        readonly property var entry: root.items[index]
        width: root.width
        height: nameText.implicitHeight

        Rectangle {
          id: swatch
          anchors.verticalCenter: parent.verticalCenter
          width: Style.space(8)
          height: width
          radius: Style.space(2)
          color: root.colorFor(index)
        }
        Text {
          id: nameText
          textFormat: Text.PlainText
          anchors.left: swatch.right
          anchors.leftMargin: Style.space(8)
          width: parent.width - swatch.width - Style.space(8) - figures.width - Style.space(8)
          text: entry.name === "Other" ? root.otherLabel : entry.name
          color: root.foreground
          font.family: Style.font.family
          font.pixelSize: Style.font.bodySmall
          elide: Text.ElideRight
        }
        Row {
          id: figures
          anchors.right: parent.right
          anchors.verticalCenter: parent.verticalCenter
          spacing: Style.space(8)
          Text {
            textFormat: Text.PlainText
            text: root.formatTime(entry.seconds)
            color: root.foreground
            font.family: Style.font.family
            font.pixelSize: Style.font.bodySmall
          }
          Text {
            textFormat: Text.PlainText
            width: Style.space(34)
            horizontalAlignment: Text.AlignRight
            text: Math.round(100 * entry.seconds / root.sum) + "%"
            color: root.foreground
            opacity: 0.5
            font.family: Style.font.family
            font.pixelSize: Style.font.bodySmall
          }
        }
      }
    }
  }
}
