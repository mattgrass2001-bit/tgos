// The notices. KDE's service keeps them, and KDE's program behind this item says when each comes and where it stands; how one looks is in org.tgos.notices.
// The item itself is a bell in the tray, for a bar without our clock: that one shows the same list above its calendar, and then there is no bell here.
// The folder has the name of KDE's item and stands before it. KDE's program still belongs to it, under a second name (X-Plasma-RootPath): a version without the look
// has neither the folder nor the name, and KDE's own notices again.
import QtQuick
import QtQuick.Layouts
import org.kde.config as Config
import org.kde.kcmutils as Settings
import org.kde.kirigami as Kirigami
import org.kde.plasma.core as PlasmaCore
import org.kde.plasma.plasmoid
import org.tgos.look
import org.tgos.notices
import plasma.applet.org.kde.plasma.notifications as Kde

PlasmoidItem {
    id: root

    readonly property bool needed: Store.unread > 0 || Store.running > 0 || Store.quiet

    Plasmoid.icon: Store.quiet || !Store.works ? "notifications-disabled-symbolic" : Store.unread > 0 ? "notification-active-symbolic" : "notification-inactive-symbolic"
    Plasmoid.status: Store.clocks.length > 0 ? PlasmaCore.Types.HiddenStatus : needed ? PlasmaCore.Types.ActiveStatus : PlasmaCore.Types.PassiveStatus
    preferredRepresentation: compactRepresentation
    toolTipSubText: Store.unread > 0 ? i18ndp("plasma_applet_org.kde.plasma.notifications", "%1 unread notification", "%1 unread notifications", Store.unread) : i18nd("plasma_applet_org.kde.plasma.notifications", "No unread notifications")
    onExpandedChanged: if (expanded) { Store.look(root) } else { Store.seen(root) }

    PlasmaCore.Action {
        id: configure
        text: i18nd("plasma_applet_org.kde.plasma.notifications", "&Configure Event Notifications and Actions…")
        icon.name: "configure"
        visible: Config.KAuthorized.authorizeControlModule("kcm_notifications")
        onTriggered: Settings.KCMLauncher.openSystemSettings("kcm_notifications")
    }

    Plasmoid.contextualActions: [ PlasmaCore.Action {
        text: i18nd("plasma_applet_org.kde.plasma.notifications", "Clear All Notifications")
        icon.name: "edit-clear-history-symbolic"
        visible: Store.list.expiredNotificationsCount > 0
        onTriggered: Store.clear()
    } ]

    fullRepresentation: FocusScope {
        id: panel
        readonly property int room: Screen.height > 0 ? Screen.height - 90 : 600
        Layout.preferredWidth: Math.round(340 * Fonts.grow)
        Layout.minimumWidth: Layout.preferredWidth
        Layout.maximumWidth: Layout.preferredWidth
        Layout.preferredHeight: list.implicitHeight + 16
        Layout.minimumHeight: Layout.preferredHeight
        Layout.maximumHeight: Layout.preferredHeight
        List {
            id: list
            anchors { fill: parent; margins: 8 }
            focus: true
            open: root.expanded
            headless: (Plasmoid.containmentDisplayHints & PlasmaCore.Types.ContainmentDrawsPlasmoidHeading) !== 0
            room: panel.room - (headless ? 60 : 16)
            onDone: root.expanded = false
        }
    }

    // KDE's shortcut "Clear notification history" asks for this by name
    function clearNotificationHistoryAndShowOsd(): void {
        if (Store.kept > 0) {
            Store.clear();
            Kde.Globals.shortcuts.showNotificationsHistoryCleaned();
        }
    }

    Connections {
        target: Kde.Globals.popupNotificationsModel
        // somebody pressed "you missed three notices"
        function onShowNotificationsRequested() {
            if (root !== Kde.Globals.plasmoidItem) {
                return;                  // of several bells one answers
            }
            const on = Kde.Globals.screenRect;
            if (Store.clocks.length > 0) { Store.show(Qt.point(on.x + on.width / 2, on.y + on.height / 2)) } else { root.expanded = true }
        }
    }
    Connections {
        target: Store
        function onLooked() { Kde.Globals.popupNotificationsModel.hideInhibitionSummary() }
    }

    Component.onCompleted: {
        Plasmoid.setInternalAction("configure", configure);
        Store.deal(Kde.Globals, Qt.resolvedUrl("Popup.qml"));
        Kde.Globals.adopt(root);
    }
    Component.onDestruction: Kde.Globals.forget(root)
}
