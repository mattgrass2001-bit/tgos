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
    Timer { interval: 1000; running: page.item?.works === false; onTriggered: { console.info("tgos-power: something that the page needs is missing"); page.source = "KDE.qml" } }
    Keys.onEscapePressed: root.cancelRequested()
    Loader {
        id: page
        anchors.fill: parent
        focus: true
        source: "file:///usr/lib64/qt6/qml/org/tgos/signin/Power.qml"
        onStatusChanged: if (status === Loader.Error && !String(source).endsWith("KDE.qml")) { source = "KDE.qml" }
        function tell() { if (item.works) { console.info("tgos-power: the page stands") } }
        Connections { target: page.item; ignoreUnknownSignals: true; function onWorksChanged() { page.tell() } }
        onLoaded: {
            for (const name of ["logout", "halt", "haltUpdate", "suspend", "reboot", "reboot2", "rebootUpdate", "cancel", "lockScreen", "cancelSoftwareUpdate"]) {
                const one = name === "reboot2" ? "rebootRequested2" : name + "Requested";
                item[one]?.connect(root[one]);
            }
            if (String(source).endsWith("KDE.qml")) { console.info("tgos-power: KDE's own page") } else { tell() }
        }
    }
}
