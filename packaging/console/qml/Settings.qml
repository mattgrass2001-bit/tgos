// What you'd want to change from the couch. The sections stand on the left, and moving there opens them at once.
import QtQuick

Item {
    id: settings
    property var host
    property bool open: false
    property bool calm: false
    property bool held: false
    property bool laid: false            // a panel over the program that is open, at the place of the menu it was opened from
    property real shown: 1
    readonly property var hints: (!inside ? [{ button: "yes", text: qsTr("Open") }] : list.rows[list.index]?.act ? [{ button: "yes", text: qsTr("Select") }] : []).concat([{ button: "no", text: qsTr("Back") }])
    signal beside()                      // the mouse has pressed beside the panel
    readonly property int wide: laid ? 360 : 470          // the sections
    property string clock
    property int index: 0
    property int aim: -1                 // the section that the mouse points at. It opens with a press: on its way to the lines on the right the mouse crosses others
    function take(): void { if (aim >= 0) { index = aim } aim = -1 }
    property bool inside: false          // the controller is on the right side
    readonly property var game: null
    readonly property var sections: [
        { text: qsTr("Wi-Fi"), icon: "wifi", page: "NetworkPage.qml" }, { text: qsTr("Bluetooth"), icon: "bluetooth", page: "BluetoothPage.qml" }, { text: qsTr("Sound"), icon: "volume-2", page: "SoundPage.qml" },
        { text: qsTr("TV and picture"), icon: "tv", page: "PicturePage.qml" }, { text: qsTr("Updates"), icon: "refresh-cw", page: "UpdatesPage.qml" }, { text: qsTr("Security"), icon: "shield-check", page: "SecurityPage.qml" },
        { text: qsTr("Console mode"), icon: "gamepad-2", page: "ConsolePage.qml" }]
    readonly property var page: view.item
    readonly property bool radio: open && sections[index].page === "NetworkPage.qml"
    property bool joining: false         // an attempt to join a network goes on
    Loader {                             // stays until the attempt is over, wherever the controller is by then
        id: wifi
        active: settings.radio || settings.joining
        source: "Wifi.qml"
        onLoaded: { item.host = settings.host; settings.host.wifi = Qt.binding(() => wifi.item) }
        Binding { target: wifi.item; property: "shown"; value: settings.radio; when: !!wifi.item }
        Connections { target: wifi.item; function onPendingChanged(): void { settings.joining = wifi.item.pending } }
    }
    Pairing { id: pairing; host: settings.host }
    property bool eager: false           // right was pressed before the lines were there


    function move(x: int, y: int): bool {
        take();
        if (eager && y) { return nudge.go(0, y) }
        eager = false;
        if (!inside) {
            if (y && index + y >= 0 && index + y < sections.length) { index += y; return true }
            if (x > 0 && list.enter()) { inside = true; return true }
            if (x > 0 && page?.wait) { eager = true; return true }
            return nudge.go(x, y);
        }
        if (x < 0 && !list.rows[list.index]?.turn) { inside = false; return true }
        return list.move(x, y) || nudge.go(x, y);
    }
    function act(): void { if (aim >= 0 && aim !== index) { take() } else if (!inside) { move(1, 0) } else if (!list.act()) { nudge.go(1, 0) } }
    function back(): bool { aim = -1; if (inside) { inside = false; return true } return false }
    onOpenChanged: { inside = false; aim = -1; if (open) { index = 0 } }
    onIndexChanged: { list.at = ""; eager = false }
    readonly property bool ready: !!page && !page.wait
    onReadyChanged: if (ready && eager) { settle.restart() }

    Rectangle { visible: !settings.laid; anchors.fill: parent; gradient: Gradient { GradientStop { position: 0; color: "#10141c" } GradientStop { position: 1; color: "#07090d" } } }
    Scrim { visible: settings.laid; anchors.fill: parent; onPressed: settings.beside() }
    Item {
        id: box
        x: settings.laid ? parent.width - 54 - width : 0
        y: settings.laid ? 54 : 0
        width: settings.laid ? 1340 : parent.width
        height: settings.laid ? parent.height - 182 : parent.height
        transform: Translate { x: settings.laid ? 90 * (1 - settings.shown) + nudge.x : 0; y: settings.laid ? nudge.y : 0 }
        Panel { visible: settings.laid; anchors.fill: parent }
        Words { x: settings.laid ? 50 : 96; y: settings.laid ? 40 : 60; text: qsTr("Settings"); color: Look.text; size: settings.laid ? Look.large : Look.title; weight: Font.DemiBold }
        Words { anchors { right: parent.right; rightMargin: settings.laid ? 50 : 96 } y: settings.laid ? 49 : 76; text: settings.clock; color: Look.text; size: Look.plain; even: true }
        Item {
            anchors { fill: parent; topMargin: settings.laid ? 134 : 184; leftMargin: settings.laid ? 50 : 96; rightMargin: settings.laid ? 50 : 96; bottomMargin: settings.laid ? 36 : 128 }
            transform: Translate { x: settings.laid ? 0 : nudge.x; y: settings.laid ? 0 : nudge.y }
            Column {
                x: -24; y: list.pad          // its lines stand beside those of the page
                width: settings.wide
                spacing: Look.gap
                Repeater {
                    model: settings.sections
                    Key {
                        required property var modelData
                        required property int index
                        width: settings.wide
                        text: modelData.text; icon: modelData.icon
                        here: !settings.inside && (settings.aim < 0 ? settings.index : settings.aim) === index
                        current: !here && settings.index === index
                        pressed: here && settings.held
                        calm: settings.calm
                        onPointed: { settings.inside = false; settings.eager = false; settings.aim = index }
                        onClicked: settings.take()
                    }
                }
            }
            Item {
                id: right
                anchors { left: parent.left; leftMargin: settings.laid ? 390 : 540; right: parent.right; top: parent.top; bottom: parent.bottom }
                opacity: come.value
                transform: Translate { y: 28 * (1 - come.value) }
                Spring { id: come; target: 1; response: Look.quick; calm: settings.calm }
                Loader {
                    id: view
                    readonly property string wanted: settings.open ? settings.sections[settings.index].page : ""
                    onWantedChanged: { item?.closing(); if (wanted) { setSource(wanted, wanted === "BluetoothPage.qml" ? { host: settings.host, pairing: pairing } : { host: settings.host }) } else { source = "" } if (!settings.calm) { come.value = 0; come.running = true } }
                }
                Column {                     // the shapes of the lines while they are being read
                    visible: settings.page?.wait ?? false
                    width: parent.width
                    spacing: 6
                    Repeater { model: 3; Rectangle { width: parent.width; height: 76; radius: Look.key; color: "white"; opacity: 0.07 } }
                }
                Rows {
                    id: list
                    anchors { left: parent.left; right: parent.right; top: parent.top }
                    height: Math.min(implicitHeight, parent.height - (words.visible ? words.height + 28 : 0))
                    rows: settings.page?.rows ?? []
                    here: settings.inside
                    onPointed: { settings.aim = -1; settings.eager = false; settings.inside = true }
                    held: settings.held
                    calm: settings.calm
                    onAtChanged: if (settings.inside && at === "") { settings.inside = false }        // no line is left
                    onRowsChanged: if (settings.eager) { settle.restart() }
                    Timer { id: settle; interval: 100; onTriggered: if (settings.eager && settings.ready) { settings.eager = false; if (list.enter()) { settings.inside = true } else { nudge.go(1, 0) } } }      // the lines come in twos and threes
                }
                Words {
                    id: words
                    visible: text !== ""
                    x: 24
                    anchors { top: list.bottom; topMargin: list.rows.length ? 28 : 12 }
                    width: parent.width - 48
                    text: settings.page?.note ?? ""
                    textFormat: Text.PlainText
                    wrapMode: Text.Wrap
                    lineHeight: 1.15
                    color: Look.mute
                    size: Look.small
                }
            }
        }
    }
    function refuse(): void { nudge.go(1, 0) }
    Nudge { id: nudge; calm: settings.calm }
}
