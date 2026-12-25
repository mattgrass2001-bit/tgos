// Restart, shut down and sign out: what is about to happen, one button to stop it, and one to have it now. For Ctrl+Alt+Del it is a list of everything
import QtQuick
import org.kde.kirigami as Kirigami
import org.kde.plasma.private.sessions as Sessions
import org.tgos.look

FocusScope {
    id: page
    // these are Logout.qml's, which stands around this page
    signal logoutRequested()
    signal haltRequested()
    signal haltUpdateRequested()
    signal suspendRequested(int method)
    signal rebootRequested()
    signal rebootUpdateRequested()
    signal cancelRequested()
    signal lockScreenRequested()

    readonly property string domain: "plasma_shell_org.kde.plasma.desktop"
    readonly property bool list: sdtype === ShutdownType.ShutdownTypeDefault
    readonly property bool restarts: sdtype === ShutdownType.ShutdownTypeReboot
    readonly property bool halts: sdtype === ShutdownType.ShutdownTypeHalt
    readonly property var turn: softwareUpdatePending && restarts ? rebootUpdateRequested : softwareUpdatePending && halts ? haltUpdateRequested : restarts ? rebootRequested : halts ? haltRequested : logoutRequested
    property int seconds: 30
    // Logout.qml takes KDE's page when this is not so for a second
    readonly property bool works: typeof turn === "function" && (list ? choices.count > 0 && choices.itemAt(0)?.height > 0 : now.text !== "" && now.height > 0 && cancel.text !== "")

    focus: true
    Kirigami.Theme.inherit: false
    Kirigami.Theme.colorSet: Kirigami.Theme.Complementary
    LayoutMirroring.enabled: Application.layoutDirection === Qt.RightToLeft
    LayoutMirroring.childrenInherit: true

    Timer { running: !page.list && !Shared.held; interval: 1000; repeat: true; onTriggered: if (--page.seconds <= 0) { stop(); page.turn() } }
    Shortcut { sequences: ["Escape"]; onActivated: page.cancelRequested() }
    // this page comes by keys: show where Enter would press. Only once the window has the keyboard, for before that Qt marks nothing
    Window.onActiveChanged: {
        if (Window.active && list) {
            page.forceActiveFocus();
            choices.itemAt(0)?.forceActiveFocus(Qt.TabFocusReason);
        } else if (Window.active) {
            title.Accessible.announce(title.text, Accessible.Assertive);
        }
    }
    HoverHandler { onHoveredChanged: if (hovered) { page.Window.window?.requestActivate() } }
    MouseArea { anchors.fill: parent; onClicked: page.cancelRequested() }

    // the desktop stays to be seen, dark and blurred by KWin
    Rectangle { anchors.fill: parent; color: Qt.alpha(Qt.darker(Kirigami.Theme.backgroundColor, 5), 0.72) }

    Sessions.SessionsModel { id: others; includeUnusedSessions: false; includeOwnSession: false }

    component Words: Text {
        width: parent.width
        textFormat: Text.PlainText
        color: Kirigami.Theme.textColor
        font: Kirigami.Theme.defaultFont
        horizontalAlignment: Text.AlignHCenter
        wrapMode: Text.Wrap
        renderType: Text.NativeRendering
    }

    Column {
        id: middle
        anchors.centerIn: parent
        width: Math.min(page.width - 32, Math.round(400 * Fonts.grow))
        spacing: 16

        Face {
            anchors.horizontalCenter: parent.horizontalCenter
            visible: !page.list
            sign: page.restarts ? "system-reboot-symbolic" : page.halts ? "system-shutdown-symbolic" : "system-log-out-symbolic"
        }
        Words {
            id: title
            visible: !page.list
            text: Shared.held ? Gaps.word(page.restarts ? i18nd(page.domain, "&Restart") : page.halts ? i18nd(page.domain, "&Shut Down") : i18nd(page.domain, "&Log Out"))
                : page.restarts ? softwareUpdatePending ? Gaps.it(i18ndp(page.domain, "Installing software updates and restarting in 1 second", "Installing software updates and restarting in %1 seconds", page.seconds), page.seconds)
                                                        : Gaps.it(i18ndp(page.domain, "Restarting in 1 second", "Restarting in %1 seconds", page.seconds), page.seconds)
                : page.halts ? softwareUpdatePending ? Gaps.it(i18ndp(page.domain, "Installing software updates and shutting down in 1 second", "Installing software updates and shutting down in %1 seconds", page.seconds), page.seconds)
                                                     : Gaps.it(i18ndp(page.domain, "Shutting down in 1 second", "Shutting down in %1 seconds", page.seconds), page.seconds)
                : Gaps.it(i18ndp(page.domain, "Logging out in 1 second", "Logging out in %1 seconds", page.seconds), page.seconds)
            font { family: Application.font.family; pointSize: Application.font.pointSize * 1.35; weight: Font.DemiBold; features: { "tnum": 1 } }
            Accessible.role: Accessible.AlertMessage
            Accessible.name: text
        }

        // what somebody should know before
        Words {
            visible: others.count > 0 && (page.list || page.restarts || page.halts)
            text: Gaps.it(i18ndp(page.domain, "One other user is currently logged in. If the computer is shut down or restarted, that user may lose work.",
                                      "%1 other users are currently logged in. If the computer is shut down or restarted, those users may lose work.", others.count), others.count)
            color: Kirigami.Theme.neutralTextColor
        }
        Words {
            visible: text !== "" && (page.list || page.restarts)
            text: rebootToFirmwareSetup ? isUefi ? Gaps.it(i18nd(page.domain, "When restarted, the computer will enter UEFI firmware settings.")) : Gaps.it(i18nd(page.domain, "When restarted, the computer will enter the firmware setup screen."))
                : rebootToBootLoaderMenu ? Gaps.it(i18nd(page.domain, "When restarted, the computer will enter the boot loader menu."))
                : rebootToBootLoaderEntry !== "" ? Gaps.it(i18ndc(page.domain, "%1 is a boot loader entry", "When restarted, the computer will switch to %1.", rebootToBootLoaderEntry), rebootToBootLoaderEntry) : ""
            color: Kirigami.Theme.disabledTextColor
        }

        Grid {
            id: buttons
            readonly property int count: plain.visible ? 3 : 2
            readonly property real each: Math.max(136, cancel.implicitWidth, now.implicitWidth, plain.visible ? plain.implicitWidth : 0)
            visible: !page.list
            anchors.horizontalCenter: parent.horizontalCenter
            topPadding: 16
            spacing: 8
            columns: count * (each + spacing) <= page.width - 32 ? count : 1

            // choosing with the keyboard takes longer than half a minute for some people
            component Choice: Push {
                function go(forward: bool): void { Shared.held = true; nextItemInFocusChain(forward !== LayoutMirroring.enabled).forceActiveFocus(Qt.TabFocusReason) }
                width: buttons.each
                wordless: false
                framed: true
                onVisualFocusChanged: if (visualFocus) { Shared.held = true }
                Keys.onLeftPressed: go(false)
                Keys.onRightPressed: go(true)
            }
            Choice { id: cancel; text: Gaps.word(i18nd(page.domain, "&Cancel")); onClicked: page.cancelRequested() }
            Choice {
                id: plain
                visible: softwareUpdatePending && (page.restarts || page.halts)
                text: page.restarts ? Gaps.word(i18nd(page.domain, "&Restart Now")) : Gaps.word(i18nd(page.domain, "&Shut Down Now"))
                onClicked: page.restarts ? page.rebootRequested() : page.haltRequested()
            }
            Choice {
                id: now
                focus: !page.list
                filled: true
                text: softwareUpdatePending && page.restarts ? Gaps.it(i18ndc(page.domain, "@action:button Keep short", "Install Updates and Restart"))
                    : softwareUpdatePending && page.halts ? Gaps.it(i18ndc(page.domain, "@action:button Keep short", "Install Updates and Shut Down"))
                    : Gaps.word(page.restarts ? i18nd(page.domain, "&Restart Now") : page.halts ? i18nd(page.domain, "&Shut Down Now") : i18nd(page.domain, "&Log Out Now"))
                onClicked: page.turn()
            }
        }

        Rectangle {
            visible: page.list
            anchors.horizontalCenter: parent.horizontalCenter
            width: Math.min(page.width - 32, Math.round(280 * Fonts.grow))
            height: lines.implicitHeight + 16
            radius: 16
            color: Kirigami.Theme.backgroundColor
            border { width: 1; color: Qt.alpha(Kirigami.Theme.textColor, 0.1) }
            MouseArea { anchors.fill: parent }
            Column {
                id: lines
                anchors { fill: parent; margins: 8 }
                spacing: 2
                Repeater {
                    id: choices
                    model: page.list ? [
                        { text: i18nd("libkicker", "Lock"), icon: "system-lock-screen-symbolic", here: true, go: () => page.lockScreenRequested() },
                        { text: i18ndc(page.domain, "Suspend to RAM", "Slee&p"), icon: "system-suspend-symbolic", here: spdMethods.SuspendState, go: () => page.suspendRequested(2) },
                        { text: i18nd(page.domain, "&Hibernate"), icon: "system-hibernate-symbolic", here: spdMethods.HibernateState, go: () => page.suspendRequested(4) },
                        { text: i18nd(page.domain, "&Log Out"), icon: "system-log-out-symbolic", here: canLogout, go: () => page.logoutRequested() },
                        { text: i18nd(page.domain, "&Restart"), icon: "system-reboot-symbolic", here: maysd, go: () => page.rebootRequested() },
                        { text: i18nd(page.domain, "&Shut Down"), icon: "system-shutdown-symbolic", here: maysd, go: () => page.haltRequested() },
                    ].filter(one => one.here) : []
                    Line {
                        required property var modelData
                        required property int index
                        width: lines.width
                        iconName: modelData.icon
                        text: Gaps.word(modelData.text)
                        onClicked: modelData.go()
                        Keys.onDownPressed: choices.itemAt((index + 1) % choices.count).forceActiveFocus(Qt.TabFocusReason)
                        Keys.onUpPressed: choices.itemAt((index + choices.count - 1) % choices.count).forceActiveFocus(Qt.TabFocusReason)
                    }
                }
            }
        }
    }

    opacity: 0
    Component.onCompleted: appear.start()
    NumberAnimation { id: appear; target: page; property: "opacity"; to: 1; duration: Kirigami.Units.longDuration; easing.type: Easing.OutCubic }
}
