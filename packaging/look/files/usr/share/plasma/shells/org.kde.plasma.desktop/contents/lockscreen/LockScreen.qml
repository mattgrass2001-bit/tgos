/* The lock screen. KWin holds the lock and KDE's kscreenlocker asks for the password. With a mistake in this file the locker shows the page that is built into it, and that one
   can't open the PC: it sends the password before the check takes one (KI-630). So this file needs nothing but Qt, TGOS's page comes by a Loader, and with a mistake in there
   KDE's own page comes, which install.sh keeps beside this file. */
import QtQuick

Item {
    id: root
    property bool viewVisible: false        // kscreenlocker writes it
    implicitWidth: 800
    implicitHeight: 600

    Timer { interval: 3000; running: page.item?.works === false; onTriggered: page.source = "KDE.qml" }
    Loader {
        id: page
        anchors.fill: parent
        focus: true
        source: "file:///usr/lib64/qt6/qml/org/tgos/signin/Lock.qml"
        onStatusChanged: if (status === Loader.Error && !String(source).endsWith("KDE.qml")) { source = "KDE.qml" }
        onLoaded: {
            item.viewVisible = Qt.binding(() => root.viewVisible);
            console.info(String(source).endsWith("KDE.qml") ? "tgos-lock: KDE's own page" : "tgos-lock: the page stands");
        }
    }
}
