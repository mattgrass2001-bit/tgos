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
    Plasmoid.status: Store.places > 0 ? PlasmaCore.Types.HiddenStatus : needed ? PlasmaCore.Types.ActiveStatus : PlasmaCore.Types.PassiveStatus
    preferredRepresentation: compactRepresentation
    toolTipSubText: Store.unread > 0 ? i18ndp("plasma_applet_org.kde.plasma.notifications", "%1 unread notification", "%1 unread notifications", Store.unread) : i18nd("plasma_applet_org.kde.plasma.notifications", "No unread notifications")
    onExpandedChanged: if (expanded) { Kde.Globals.popupNotificationsModel.hideInhibitionSummary() } else { Store.seen() }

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
        Layout.preferredWidth: Math.round(340 * Math.max(1, Kirigami.Theme.defaultFont.pointSize / 10))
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
            if (Store.places > 0) { Store.wanted() } else if (root === Kde.Globals.plasmoidItem) { root.expanded = true }
        }
    }

    Component.onCompleted: {
        Plasmoid.setInternalAction("configure", configure);
        // the cards belong to `Globals`, which outlives this item: with two bars, or after one is taken away, they stay
        if (!String(Kde.Globals.popupInstantiator.delegate?.url ?? "").endsWith("/Popup.qml")) {
            const card = Qt.createComponent("Popup.qml", Component.PreferSynchronous, Kde.Globals.popupInstantiator);
            if (card.status === Component.Ready) {
                Kde.Globals.popupWidth = Qt.binding(() => 356 * Math.max(1, Kirigami.Theme.defaultFont.pointSize / 10));
                Kde.Globals.popupEdgeDistance = 8;
                Kde.Globals.popupSpacing = 8;
                Kde.Globals.popupInstantiator.delegate = card;
            } else {
                console.warn(card.errorString());          // then KDE's own cards come, and no notice is lost
            }
        }
        Kde.Globals.adopt(root);
    }
    Component.onDestruction: Kde.Globals.forget(root)
}
