import QtQuick
import Quickshell
import qs.Commons
import qs.Commons as Commons
import qs.Ui
import "ui"

// The Screen Time card. BarWidget.qml holds the data and helpers and hands
// itself in as hostWidget; this file only lays the card out.
Panel {
  id: root
  moduleName: "io.github.iamsauravgc.screentime"
  manageIpc: false

  property var anchorItem: null
  property var hostWidget: null
  readonly property var host: hostWidget

  function open() { root.controller.show() }
  function close() { root.controller.hide() }

  function switchPanel(direction) {
    if (root.bar && typeof root.bar.switchPanelFrom === "function")
      return root.bar.switchPanelFrom(root.hostWidget || root, direction)
    return false
  }

  Translations { id: strings; directory: Qt.resolvedUrl("i18n") }

  KeyboardPanel {
    id: panel
    anchorItem: root.anchorItem
    owner: root.hostWidget || root
    bar: root.bar
    open: root.opened && !!root.host
    focusTarget: keyCatcher
    contentWidth: panel.fittedContentWidth(Style.space(380))
    contentHeight: panel.fittedContentHeight(column.implicitHeight)

    PanelKeyCatcher {
      id: keyCatcher
      anchors.fill: parent
      onCloseRequested: root.close()
      onTabRequested: function(direction) { root.switchPanel(direction) }

        ReceiptPrinter {
          id: printer
          host: root.host
          onOutcomeChanged: if (outcome && outcome !== "printing") outcomeShown.restart()
        }
        Timer { id: outcomeShown; interval: 4000; onTriggered: printer.outcome = "" }

        Column {
          id: column
          width: parent.width
          spacing: Style.space(10)

          // Title row: title, date, and the settings button
          Item {
            width: parent.width
            height: titleText.implicitHeight
            Text {
              id: titleText
              textFormat: Text.PlainText
              text: "󰔛  " + strings.t("title") + (host.settingsOpen ? " · " + strings.t("settings") : "")
              color: host.fg
              font.family: Style.font.family
              font.pixelSize: Style.font.subtitle
              font.bold: true
            }
            Text {
              textFormat: Text.PlainText
              anchors.right: gear.left
              anchors.rightMargin: Style.space(10)
              anchors.verticalCenter: parent.verticalCenter
              visible: !host.settingsOpen
              text: Qt.formatDate(new Date(), "ddd, d MMM")
              color: host.fg
              opacity: 0.55
              font.family: Style.font.family
              font.pixelSize: Style.font.bodySmall
            }
            Text {
              id: gear
              textFormat: Text.PlainText
              anchors.right: parent.right
              anchors.verticalCenter: parent.verticalCenter
              text: host.settingsOpen ? "󰅖" : "󰒓"
              color: host.settingsOpen ? Commons.Color.accent : host.fg
              opacity: gearMouse.containsMouse || host.settingsOpen ? 1 : 0.6
              font.family: Style.font.family
              font.pixelSize: Style.font.subtitle
              MouseArea {
                id: gearMouse
                anchors.fill: parent
                anchors.margins: -Style.space(5)
                hoverEnabled: true
                cursorShape: Qt.PointingHandCursor
                onClicked: host.settingsOpen = !host.settingsOpen
              }
            }
          }

          // ------------------------------------------------ main view
          Tabs {
            visible: !host.settingsOpen
            options: [["today", strings.t("today")], ["week", strings.t("week")], ["month", strings.t("month")]]
            current: host.tab
            onPicked: function(key) { host.tab = key }
          }

          Text {
            visible: !host.ready
            width: parent.width
            textFormat: Text.PlainText
            wrapMode: Text.WordWrap
            text: host.service && host.service.error ? host.service.error : strings.t("starting")
            color: host.fg
            opacity: 0.7
            font.family: Style.font.family
            font.pixelSize: Style.font.bodySmall
          }

          // Summary: the total, four small figures, and the chart
          Card {
            visible: host.ready && !host.settingsOpen
            Row {
              width: parent.width
              spacing: Style.space(12)
              StatBlock {
                width: (parent.width - Style.space(12)) * 0.36
                large: true
                value: host.current ? host.fmt(host.current.total) : ""
                label: host.tab === "today" ? strings.t("screenTimeToday")
                  : host.tab === "week" ? strings.t("screenTimeWeek") : strings.t("screenTimeMonth")
                trend: host.current ? host.trendText(host.current.total, host.current.previous,
                  host.tab === "today" ? "vsYesterday" : host.tab === "week" ? "vsLastWeek" : "vsLastMonth") : ""
                trendDirection: host.current ? host.trendDirection(host.current.total, host.current.previous) : 0
              }
              Grid {
                id: figures
                width: (parent.width - Style.space(12)) * 0.64
                columns: 2
                columnSpacing: Style.space(10)
                rowSpacing: Style.space(6)
                readonly property real cell: (width - columnSpacing) / 2
                StatBlock {
                  width: figures.cell
                  compact: true
                  value: !host.current ? ""
                    : host.tab === "today"
                      ? (host.peakHour(host.current.hours) >= 0 ? host.hourLabel(host.peakHour(host.current.hours)) : "–")
                      : host.fmt(host.current.average)
                  label: host.tab === "today" ? strings.t("peakHour") : strings.t("dailyAverage")
                }
                StatBlock {
                  width: figures.cell
                  compact: true
                  value: host.current && host.current.apps.length ? host.current.apps[0].name : "–"
                  label: strings.t("topApp")
                }
                StatBlock {
                  width: figures.cell
                  compact: true
                  value: host.current ? Commons.I18n.formatNumber(host.tab === "today"
                    ? host.current.pickups : host.current.pickupsAverage) : ""
                  label: host.tab === "today" ? strings.t("pickupsShort") : strings.t("pickupsADay")
                }
                StatBlock {
                  width: figures.cell
                  compact: true
                  value: host.current ? host.fmt(host.current.longest) : ""
                  label: strings.t("longestStretch")
                }
              }
            }

            Rectangle {
              width: parent.width
              height: 1
              color: Util.alpha(host.fg, 0.08)
            }

            CardHeader {
              title: host.tab === "today" ? strings.t("byHour") : strings.t("byDay")
              detail: chart.hoveredIndex >= 0 ? host.chartDetail(chart.hoveredIndex)
                : host.tab === "today" ? "" : strings.t("averageLine").arg(host.fmt(host.current ? host.current.average : 0))
            }
            BarChart {
              id: chart
              chartHeight: Style.space(54)
              values: host.chartValues
              labels: host.chartLabels
              highlightIndex: host.chartHighlight
              futureFrom: host.tab === "today" ? (host.current ? host.current.currentHour + 1 : -1) : host.chartHighlight + 1
              average: host.tab === "today" || !host.current ? -1 : host.current.average
              barColor: host.palette[0]
            }
          }

          // Breakdown: apps or websites, top few first
          Card {
            visible: host.ready && !host.settingsOpen && !!host.current && host.current.apps.length > 0
            Item {
              width: parent.width
              height: listSwitch.height
              Tabs {
                id: listSwitch
                width: Style.space(270)
                options: [["apps", strings.t("apps")], ["sites", strings.t("websites")], ["categories", strings.t("categories")]]
                current: host.shownList
                onPicked: function(key) { host.list = key }
              }
              Text {
                anchors.right: parent.right
                anchors.verticalCenter: parent.verticalCenter
                textFormat: Text.PlainText
                anchors.left: listSwitch.right
                anchors.leftMargin: Style.space(8)
                horizontalAlignment: Text.AlignRight
                elide: Text.ElideRight
                text: !host.current ? "" : host.shownList === "sites" ? strings.t("inBrowsers")
                  : host.shownList === "categories" ? ""
                  : strings.tn("appCount", host.current.apps.length).arg(host.current.apps.length)
                color: host.fg
                opacity: 0.55
                font.family: Style.font.family
                font.pixelSize: Style.font.caption
              }
            }
            ShareList {
              id: shareList
              items: host.shownItems
              maxRows: host.showAll ? -1 : host.topRows
              palette: host.shownList === "sites" ? host.palette.slice(3).concat(host.palette.slice(0, 3)) : host.palette
              categoriesEditable: host.shownList !== "categories"
              categoryIcon: host.categoryIcon
              categoryLabel: host.categoryLabel
              onCategoryClicked: function(name, category, backwards) {
                host.cycleCategory(host.shownList === "sites" ? "site" : "app", name, category, backwards)
              }
              formatTime: host.fmt
              otherLabel: strings.t("other")
              limitsEditable: host.tab === "today" && host.shownList !== "categories"
              formatLimit: host.fmtLimit
              limitFor: function(name) { return host.limitFor(host.shownList === "sites" ? "site" : "app", name) }
              onLimitClicked: function(name, backwards) { host.cycleLimit(host.shownList === "sites" ? "site" : "app", name, backwards) }
              onLimitCleared: function(name) { host.clearLimit(host.shownList === "sites" ? "site" : "app", name) }
            }
            Text {
              visible: host.shownList !== "categories"
              width: parent.width
              textFormat: Text.PlainText
              elide: Text.ElideRight
              text: !shareList.hint ? strings.t("categoryHelp")
                : shareList.hintEditable ? strings.t("categoryHint").arg(shareList.hint) : shareList.hint
              color: host.fg
              opacity: shareList.hint ? 0.8 : 0.45
              font.family: Style.font.family
              font.pixelSize: Style.font.caption
            }
            Text {
              visible: host.shownItems.length > host.topRows
              anchors.horizontalCenter: parent.horizontalCenter
              textFormat: Text.PlainText
              text: host.showAll ? strings.t("showLess") : strings.t("showAll").arg(host.shownItems.length)
              color: Commons.Color.accent
              opacity: moreMouse.containsMouse ? 1 : 0.8
              font.family: Style.font.family
              font.pixelSize: Style.font.caption
              font.bold: true
              MouseArea {
                id: moreMouse
                anchors.fill: parent
                anchors.margins: -Style.space(4)
                hoverEnabled: true
                cursorShape: Qt.PointingHandCursor
                onClicked: host.showAll = !host.showAll
              }
            }
          }

          Text {
            visible: host.ready && !host.settingsOpen && !!host.current && host.current.total === 0
            width: parent.width
            textFormat: Text.PlainText
            wrapMode: Text.WordWrap
            horizontalAlignment: Text.AlignHCenter
            text: strings.t("noData")
            color: host.fg
            opacity: 0.6
            font.family: Style.font.family
            font.pixelSize: Style.font.bodySmall
          }

          // The period as a receipt: a picture in Pictures and on the clipboard
          Item {
            visible: host.ready && !host.settingsOpen && (host.tab === "today" || host.tab === "week")
              && !!host.current && !!host.current.receipt && host.current.receipt.minutes > 0
            width: parent.width
            height: printButton.implicitHeight
            Button {
              id: printButton
              anchors.left: parent.left
              bordered: true
              foreground: host.fg
              fontSize: Style.font.bodySmall
              iconSize: Style.font.body
              iconText: "\u{F0449}"
              text: strings.t("receipt.print")
              onClicked: printer.start()
            }
            Text {
              anchors.left: printButton.right
              anchors.right: parent.right
              anchors.leftMargin: Style.space(10)
              anchors.verticalCenter: parent.verticalCenter
              horizontalAlignment: Text.AlignRight
              textFormat: Text.PlainText
              elide: Text.ElideRight
              text: printer.outcome ? strings.t("receipt." + printer.outcome)
                : host.receiptNames ? "\u{F0208}  " + strings.t("receipt.namesOn")
                : "\u{F0209}  " + strings.t("receipt.namesOff")
              color: printer.outcome === "failed" ? Commons.Color.warning : host.fg
              opacity: namesMouse.containsMouse || printer.outcome ? 0.9 : 0.6
              font.family: Style.font.family
              font.pixelSize: Style.font.caption
              MouseArea {
                id: namesMouse
                anchors.fill: parent
                anchors.margins: -Style.space(5)
                enabled: !printer.outcome
                hoverEnabled: true
                cursorShape: Qt.PointingHandCursor
                onClicked: if (host.service) host.service.setReceiptNames(!host.receiptNames)
              }
            }
          }

          // ------------------------------------------------ settings view
          Card {
            visible: host.ready && host.settingsOpen
            Toggle {
              width: parent.width
              label: strings.t("breakReminder")
              description: host.breakMinutes > 0 ? strings.t("breakReminderHelp").arg(host.fmt(host.breakMinutes * 60))
                                                 : strings.t("breakReminderOff")
              checked: host.breakMinutes > 0
              foreground: host.fg
              titleSize: Style.font.bodySmall
              onClicked: if (host.service) host.service.setBreakReminder(host.breakMinutes > 0 ? 0 : 50)
            }
            Toggle {
              width: parent.width
              label: strings.t("weeklyReport")
              description: strings.t("weeklyReportHelp")
              checked: host.weeklyReport
              foreground: host.fg
              titleSize: Style.font.bodySmall
              onClicked: if (host.service) host.service.setWeeklyReport(!host.weeklyReport)
            }
          }

          Card {
            visible: host.settingsOpen
            CardHeader {
              title: strings.t("limitsTitle")
              detail: host.limits.length ? strings.tn("limitsSet", host.limits.length).arg(host.limits.length) : ""
            }
            Text {
              width: parent.width
              textFormat: Text.PlainText
              wrapMode: Text.WordWrap
              text: strings.t("limitHelp") + ": " + strings.t("limitHelpShort") + "."
              color: host.fg
              opacity: 0.7
              font.family: Style.font.family
              font.pixelSize: Style.font.caption
            }
          }

          Card {
            visible: host.settingsOpen
            CardHeader { title: strings.t("privacyTitle") }
            Text {
              width: parent.width
              textFormat: Text.PlainText
              wrapMode: Text.WordWrap
              text: strings.t("privacy")
              color: host.fg
              opacity: 0.7
              font.family: Style.font.family
              font.pixelSize: Style.font.caption
            }
          }
        }
    }
  }
}
