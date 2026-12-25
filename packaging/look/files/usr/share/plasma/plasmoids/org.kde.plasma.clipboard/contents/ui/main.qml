// The clipboard's sign in the tray. It stands behind the arrow until somebody says "always shown": what was copied last is no news, and Meta+V shows the same list.
// The folder has the name of KDE's item and stands before it; KDE's service keeps the list, and a version without the look has KDE's item again.
import QtQuick
import QtQuick.Layouts
import org.kde.kirigami as Kirigami
import org.kde.plasma.core as PlasmaCore
import org.kde.plasma.plasmoid
import org.kde.plasma.private.clipboard as Kde
import org.tgos.clipboard
import org.tgos.look

PlasmoidItem {
    id: root

    readonly property bool titled: (Plasmoid.containmentDisplayHints & PlasmaCore.Types.ContainmentDrawsPlasmoidHeading) === 0
    readonly property bool empty: history.sourceCount === 0
    readonly property Board board: (fullRepresentationItem as Full)?.board ?? null

    readonly property bool paged: expanded && board !== null && board.page !== "list"

    Plasmoid.icon: "klipper-symbolic"
    Plasmoid.title: paged ? board.title : name
    readonly property string name: i18nd("kwin", "Clipboard")
    Plasmoid.status: PlasmaCore.Types.PassiveStatus
    switchWidth: Kirigami.Units.gridUnit * 12
    switchHeight: Kirigami.Units.gridUnit * 12
    toolTipMainText: name
    toolTipSubText: empty ? i18nd("plasma_applet_org.kde.plasma.clipboard", "Clipboard is empty")
                    : history.sourceModel.hasPassword ? Say.it(i18ndc("plasma_applet_org.kde.plasma.clipboard", "@info", "The clipboard currently holds sensitive data")) : history.currentText.slice(0, 200).trim()
    toolTipTextFormat: Text.PlainText

    // what the tray shows in its title line: the way back from a page, and what can be done
    readonly property var backAction: Kirigami.Action { enabled: root.paged; onTriggered: root.board.go("list") }
    Plasmoid.contextualActions: [
        PlasmaCore.Action {
            text: Say.it(i18nd("klipper", "Starred Only"))
            icon.name: "starred-symbolic"
            priority: PlasmaCore.Action.HighPriority
            checkable: true
            checked: root.board?.history.starredOnly ?? false
            visible: root.expanded && !root.titled && !root.paged && history.starredCount > 0
            onTriggered: root.board.history.starredOnly = !root.board.history.starredOnly
        },
        PlasmaCore.Action {
            text: i18nd("plasma_applet_org.kde.plasma.clipboard", "Clear History")
            icon.name: "edit-clear-history"
            priority: PlasmaCore.Action.HighPriority
            visible: !root.paged && history.sourceCount > 0
            enabled: history.sourceCount > history.starredCount
            onTriggered: if (root.board) { root.board.clear() } else { history.clearHistory() }
        },
        PlasmaCore.Action {
            text: i18ndc("plasma_applet_org.kde.plasma.notifications", "@action:inmenu", "Copy")
            icon.name: "edit-copy-symbolic"
            priority: PlasmaCore.Action.HighPriority
            visible: !root.titled && root.paged && root.board.page === "code"
            enabled: root.board?.codeWorks ?? false
            onTriggered: root.board.copyCode()
        }
    ]
    PlasmaCore.Action {
        id: configure
        text: i18nd("plasma_applet_org.kde.plasma.clipboard", "Configure Clipboard…")
        icon.name: "configure"
        onTriggered: service.configure()
    }
    Component.onCompleted: Plasmoid.setInternalAction("configure", configure)

    Kde.KlipperInterface { id: service }
    Kde.HistoryModel { id: history }

    component Full: FocusScope {
        readonly property alias board: list
        Layout.preferredWidth: list.implicitWidth + 16
        Layout.minimumWidth: Layout.preferredWidth
        Layout.maximumWidth: Layout.preferredWidth
        Layout.preferredHeight: list.implicitHeight + (root.titled ? 16 : 12)
        Layout.minimumHeight: Layout.preferredHeight
        Layout.maximumHeight: Layout.preferredHeight
        focus: true

        Kde.HistoryModel { id: own }
        Board {
            id: list
            anchors { fill: parent; margins: 8; topMargin: root.titled ? 8 : 4 }
            focus: true
            history: own
            titled: root.titled
            tall: Screen.height > 0 ? Screen.height : 1080
            open: root.expanded
            onDone: if (root.hideOnWindowDeactivate) { root.expanded = false }
        }
        Connections { target: root; function onExpandedChanged() { if (root.expanded) { list.appear() } } }
        Component.onCompleted: if (root.expanded) { list.appear() }
    }
    fullRepresentation: Full {}
}
