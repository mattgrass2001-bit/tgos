// A small menu over the button that opened it. Opened with the keyboard, its first line is chosen
import QtQuick
import org.kde.kirigami as Kirigami
import org.tgos.look

FocusScope {
    id: drop
    property Item from
    property var choices: []             // {text, icon, on, go}
    property bool open: false
    signal closed()

    function show(button: Item, list: var, byKeys: bool): void {
        from = button;
        choices = list;
        const at = button.mapToItem(parent, 0, 0), mirrored = Application.layoutDirection === Qt.RightToLeft;
        x = Qt.binding(() => Math.max(8, Math.min(parent.width - width - 8, mirrored ? at.x : at.x + button.width - width)));
        y = Qt.binding(() => Math.max(8, at.y - height - 8));        // its lines come after this
        open = true;
        forceActiveFocus();
        if (byKeys) {
            step(1);
        }
    }
    function close(): void { if (open) { open = false; closed() } }
    function step(by: int): void {
        let at = -1;
        for (let i = 0; i < lines.count; i++) { if (lines.itemAt(i).activeFocus) { at = i } }
        lines.itemAt(at < 0 ? (by > 0 ? 0 : lines.count - 1) : (at + by + lines.count) % lines.count)?.forceActiveFocus(Qt.TabFocusReason);
    }

    z: 2
    width: 200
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
    // a shortcut, because KDE's programs turn the screen off at this key before any part of the page hears of it
    Shortcut { sequences: ["Escape"]; enabled: drop.open; onActivated: drop.close() }
    Keys.onDownPressed: step(1)
    Keys.onUpPressed: step(-1)
    Keys.onTabPressed: step(1)
    Keys.onBacktabPressed: step(-1)

    // a press beside it closes it and does nothing else
    MouseArea { parent: drop.parent; anchors.fill: parent; z: 1; visible: drop.open; hoverEnabled: true; onPressed: drop.close() }

    Rectangle { anchors.fill: parent; radius: 16; color: Kirigami.Theme.backgroundColor; border { width: 1; color: Qt.alpha(Kirigami.Theme.textColor, 0.1) } }
    MouseArea { anchors.fill: parent }
    Column {
        id: column
        anchors { fill: parent; margins: 8 }
        spacing: 2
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
                onClicked: { drop.close(); modelData.go() }
            }
        }
    }
}
