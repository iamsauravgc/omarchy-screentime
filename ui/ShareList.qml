import QtQuick
import qs.Commons
import qs.Commons as Commons

// Where the time went: one stacked bar split by share, then a legend row per
// entry with its colour, name, time and percentage.
Column {
  id: root

  property var items: []                // [{ name, seconds, label?, color?, category? }]
  property var palette: []
  property color foreground: Commons.Color.popups.text
  property var formatTime: function(s) { return String(s) }
  property var formatLimit: formatTime
  property string otherLabel: "Other"
  property int maxRows: -1              // legend rows shown; < 0 shows all
  readonly property int shownRows: maxRows < 0 ? items.length : Math.min(items.length, maxRows)

  // Daily limits (Today only): an hourglass at the end of each row steps
  // through presets; a row with a limit shows "used / limit" and a progress line.
  property bool limitsEditable: false
  property var limitFor: function(name) { return 0 }
  property color warning: Commons.Color.warning
  property color accent: Commons.Color.accent
  signal limitClicked(string name, bool backwards)
  signal limitCleared(string name)

  // Categories (Apps and Websites lists): an icon before the time shows each
  // row's category; clicking it steps to the next one. hint describes the icon
  // under the pointer, for a help line beneath the list.
  property bool categoriesEditable: false
  property var categoryIcon: function(id) { return "" }
  property var categoryLabel: function(id) { return id }
  property string hint: ""
  property bool hintEditable: false
  signal categoryClicked(string name, string category, bool backwards)

  readonly property real sum: {
    var t = 0
    for (var i = 0; i < items.length; i++) t += items[i].seconds
    return Math.max(1, t)
  }

  function colorFor(i) {
    if (items[i] && items[i].color) return items[i].color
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
      model: root.shownRows
      delegate: Item {
        id: row
        required property int index
        readonly property var entry: root.items[index]
        readonly property bool limitable: root.limitsEditable && entry.name !== "Other"
        readonly property int limit: limitable ? root.limitFor(entry.name) : 0
        readonly property bool over: limit > 0 && entry.seconds >= limit
        width: root.width
        height: nameText.implicitHeight + (limit > 0 ? Style.space(5) : 0)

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
          text: entry.label ? entry.label : entry.name === "Other" ? root.otherLabel : entry.name
          color: row.over ? root.warning : root.foreground
          font.family: Style.font.family
          font.pixelSize: Style.font.bodySmall
          font.bold: row.over
          elide: Text.ElideRight
        }
        Row {
          id: figures
          anchors.right: parent.right
          anchors.top: parent.top
          spacing: Style.space(8)
          Text {
            id: tag
            visible: root.categoriesEditable
            readonly property bool tagged: entry.name !== "Other"
            readonly property bool editable: tagged && !!entry.category
            width: Style.space(14)
            horizontalAlignment: Text.AlignHCenter
            textFormat: Text.PlainText
            text: tagged ? root.categoryIcon(entry.category) : ""
            color: tagMouse.containsMouse && editable ? root.accent : root.foreground
            opacity: tagMouse.containsMouse && editable ? 1 : (editable ? 0.55 : 0.25)
            font.family: Style.font.family
            font.pixelSize: Style.font.bodySmall
            MouseArea {
              id: tagMouse
              anchors.fill: parent
              anchors.margins: -Style.space(4)
              enabled: tag.tagged
              hoverEnabled: true
              cursorShape: tag.editable ? Qt.PointingHandCursor : Qt.ArrowCursor
              acceptedButtons: Qt.LeftButton | Qt.RightButton
              onContainsMouseChanged: {
                if (containsMouse) {
                  root.hintEditable = tag.editable
                  root.hint = entry.name + ": " + root.categoryLabel(entry.category)
                }
                else if (root.hint.indexOf(entry.name + ": ") === 0) root.hint = ""
              }
              onClicked: function(mouse) {
                if (tag.editable) root.categoryClicked(entry.name, entry.category, mouse.button === Qt.RightButton)
              }
            }
          }
          Text {
            textFormat: Text.PlainText
            text: root.formatTime(entry.seconds)
            color: row.over ? root.warning : root.foreground
            font.family: Style.font.family
            font.pixelSize: Style.font.bodySmall
            font.bold: row.over
          }
          Text {
            textFormat: Text.PlainText
            width: Style.space(row.limit > 0 ? 44 : 34)
            horizontalAlignment: Text.AlignRight
            text: row.limit > 0 ? "/ " + root.formatLimit(row.limit) : Math.round(100 * entry.seconds / root.sum) + "%"
            color: row.over ? root.warning : root.foreground
            opacity: row.limit > 0 ? 0.8 : 0.5
            font.family: Style.font.family
            font.pixelSize: Style.font.bodySmall
          }
          Text {
            id: hourglass
            visible: root.limitsEditable
            width: Style.space(14)
            horizontalAlignment: Text.AlignHCenter
            textFormat: Text.PlainText
            text: row.limitable ? (row.over ? "󱦟" : "󰔟") : ""
            color: row.over ? root.warning : row.limit > 0 ? root.accent : root.foreground
            opacity: row.limit > 0 || hourglassMouse.containsMouse ? 1 : (rowHover.hovered ? 0.55 : 0.18)
            font.family: Style.font.family
            font.pixelSize: Style.font.bodySmall
            MouseArea {
              id: hourglassMouse
              anchors.fill: parent
              anchors.margins: -Style.space(4)
              enabled: row.limitable
              hoverEnabled: true
              cursorShape: Qt.PointingHandCursor
              acceptedButtons: Qt.LeftButton | Qt.RightButton | Qt.MiddleButton
              onClicked: function(mouse) {
                if (mouse.button === Qt.MiddleButton) root.limitCleared(entry.name)
                else root.limitClicked(entry.name, mouse.button === Qt.RightButton)
              }
            }
          }
        }
        HoverHandler { id: rowHover }

        // Progress towards the limit
        Rectangle {
          visible: row.limit > 0
          anchors.bottom: parent.bottom
          anchors.left: nameText.left
          anchors.right: parent.right
          height: 2
          radius: 1
          color: Util.alpha(root.foreground, 0.1)
          Rectangle {
            width: parent.width * Math.min(1, row.limit > 0 ? entry.seconds / row.limit : 0)
            height: parent.height
            radius: 1
            color: row.over ? root.warning : root.accent
          }
        }
      }
    }
  }
}
