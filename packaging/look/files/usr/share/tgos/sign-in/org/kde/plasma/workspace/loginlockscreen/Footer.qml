/* Puts TGOS's page over KDE's in the sign-in program. That program carries its page inside itself and asks other modules only for a few parts of it; this is the row at the
   lower edge. Only the sign-in program looks in this folder (usr/libexec/tgos/sign-in), and nothing of KDE's is changed.
   KDE's page stays below and is complete. It goes out of sight only while ours stands and works: with a mistake in ours, or in anything that it names, nobody is locked out.
   So this file itself needs nothing but Qt. */
import QtQuick

Item {
    id: footer
    signal oskActivated()                // KDE's page listens for it

    // the height of KDE's own row, which this one stands for
    anchors { left: parent?.left; right: parent?.right; bottom: parent?.bottom }
    height: kde.item?.height ?? 0

    // KDE's own row
    Loader {
        id: kde
        anchors { left: parent.left; right: parent.right; bottom: parent.bottom }
        visible: !page.stands
        source: "file:///usr/lib64/qt6/qml/org/kde/plasma/workspace/loginlockscreen/Footer.qml"
        Connections { target: kde.item; ignoreUnknownSignals: true; function onOskActivated() { footer.oskActivated() } }
    }

    Timer { interval: 3000; running: page.status === Loader.Ready && !page.stands; onTriggered: console.info("tgos-sign-in: something that the page needs is missing") }
    Loader {
        id: page
        readonly property bool stands: status === Loader.Ready && item.works
        parent: footer.parent
        anchors.fill: parent
        z: 1
        visible: stands
        enabled: stands                  // a page out of sight must not keep the keyboard
        source: "file:///usr/share/tgos/sign-in/SignIn.qml"
        onStatusChanged: if (status === Loader.Error) { console.info("tgos-sign-in: KDE's own page") }
        onStandsChanged: {
            console.info(stands ? "tgos-sign-in: the page stands" : "tgos-sign-in: KDE's own page");
            if (!stands) { Qt.callLater(footer.typing) }
        }
    }

    // KDE's page takes the keyboard when it comes, and ours had it since
    function typing(): void {
        let one = page.stands ? null : footer.parent;
        for (let tries = 0; one && tries < 40; tries++) {
            one = one.nextItemInFocusChain();
            if (one && one.echoMode !== undefined) {
                one.forceActiveFocus();
                return;
            }
        }
    }

    Instantiator {
        model: footer.parent ? [...footer.parent.children].filter(one => one !== footer && one !== page) : []
        delegate: Binding {
            required property var modelData
            target: modelData
            property: "visible"
            value: false
            when: page.stands
        }
    }
}
