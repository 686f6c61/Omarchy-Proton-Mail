import QtQuick
import Quickshell
import Quickshell.Hyprland
import Quickshell.Io
import qs.Commons
import qs.Commons as Commons
import qs.Ui
import "Model.js" as Model

// Proton Mail unread count in the bar, with a panel for recent messages.
//
// The count comes from the titles of open windows ("(3) Inbox | ... | Proton
// Mail"), which the compositor already reports to the shell: nothing is
// polled and no process runs while the widget is idle.
//
// The message list is optional and off by default. When it is on, Proton
// Mail is opened through bin/omarchy-protonmail-broker, which talks to its
// own browser window over inherited pipes (no debug port) and serves
// truncated sender/subject/time rows to bin/omarchy-protonmail-recent. That
// client runs only when the panel opens or the count changes.
Panel {
  id: root
  moduleName: "io.github.686f6c61.proton-mail"
  ipcTarget: "io.github.686f6c61.proton-mail"

  readonly property color foreground: bar ? bar.foreground : Commons.Color.foreground
  readonly property color hoverFill: Style.hoverFillFor(foreground, Commons.Color.accent)
  readonly property color selectedFill: Style.selectedFillFor(foreground, Commons.Color.accent)
  readonly property string fontFamily: bar ? bar.fontFamily : Style.font.family
  readonly property bool vertical: bar ? bar.vertical === true : false

  // Settings (omarchy bar set io.github.686f6c61.proton-mail <key> <value>).
  readonly property bool notifyEnabled: Model.settingBool(root.setting("notify", true), true)
  readonly property bool showMessages: Model.settingBool(root.setting("showMessages", false), false)
  readonly property int recentCount: Model.settingInt(root.setting("recentCount", 5), 5, 1, Model.MAX_MESSAGES)
  readonly property string nickname: Model.text(root.setting("nickname", "")).trim().slice(0, 60)
  readonly property string browser: Model.settingBrowser(root.setting("browser", "default"))
  readonly property bool focusOnLinkOpen: Model.settingBool(root.setting("focusOnLinkOpen", false), false)

  readonly property string launchScript: Model.localPath(Qt.resolvedUrl("bin/omarchy-protonmail-focus-or-launch"))
  readonly property string recentScript: Model.localPath(Qt.resolvedUrl("bin/omarchy-protonmail-recent"))
  readonly property var launchCommand: {
    var cmd = [root.launchScript]
    if (root.showMessages) cmd.push("--messages")
    if (root.browser !== "default") cmd.push("--browser", root.browser)
    if (root.focusOnLinkOpen) cmd.push("--focus-on-link-open")
    return cmd
  }

  // Every open window, reduced to what the count needs. Reading the titles
  // here is what makes the binding follow them.
  readonly property var mailState: {
    var toplevels = Hyprland.toplevels.values
    var windows = []
    for (var i = 0; i < toplevels.length; i++) {
      var handle = toplevels[i].wayland
      windows.push({
        appId: handle ? handle.appId : "",
        title: toplevels[i].title || (handle ? handle.title : "")
      })
    }
    return Model.scan(windows)
  }
  property int unread: mailState.unread
  property bool mailOpen: mailState.open

  // The count the user has last been told about; -1 while Proton Mail is
  // closed, so opening it with mail already waiting is never announced.
  property int announced: -1

  // Recent messages, from the broker.
  property bool brokerOpen: false
  property bool loggedIn: false
  property var messages: []

  // Keyboard cursor over the panel rows: messages, the open row, the toggles.
  property int cursor: -1
  readonly property int messageRows: root.showMessages ? root.messages.length : 0
  readonly property int rowCount: messageRows + 3

  Commons.Translations {
    id: strings
    directory: Qt.resolvedUrl("i18n")
  }

  function unreadText(count) {
    return strings.tn("unread", count).arg(Commons.I18n.formatNumber(count))
  }

  readonly property string statusText: !root.mailOpen
    ? strings.t("status.closed")
    : (root.unread > 0
      ? root.unreadText(root.unread)
      : (root.nickname !== "" ? root.nickname : strings.t("status.caughtUp")))

  // What to say under the header when the list is on but empty.
  readonly property string listHint: {
    if (!root.showMessages || !root.mailOpen || root.messages.length > 0) return ""
    if (!root.brokerOpen) return strings.t("messages.reopen")
    if (!root.loggedIn) return strings.t("messages.signIn")
    return strings.t("messages.none")
  }

  function focusMail() {
    Quickshell.execDetached(root.launchCommand)
  }

  function refreshRecent() {
    if (!root.showMessages || !root.mailOpen) {
      root.brokerOpen = false
      root.loggedIn = false
      root.messages = []
      return
    }
    if (!recentProc.running) recentProc.running = true
  }

  function applyRecent(raw) {
    var reply = Model.parseRecent(raw, root.recentCount)
    root.brokerOpen = reply.open
    root.loggedIn = reply.loggedIn
    root.messages = reply.messages
  }

  // Runs once the titles have been quiet for a moment: a page that is still
  // loading goes through several titles, and only the last one counts.
  function settle() {
    if (!root.mailOpen) {
      root.announced = -1
      root.refreshRecent()
      return
    }
    if (root.notifyEnabled && root.announced >= 0 && root.unread > root.announced) {
      Quickshell.execDetached(["omarchy-notification-send",
        "-g", "󰇮", "-r", "4242",
        "Proton Mail",
        root.unreadText(root.unread),
        "--exec"].concat(root.launchCommand))
    }
    root.announced = root.unread
    if (root.opened) root.refreshRecent()
  }

  // Persist a setting the way the built-in panels do: update the local copy
  // so the panel redraws on the click, then have the shell write shell.json.
  function persistSetting(key, value) {
    var entry = { id: root.moduleName }
    for (var existing in root.settings) if (existing !== "id") entry[existing] = root.settings[existing]
    entry[key] = value
    root.settings = entry
    if (root.bar && root.bar.shell && typeof root.bar.shell.updateEntryInline === "function")
      root.bar.shell.updateEntryInline(root.moduleName, entry)
  }

  function moveCursor(dy) {
    if (root.cursor < 0) {
      root.cursor = dy < 0 ? root.rowCount - 1 : 0
      return
    }
    root.cursor = Math.max(0, Math.min(root.rowCount - 1, root.cursor + dy))
  }

  function activateCursor() {
    if (root.cursor < 0) return
    var index = root.cursor - root.messageRows
    if (index === 1) {
      root.persistSetting("notify", !root.notifyEnabled)
    } else if (index === 2) {
      root.persistSetting("showMessages", !root.showMessages)
    } else {
      root.focusMail()
      root.close()
    }
  }

  implicitWidth: button.implicitWidth
  implicitHeight: button.implicitHeight

  onUnreadChanged: settleTimer.restart()
  onMailOpenChanged: settleTimer.restart()
  onShowMessagesChanged: if (root.opened) root.refreshRecent()
  onRecentCountChanged: if (root.opened) root.refreshRecent()
  onMessageRowsChanged: root.cursor = Math.min(root.cursor, root.rowCount - 1)
  onOpenedChanged: if (root.opened) {
    root.cursor = -1
    root.refreshRecent()
  }
  Component.onCompleted: settleTimer.restart()

  // One shot after a change; never repeats, so an idle widget has no timer.
  Timer {
    id: settleTimer
    interval: 1500
    repeat: false
    onTriggered: root.settle()
  }

  Process {
    id: recentProc
    command: [root.recentScript, "--limit", String(root.recentCount)]
    stdout: StdioCollector {
      waitForEnd: true
      onStreamFinished: root.applyRecent(Model.text(text).trim())
    }
  }

  WidgetButton {
    id: button
    anchors.fill: parent
    bar: root.bar
    // A vertical bar has no room for the number beside the glyph; the
    // highlighted glyph and the tooltip carry the count there.
    text: root.unread > 0
      ? (root.vertical
        ? "󰇮"
        : "󰇮 " + (root.unread > 99 ? Commons.I18n.formatNumber(99) + "+" : Commons.I18n.formatNumber(root.unread)))
      : "󰇯"
    fontSize: Style.font.caption
    active: root.unread > 0
    dimmed: !root.mailOpen
    tooltipText: !root.mailOpen
      ? strings.t("status.closed")
      : (root.unread > 0 ? root.unreadText(root.unread) : strings.t("tooltip.caughtUp"))
    onPressed: function(mouseButton) {
      if (mouseButton === Qt.MiddleButton) root.focusMail()
      else root.toggle()
    }
  }

  component PlainText: Text {
    textFormat: Text.PlainText
    color: root.foreground
    font.family: root.fontFamily
    font.pixelSize: Style.font.body
    elide: Text.ElideRight
  }

  // A row the pointer or the keyboard cursor can pick.
  component PanelRow: Rectangle {
    id: row
    property bool selected: false
    signal picked()

    radius: Style.cornerRadius
    color: row.selected ? root.selectedFill : (rowMouse.containsMouse ? root.hoverFill : "transparent")

    MouseArea {
      id: rowMouse
      anchors.fill: parent
      hoverEnabled: true
      cursorShape: Qt.PointingHandCursor
      onClicked: row.picked()
    }
  }

  // A setting: label and optional description, with a bare switch at the
  // end. The row owns the click, as the built-in panels do.
  component SwitchRow: PanelRow {
    id: switchRow
    property string label: ""
    property string description: ""
    property bool checked: false

    height: switchColumn.implicitHeight + Style.space(12)

    Column {
      id: switchColumn
      anchors.left: parent.left
      anchors.right: rowSwitch.left
      anchors.leftMargin: Style.space(12)
      anchors.rightMargin: Style.space(12)
      anchors.verticalCenter: parent.verticalCenter
      spacing: Style.space(2)

      PlainText {
        width: parent.width
        text: switchRow.label
      }

      PlainText {
        visible: text !== ""
        width: parent.width
        text: switchRow.description
        font.pixelSize: Style.font.bodySmall
        opacity: 0.6
        wrapMode: Text.WordWrap
        elide: Text.ElideNone
      }
    }

    ToggleSwitch {
      id: rowSwitch
      anchors.right: parent.right
      anchors.rightMargin: Style.space(12)
      anchors.verticalCenter: parent.verticalCenter
      trackHeight: Math.round(Style.font.body * 1.2)
      interactive: false
      checked: switchRow.checked
      foreground: root.foreground
    }
  }

  KeyboardPanel {
    id: panel
    anchorItem: button
    owner: root
    bar: root.bar
    open: root.opened
    focusTarget: panel.loadedContent
    contentWidth: panel.fittedContentWidth(Style.space(380))
    contentHeight: panel.fittedContentHeight(panel.loadedContentHeight, Style.space(560))

    content: PanelKeyCatcher {
      implicitHeight: column.implicitHeight
      anchors.fill: parent
      onMoveRequested: function(dx, dy) { if (dy !== 0) root.moveCursor(dy) }
      onActivateRequested: root.activateCursor()
      onCloseRequested: root.close()
      onTabRequested: function(direction) { root.switchPanel(direction) }

      Flickable {
        anchors.fill: parent
        contentWidth: width
        contentHeight: column.implicitHeight
        clip: true
        boundsBehavior: Flickable.StopAtBounds
        interactive: contentHeight > height

        Column {
          id: column
          width: parent.width
          spacing: Style.space(2)

          Item {
            width: column.width
            height: Math.max(headerIcon.height, headerText.implicitHeight) + Style.space(16)

            Image {
              id: headerIcon
              anchors.left: parent.left
              anchors.leftMargin: Style.space(12)
              anchors.verticalCenter: parent.verticalCenter
              width: Style.font.subtitle
              height: Style.font.subtitle
              source: Qt.resolvedUrl("assets/proton-mail.svg")
              sourceSize.width: width * 2
              sourceSize.height: height * 2
            }

            PlainText {
              id: headerText
              anchors.left: headerIcon.right
              anchors.right: parent.right
              anchors.leftMargin: Style.space(8)
              anchors.rightMargin: Style.space(12)
              anchors.verticalCenter: parent.verticalCenter
              text: root.statusText
              opacity: 0.6
              font.pixelSize: Style.font.bodySmall
            }
          }

          Repeater {
            model: root.showMessages ? root.messages : []

            PanelRow {
              id: messageRow
              required property var modelData
              required property int index

              width: column.width
              height: messageColumn.implicitHeight + Style.space(12)
              selected: root.cursor === messageRow.index
              onPicked: {
                root.focusMail()
                root.close()
              }

              Column {
                id: messageColumn
                anchors.left: parent.left
                anchors.right: parent.right
                anchors.leftMargin: Style.space(12)
                anchors.rightMargin: Style.space(12)
                anchors.verticalCenter: parent.verticalCenter
                spacing: Style.space(2)

                Item {
                  width: parent.width
                  height: senderText.implicitHeight

                  // Mailbox content is written by the sender: it is only
                  // ever drawn as plain text.
                  PlainText {
                    id: senderText
                    anchors.left: parent.left
                    anchors.right: timeText.left
                    anchors.rightMargin: Style.space(8)
                    text: messageRow.modelData.sender || strings.t("message.unknownSender")
                    font.bold: messageRow.modelData.unread
                    opacity: messageRow.modelData.unread ? 1 : 0.75
                  }

                  PlainText {
                    id: timeText
                    anchors.right: parent.right
                    text: messageRow.modelData.time
                    font.pixelSize: Style.font.bodySmall
                    opacity: 0.6
                    elide: Text.ElideNone
                  }
                }

                PlainText {
                  width: parent.width
                  text: messageRow.modelData.subject || strings.t("message.noSubject")
                  font.pixelSize: Style.font.bodySmall
                  opacity: messageRow.modelData.unread ? 0.9 : 0.6
                }
              }
            }
          }

          PlainText {
            visible: text !== ""
            width: column.width
            leftPadding: Style.space(12)
            rightPadding: Style.space(12)
            bottomPadding: Style.space(6)
            text: root.listHint
            opacity: 0.6
            wrapMode: Text.WordWrap
            elide: Text.ElideNone
          }

          PanelRow {
            width: column.width
            height: openText.implicitHeight + Style.space(12)
            selected: root.cursor === root.messageRows
            onPicked: {
              root.focusMail()
              root.close()
            }

            PlainText {
              id: openText
              anchors.left: parent.left
              anchors.right: parent.right
              anchors.leftMargin: Style.space(12)
              anchors.rightMargin: Style.space(12)
              anchors.verticalCenter: parent.verticalCenter
              text: root.mailOpen ? strings.t("action.show") : strings.t("action.open")
            }
          }

          Item {
            width: 1
            height: Style.space(6)
          }

          SwitchRow {
            width: column.width
            label: strings.t("setting.notify")
            checked: root.notifyEnabled
            selected: root.cursor === root.messageRows + 1
            onPicked: root.persistSetting("notify", !root.notifyEnabled)
          }

          SwitchRow {
            width: column.width
            label: strings.t("setting.messages")
            description: strings.t("setting.messages.description")
            checked: root.showMessages
            selected: root.cursor === root.messageRows + 2
            onPicked: root.persistSetting("showMessages", !root.showMessages)
          }

          Item {
            width: 1
            height: Style.space(6)
          }
        }
      }
    }
  }
}
