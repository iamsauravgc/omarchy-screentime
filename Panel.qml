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

        Column {
          id: column
          width: parent.width
          spacing: Style.space(10)

          // Title row
          Item {
            width: parent.width
            height: titleText.implicitHeight
            Text {
              id: titleText
              textFormat: Text.PlainText
              text: "󰔛  " + strings.t("title")
              color: host.fg
              font.family: Style.font.family
              font.pixelSize: Style.font.subtitle
              font.bold: true
            }
            Text {
              textFormat: Text.PlainText
              anchors.right: parent.right
              anchors.verticalCenter: parent.verticalCenter
              text: Qt.formatDate(new Date(), "dddd, d MMMM")
              color: host.fg
              opacity: 0.55
              font.family: Style.font.family
              font.pixelSize: Style.font.bodySmall
            }
          }

          Tabs {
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

          // Headline figures
          Card {
            visible: host.ready
            Row {
              width: parent.width
              spacing: Style.space(12)
              StatBlock {
                width: (parent.width - Style.space(24)) * 0.42
                large: true
                value: host.current ? host.fmt(host.current.total) : ""
                label: host.tab === "today" ? strings.t("screenTimeToday")
                  : host.tab === "week" ? strings.t("screenTimeWeek") : strings.t("screenTimeMonth")
                trend: host.current ? host.trendText(host.current.total, host.current.previous,
                  host.tab === "today" ? "vsYesterday" : host.tab === "week" ? "vsLastWeek" : "vsLastMonth") : ""
                trendDirection: host.current ? host.trendDirection(host.current.total, host.current.previous) : 0
              }
              StatBlock {
                width: (parent.width - Style.space(24)) * 0.29
                value: !host.current ? ""
                  : host.tab === "today"
                    ? (host.peakHour(host.current.hours) >= 0 ? host.hourLabel(host.peakHour(host.current.hours)) : "–")
                    : host.fmt(host.current.average)
                label: host.tab === "today" ? strings.t("peakHour") : strings.t("dailyAverage")
              }
              StatBlock {
                width: (parent.width - Style.space(24)) * 0.29
                value: host.current && host.current.apps.length ? host.current.apps[0].name : "–"
                label: strings.t("topApp")
              }
            }
          }

          // Pickups and the longest stretch without a break
          Card {
            visible: host.ready && !!host.current && host.current.total > 0
            Row {
              width: parent.width
              spacing: Style.space(12)
              StatBlock {
                width: (parent.width - Style.space(24)) / 3
                value: host.current ? Commons.I18n.formatNumber(host.tab === "today"
                  ? host.current.pickups : host.current.pickupsAverage) : ""
                label: host.tab === "today" ? strings.t("pickups") : strings.t("pickupsADay")
              }
              StatBlock {
                width: (parent.width - Style.space(24)) / 3
                value: host.current ? host.fmt(host.current.longest) : ""
                label: strings.t("longestStretch")
              }
              StatBlock {
                width: (parent.width - Style.space(24)) / 3
                visible: host.tab === "today"
                value: host.current && host.current.session > 0 ? host.fmt(host.current.session) : "–"
                label: strings.t("currentStretch")
              }
            }
          }

          // Chart
          Card {
            visible: host.ready
            CardHeader {
              title: host.tab === "today" ? strings.t("byHour") : strings.t("byDay")
              detail: chart.hoveredIndex >= 0 ? host.chartDetail(chart.hoveredIndex)
                : host.tab === "today" ? "" : strings.t("averageLine").arg(host.fmt(host.current ? host.current.average : 0))
            }
            BarChart {
              id: chart
              values: host.chartValues
              labels: host.chartLabels
              highlightIndex: host.chartHighlight
              futureFrom: host.tab === "today" ? (host.current ? host.current.currentHour + 1 : -1) : host.chartHighlight + 1
              average: host.tab === "today" || !host.current ? -1 : host.current.average
              barColor: host.palette[0]
            }
          }

          // Apps
          Card {
            visible: host.ready && !!host.current && host.current.apps.length > 0
            CardHeader {
              title: strings.t("apps")
              detail: host.current ? strings.tn("appCount", host.current.apps.length).arg(host.current.apps.length) : ""
            }
            ShareList {
              items: host.current ? host.current.apps : []
              palette: host.palette
              formatTime: host.fmt
              otherLabel: strings.t("other")
              limitsEditable: host.tab === "today"
              formatLimit: host.fmtLimit
              limitFor: function(name) { return host.limitFor("app", name) }
              onLimitClicked: function(name, backwards) { host.cycleLimit("app", name, backwards) }
              onLimitCleared: function(name) { host.clearLimit("app", name) }
            }
          }

          // Websites
          Card {
            visible: host.ready && !!host.current && host.current.sites.length > 0
            CardHeader {
              title: strings.t("websites")
              detail: strings.t("inBrowsers")
            }
            ShareList {
              items: host.current ? host.current.sites : []
              palette: host.palette.slice(3).concat(host.palette.slice(0, 3))
              formatTime: host.fmt
              otherLabel: strings.t("other")
              limitsEditable: host.tab === "today"
              formatLimit: host.fmtLimit
              limitFor: function(name) { return host.limitFor("site", name) }
              onLimitClicked: function(name, backwards) { host.cycleLimit("site", name, backwards) }
              onLimitCleared: function(name) { host.clearLimit("site", name) }
            }
          }

          Text {
            visible: host.ready && host.tab === "today" && !!host.current && host.current.total > 0
            width: parent.width
            textFormat: Text.PlainText
            wrapMode: Text.WordWrap
            horizontalAlignment: Text.AlignHCenter
            text: host.limits.length ? strings.tn("limitsSet", host.limits.length).arg(host.limits.length) + " · " + strings.t("limitHelpShort")
                                     : strings.t("limitHelp")
            color: host.fg
            opacity: 0.55
            font.family: Style.font.family
            font.pixelSize: Style.font.caption
          }

          Toggle {
            visible: host.ready && host.tab === "today"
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
            visible: host.ready && host.tab === "week"
            width: parent.width
            label: strings.t("weeklyReport")
            description: strings.t("weeklyReportHelp")
            checked: host.weeklyReport
            foreground: host.fg
            titleSize: Style.font.bodySmall
            onClicked: if (host.service) host.service.setWeeklyReport(!host.weeklyReport)
          }

          Text {
            visible: host.ready && !!host.current && host.current.total === 0
            width: parent.width
            textFormat: Text.PlainText
            horizontalAlignment: Text.AlignHCenter
            text: strings.t("noData")
            color: host.fg
            opacity: 0.6
            font.family: Style.font.family
            font.pixelSize: Style.font.bodySmall
          }

          Text {
            width: parent.width
            textFormat: Text.PlainText
            wrapMode: Text.WordWrap
            horizontalAlignment: Text.AlignHCenter
            text: strings.t("privacy")
            color: host.fg
            opacity: 0.4
            font.family: Style.font.family
            font.pixelSize: Style.font.caption
          }
        }
    }
  }
}
