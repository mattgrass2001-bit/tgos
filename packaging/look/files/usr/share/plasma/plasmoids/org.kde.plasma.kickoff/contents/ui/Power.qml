// The ways to pause or to end: behind the button in the start menu, and in the menu of the start button.
import QtQuick
import org.kde.plasma.extras as PlasmaExtras
import org.kde.plasma.private.sessions as Sessions

PlasmaExtras.Menu {
    id: power

    signal chosen
    readonly property Sessions.SessionManagement session: Sessions.SessionManagement {}

    PlasmaExtras.MenuItem { text: i18nd("libkicker", "Lock"); icon: "system-lock-screen"; visible: power.session.canLock; onClicked: { power.chosen(); power.session.lock() } }
    PlasmaExtras.MenuItem { text: i18nd("libkicker", "Log Out"); icon: "system-log-out"; visible: power.session.canLogout; onClicked: { power.chosen(); power.session.requestLogout() } }
    PlasmaExtras.MenuItem { text: i18nd("libkicker", "Switch User"); icon: "system-switch-user"; visible: power.session.canSwitchUser; onClicked: { power.chosen(); power.session.switchUser() } }
    PlasmaExtras.MenuItem { separator: true }
    PlasmaExtras.MenuItem { text: i18ndc("libkicker", "Suspend to RAM", "Sleep"); icon: "system-suspend"; visible: power.session.canSuspend; onClicked: { power.chosen(); power.session.suspend() } }
    PlasmaExtras.MenuItem { text: i18nd("libkicker", "Hibernate"); icon: "system-suspend-hibernate"; visible: power.session.canHibernate; onClicked: { power.chosen(); power.session.hibernate() } }
    PlasmaExtras.MenuItem { text: i18nd("libkicker", "Restart"); icon: "system-reboot"; visible: power.session.canReboot; onClicked: { power.chosen(); power.session.requestReboot() } }
    PlasmaExtras.MenuItem { text: i18nd("libkicker", "Shut Down"); icon: "system-shutdown"; visible: power.session.canShutdown; onClicked: { power.chosen(); power.session.requestShutdown() } }
}
