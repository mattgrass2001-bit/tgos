/* The page for restarting, shutting down and signing out. KDE's program (ksmserver-logout-greeter) does what it is told by these signals. It has no page to fall back to, and
   without one nobody could restart from the desktop: so this file needs nothing but Qt, TGOS's page comes by a Loader, and with a mistake in there KDE's own page comes,
   which install.sh keeps beside this file. */
import QtQuick

Item {
    id: root
    signal logoutRequested()
    signal haltRequested()
    signal haltUpdateRequested()
    signal suspendRequested(int method)
    signal rebootRequested()
    signal rebootRequested2(int option)
    signal rebootUpdateRequested()
    signal cancelRequested()
    signal lockScreenRequested()
    signal cancelSoftwareUpdateRequested()

    // and one that is there and does not work goes, too. Escape always takes everything back
    Timer { interval: 1000; running: page.item?.works === false; onTriggered: page.source = "KDE.qml" }
    Keys.onEscapePressed: root.cancelRequested()
    Loader {
        id: page
        anchors.fill: parent
        focus: true
        source: "file:///usr/lib64/qt6/qml/org/tgos/signin/Power.qml"
        onStatusChanged: if (status === Loader.Error && !String(source).endsWith("KDE.qml")) { source = "KDE.qml" }
        onLoaded: {
            for (const name of ["logout", "halt", "haltUpdate", "suspend", "reboot", "reboot2", "rebootUpdate", "cancel", "lockScreen", "cancelSoftwareUpdate"]) {
                const one = name === "reboot2" ? "rebootRequested2" : name + "Requested";
                item[one]?.connect(root[one]);
            }
            console.info(String(source).endsWith("KDE.qml") ? "tgos-power: KDE's own page" : "tgos-power: the page stands");
        }
    }
}
