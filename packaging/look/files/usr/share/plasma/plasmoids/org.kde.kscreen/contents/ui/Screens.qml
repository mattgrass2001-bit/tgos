// The sheet behind the sign.
import QtQuick
import QtQuick.Layouts
import org.kde.kirigami as Kirigami
import org.kde.plasma.core as PlasmaCore
import org.kde.plasma.plasmoid
import org.tgos.look
import org.tgos.screens

FocusScope {
    id: board
    required property var owner
    readonly property bool headless: (Plasmoid.containmentDisplayHints & PlasmaCore.Types.ContainmentDrawsPlasmoidHeading) !== 0        // the tray draws the title
    readonly property real letters: Math.max(1, Kirigami.Theme.defaultFont.pointSize / 10)

    Layout.preferredWidth: Math.round(340 * letters)
    Layout.minimumWidth: Layout.preferredWidth
    Layout.maximumWidth: Layout.preferredWidth
    Layout.preferredHeight: all.implicitHeight + 16
    Layout.minimumHeight: Layout.preferredHeight
    Layout.maximumHeight: Layout.preferredHeight
    focus: true

    // the arrow keys go from line to line, Escape closes
    function step(forward: bool): void {
        const from = Window.activeFocusItem ?? board, next = from.nextItemInFocusChain(forward);
        if (next && next !== from) { next.forceActiveFocus(forward ? Qt.TabFocusReason : Qt.BacktabFocusReason) }
    }
    Keys.onDownPressed: step(true)
    Keys.onUpPressed: step(false)
    Keys.onEscapePressed: board.owner.expanded = false

    component Small: Text {
        Layout.fillWidth: true
        Layout.leftMargin: 44
        Layout.rightMargin: 10
        textFormat: Text.PlainText
        color: Kirigami.Theme.disabledTextColor
        font: Fonts.small
        wrapMode: Text.Wrap
        horizontalAlignment: Text.AlignLeft
        renderType: Text.NativeRendering
    }

    ColumnLayout {
        id: all
        anchors { left: parent.left; right: parent.right; top: parent.top; margins: 8 }
        spacing: 2

        RowLayout {
            visible: !board.headless
            Layout.fillWidth: true
            Layout.preferredHeight: 36
            Layout.leftMargin: 10
            spacing: 6
            Title { Layout.fillWidth: true; text: Plasmoid.title; horizontalAlignment: Text.AlignLeft }
            Push {
                readonly property var settings: Plasmoid.internalAction("configure")
                visible: settings?.visible ?? false
                iconName: "configure"
                iconSize: 16
                text: settings?.text ?? ""
                onClicked: settings.trigger()
            }
        }
        Layouts {
            Layout.fillWidth: true
            actions: Plasmoid.availableActions
            screens: Plasmoid.connectedOutputCount
            onChosen: action => Plasmoid.applyLayoutPreset(action)
        }
        Rectangle { Layout.fillWidth: true; Layout.margins: 6; Layout.leftMargin: 10; Layout.rightMargin: 10; implicitHeight: 1; color: Kirigami.Theme.textColor; opacity: 0.1 }
        Line {
            Layout.fillWidth: true
            iconName: "view-presentation-symbolic"
            text: i18nd("plasma_applet_org.kde.kscreen", "Enable Presentation Mode")
            switches: !board.owner.asked
            busy: board.owner.asked
            on: board.owner.presenting
            Accessible.description: why.text
            onClicked: board.owner.present(!board.owner.presenting)
        }
        Small { id: why; Layout.bottomMargin: others.visible ? 0 : 8; text: i18nd("plasma_applet_org.kde.kscreen", "This will prevent your screen and computer from turning off automatically.") }
        Small {
            id: others
            readonly property var list: board.owner.others
            Layout.topMargin: 6
            Layout.bottomMargin: 8
            visible: list.length > 0
            // both words come from the programs
            text: list.length === 0 ? "" : list.length > 1
                ? i18ndcp("plasma_applet_org.kde.kscreen", "Some Application and n others enforce presentation mode", "%2 and %1 other application are enforcing presentation mode.", "%2 and %1 other applications are enforcing presentation mode.", list.length - 1, list[0].Name)
                : list[0].Reason ? i18ndc("plasma_applet_org.kde.kscreen", "Some Application enforce presentation mode: Reason provided by the app", "%1 is enforcing presentation mode: %2", list[0].Name, list[0].Reason)
                : i18ndc("plasma_applet_org.kde.kscreen", "Some Application enforce presentation mode", "%1 is enforcing presentation mode.", list[0].Name)
        }
    }
}
