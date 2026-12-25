// A small menu over the button that opened it. Opened with the keyboard, its first line is chosen
import QtQuick
import org.kde.kirigami as Kirigami
import org.tgos.look

FocusScope {
    id: drop
    property Item from
    property var choices: []             // {text, icon, on, go}
    property string about                // what somebody should know before choosing
    property bool open: false
    signal closed()
    signal escaped()                     // closed by that key, at which the lock turns the screen off

    function show(button: Item, list: var, byKeys: bool, words = ""): void {
        from = button;
        about = words;
        choices = list;
        const at = button.mapToItem(parent, 0, 0), mirrored = Application.layoutDirection === Qt.RightToLeft;
        x = Qt.binding(() => Math.max(8, Math.min(parent.width - width - 8, mirrored ? at.x : at.x + button.width - width)));
        y = Qt.binding(() => Math.max(8, at.y - height - 8));        // its lines come after this
        open = true;
        // always from the top: a line that was chosen the last time is forgotten, and with the pointer Enter presses nothing
        (byKeys && lines.count ? lines.itemAt(0) : nobody).forceActiveFocus(Qt.TabFocusReason);
        if (words) { nobody.Accessible.announce(words, Accessible.Assertive) }
    }
    function close(): void { if (open) { open = false; closed() } }
    function step(by: int): void {
        let at = -1;
        for (let i = 0; i < lines.count; i++) { if (lines.itemAt(i).activeFocus) { at = i } }
        lines.itemAt(at < 0 ? (by > 0 ? 0 : lines.count - 1) : (at + by + lines.count) % lines.count)?.forceActiveFocus(Qt.TabFocusReason);
    }

    z: 2
    // wide enough for the longest of its lines, in every language and with bigger letters
    width: Math.min(parent.width - 16, Math.max(about === "" ? 200 : Math.round(320 * Fonts.grow),
                                                ...choices.map(one => Math.ceil(metrics.advanceWidth(one.text)) + 38 + (one.icon ? 34 : 0) + (one.on !== undefined ? 30 : 0))))
    height: column.implicitHeight + 16
    visible: opacity > 0
    enabled: open
    opacity: open ? 1 : 0
    transform: Translate {
        y: drop.open ? 0 : 10
        Behavior on y { enabled: drop.open; NumberAnimation { duration: Kirigami.Units.longDuration; easing.type: Easing.OutCubic } }
    }
    Behavior on opacity { NumberAnimation { duration: drop.open ? Kirigami.Units.longDuration : Kirigami.Units.longDuration / 2; easing.type: Easing.OutCubic } }
    Accessible.role: Accessible.PopupMenu
    Accessible.name: from?.text ?? ""
    // a shortcut, because at the sign-in KDE's program takes this key before any part of the page hears of it
    Shortcut { sequences: ["Escape"]; enabled: drop.open; onActivated: { drop.close(); drop.escaped() } }
    Keys.onDownPressed: step(1)
    Keys.onUpPressed: step(-1)
    FontMetrics { id: metrics; font: Kirigami.Theme.defaultFont }
    Item { id: nobody; Accessible.role: Accessible.AlertMessage; Accessible.name: drop.about }

    // a press beside it closes it and does nothing else
    MouseArea { parent: drop.parent; anchors.fill: parent; z: 1; visible: drop.open; hoverEnabled: true; onPressed: drop.close() }

    Rectangle { anchors.fill: parent; radius: 16; color: Kirigami.Theme.backgroundColor; border { width: 1; color: Qt.alpha(Kirigami.Theme.textColor, 0.1) } }
    MouseArea { anchors.fill: parent }
    Column {
        id: column
        anchors { fill: parent; margins: 8 }
        spacing: 2
        Text {
            visible: drop.about !== ""
            width: parent.width
            padding: 10
            text: drop.about
            textFormat: Text.PlainText
            color: Kirigami.Theme.textColor
            font: Kirigami.Theme.defaultFont
            wrapMode: Text.Wrap
            horizontalAlignment: Text.AlignLeft
            renderType: Text.NativeRendering
            Accessible.role: Accessible.AlertMessage
            Accessible.name: text
        }
        Repeater {
            id: lines
            model: drop.choices
            Line {
                required property var modelData
                width: column.width
                iconName: modelData.icon ?? ""
                chooses: modelData.on !== undefined
                on: modelData.on ?? false
                text: modelData.text
                Keys.onTabPressed: drop.step(1)              // here, because Qt goes on to the next part of the page before the menu hears of the key
                Keys.onBacktabPressed: drop.step(-1)
                onClicked: { const go = modelData.go; drop.close(); go() }
            }
        }
    }
}
