// The choice of screens after Meta+P and when a second screen is plugged in, in the place of KDE's (kscreen/osd/osd.cpp calls it).
// KDE's program shows a window of its own around this file, a plain one without glass. It stays empty here, one point in size, and only says when and on which screen.
import QtQuick
import QtQuick.Layouts
import org.kde.config as KConfig
import org.kde.kcmutils as KCMUtils
import org.kde.kirigami as Kirigami
import org.kde.layershell as Shell
import org.kde.plasma.core as PlasmaCore
import org.tgos.look
import org.tgos.screens

Item {
    id: root
    property var actions: []             // label, iconName and action of each choice, from kscreen/common/osdaction.cpp
    signal clicked(int actionId)
    readonly property int unchanged: 0   // OsdAction.NoAction
    readonly property bool shown: Window.window?.visible ?? false
    readonly property real letters: Math.max(1, Kirigami.Theme.defaultFont.pointSize / 10)

    implicitWidth: 1
    implicitHeight: 1
    focus: true
    // either of the two windows can have the keyboard
    Keys.onPressed: event => event.accepted = board.pressed(event)

    // Meta+P once more
    function moveRight(): void { board.step(1, true) }

    onShownChanged: if (shown) { board.begin() }
    Component.onCompleted: if (shown) { board.begin() }

    // the screen that KDE's program chose: the laptop's own before all others, so that a projector that shows nothing can be left again
    Connections {
        target: root.Window.window
        function onScreenChanged(screen: QtObject): void { panel.Shell.Window.screen = screen }
    }

    PlasmaCore.Window {
        id: panel
        visible: root.shown
        width: board.implicitWidth + leftPadding + rightPadding
        height: board.implicitHeight + topPadding + bottomPadding
        Shell.Window.scope: "on-screen-display"
        Shell.Window.layer: Shell.Window.LayerOverlay
        Shell.Window.anchors: Shell.Window.AnchorNone
        Shell.Window.keyboardInteractivity: Shell.Window.KeyboardInteractivityExclusive

        mainItem: FocusScope {
            id: board
            readonly property var every: list.every.concat(settings)
            readonly property var lines: every.filter(line => line.visible && line.enabled)
            property int at: -1

            implicitWidth: Math.min(Math.max(Math.round(340 * root.letters), ...every.map(line => line.contentItem.implicitWidth + 36)), Screen.width - 48)
            implicitHeight: all.implicitHeight + 16
            focus: true
            LayoutMirroring.enabled: Application.layoutDirection === Qt.RightToLeft
            LayoutMirroring.childrenInherit: true
            Accessible.role: Accessible.Dialog
            Accessible.name: title.text
            Keys.onPressed: event => event.accepted = pressed(event)

            // Where the screens stand beside each other now, Enter changes nothing. Else no line is marked: a key that was meant for something else must not turn a screen off
            function begin(): void {
                fresh.restart();
                const screens = Array.from(Application.screens), own = screens.find(one => /^(eDP|LVDS|DSI)/.test(one.name)), other = screens.find(one => one !== own);
                const sign = screens.length !== 2 || !own ? "" : other.virtualX < own.virtualX ? "osd-sbs-left" : other.virtualX > own.virtualX ? "osd-sbs-sright" : "";
                const place = sign === "" ? -1 : list.choices.findIndex(one => one.iconName === sign);
                if (place >= 0) { choose(place) } else { at = -1; all.forceActiveFocus() }
            }
            function choose(place: int): void {
                at = place;
                lines[at]?.forceActiveFocus(Qt.TabFocusReason);
            }
            // from the last line back to the first, but not while a key is held
            function step(by: int, around: bool): void {
                if (at < 0) { choose(by > 0 ? 0 : lines.length - 1); return }
                const next = at + by;
                if (around || (next >= 0 && next < lines.length)) { choose((next + lines.length) % lines.length) }
            }
            // It opens by itself too, over a game. The arrow keys that belong to the game move nothing at first, and a space bar right behind one of them doesn't switch a screen off
            Timer { id: fresh; interval: 500 }
            Timer { id: resting; interval: 500 }
            function pressed(event): bool {
                if ([Qt.Key_Down, Qt.Key_Up, Qt.Key_Left, Qt.Key_Right, Qt.Key_Tab, Qt.Key_Backtab].includes(event.key)) {
                    if (fresh.running) { return true }
                    resting.restart();
                }
                if (event.key === Qt.Key_Space && resting.running) { return true }
                switch (event.key) {
                case Qt.Key_Down: case Qt.Key_Right: case Qt.Key_Tab: step(1, !event.isAutoRepeat); return true;
                case Qt.Key_Up: case Qt.Key_Left: case Qt.Key_Backtab: step(-1, !event.isAutoRepeat); return true;
                case Qt.Key_Return: case Qt.Key_Enter: case Qt.Key_Space: if (!event.isAutoRepeat) { lines[at]?.click() } return true;
                case Qt.Key_Escape: root.clicked(root.unchanged); return true;
                }
                return false;
            }

            ColumnLayout {
                id: all
                anchors { fill: parent; margins: 8 }
                spacing: 2

                RowLayout {
                    Layout.fillWidth: true
                    Layout.preferredHeight: 36
                    Layout.leftMargin: 10
                    spacing: 6
                    Title { id: title; Layout.fillWidth: true; text: i18nd("plasma_applet_org.kde.kscreen", "Screen Layout"); horizontalAlignment: Text.AlignLeft }
                    Push { iconName: "window-close-symbolic"; iconSize: 16; text: i18nd("kscreen_common", "Leave unchanged"); focusPolicy: Qt.NoFocus; onClicked: root.clicked(root.unchanged) }
                }
                Layouts {
                    id: list
                    Layout.fillWidth: true
                    actions: root.actions
                    screens: Math.max(2, Application.screens.length)        // with one lit there is a second one that is not
                    marked: board.lines[board.at] ?? null
                    still: resting.running
                    onReached: line => board.at = board.lines.indexOf(line)
                    onChosen: action => root.clicked(action)
                }
                Rectangle { Layout.fillWidth: true; Layout.margins: 6; Layout.leftMargin: 10; Layout.rightMargin: 10; implicitHeight: 1; color: Kirigami.Theme.textColor; opacity: 0.1; visible: settings.visible }
                Line {
                    id: settings
                    Layout.fillWidth: true
                    visible: KConfig.KAuthorized.authorizeControlModule("kcm_kscreen")
                    iconName: "configure"
                    text: i18nd("plasma_applet_org.kde.kscreen", "Configure Display Settings…")
                    open: board.lines[board.at] === this
                    onActiveFocusChanged: if (activeFocus) { board.at = board.lines.indexOf(this) }
                    onClicked: { KCMUtils.KCMLauncher.openSystemSettings("kcm_kscreen"); root.clicked(root.unchanged) }
                }
            }
        }
    }
}
