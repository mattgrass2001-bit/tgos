/* The lock screen. KWin holds the lock and KDE's kscreenlocker asks for the password. With a mistake in this file the locker shows the page that is built into it, and that one
   can't open the PC: it sends the password before the check takes one (KI-630). So this file needs nothing but Qt, TGOS's page comes by a Loader, and with a mistake in there
   KDE's own page comes, which install.sh keeps beside this file. */
import QtQuick

Item {
    id: root
    property bool viewVisible: false        // kscreenlocker writes it
    implicitWidth: 800
    implicitHeight: 600

    Timer { interval: 3000; running: page.item?.works === false; onTriggered: { console.info("tgos-lock: something that the page needs is missing"); page.source = "KDE.qml" } }
    Loader {
        id: page
        anchors.fill: parent
        focus: true
        source: "file:///usr/lib64/qt6/qml/org/tgos/signin/Lock.qml"
        onStatusChanged: if (status === Loader.Error && !String(source).endsWith("KDE.qml")) { source = "KDE.qml" }
        function tell() { if (item.works) { console.info("tgos-lock: the page stands") } }
        Connections { target: page.item; ignoreUnknownSignals: true; function onWorksChanged() { page.tell() } }
        onLoaded: {
            item.viewVisible = Qt.binding(() => root.viewVisible);
            if (String(source).endsWith("KDE.qml")) { console.info("tgos-lock: KDE's own page") } else { tell() }
        }
    }
}
