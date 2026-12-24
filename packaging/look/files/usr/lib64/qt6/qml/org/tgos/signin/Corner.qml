// The lower right corner: the keyboard's language, the keyboard on the screen, the battery, and the menu for sleep and power
import QtQuick
import org.kde.kirigami as Kirigami
import org.kde.plasma.workspace.components as Workspace
import org.kde.plasma.workspace.keyboardlayout as Keyboards
import org.tgos.look

FocusScope {
    id: corner
    property var choices: []             // {text, icon, go}
    property string powerText
    property string keyboardText
    property string layoutText
    property alias open: menu.open
    signal typing()                      // the keyboard on the screen needs a field that has the focus
    implicitWidth: row.width
    implicitHeight: row.height

    Row {
        id: row
        anchors.right: parent.right
        spacing: 6

        Push {
            visible: layouts.hasMultipleKeyboardLayouts
            wordless: false
            text: layouts.layoutNames.longName
            Accessible.description: corner.layoutText
            onClicked: { layouts.keyboardLayout.switchToNextLayout(); corner.typing() }
            Workspace.KeyboardLayoutSwitcher { id: layouts; anchors.fill: parent; acceptedButtons: Qt.NoButton }
        }
        Push {
            iconName: Keyboards.KWinVirtualKeyboard.visible ? "input-keyboard-virtual-hide-symbolic" : "input-keyboard-virtual-show-symbolic"
            text: corner.keyboardText
            onClicked: {
                if (Keyboards.KWinVirtualKeyboard.visible) {
                    Keyboards.KWinVirtualKeyboard.active = false;
                } else {
                    corner.typing();
                    Keyboards.KWinVirtualKeyboard.forceActivate();
                }
            }
        }
        // a part that is only told: without it the page still works
        Loader { source: "Charge.qml"; visible: item?.there ?? false; anchors.verticalCenter: parent.verticalCenter }
        Push {
            id: power
            visible: corner.choices.length > 0
            iconName: "system-shutdown-symbolic"
            text: corner.powerText
            open: menu.open
            onClicked: menu.open ? menu.close() : menu.show(visualFocus)
            Accessible.role: Accessible.ButtonMenu
        }
    }

    // a click beside the menu closes it and does nothing else
    MouseArea {
        parent: corner.parent
        anchors.fill: parent
        visible: menu.open
        onPressed: menu.close()
    }

    FocusScope {
        id: menu
        property bool open: false
        function show(byKeys: bool): void { open = true; if (byKeys) { lines.itemAt(0)?.forceActiveFocus(Qt.TabFocusReason) } else { forceActiveFocus() } }
        function close(): void { open = false; corner.typing() }
        parent: corner.parent
        z: 1
        x: LayoutMirroring.enabled ? corner.x : corner.x + corner.width - width
        y: corner.y - height - 8
        width: Math.max(180, column.implicitWidth + 16)
        height: column.implicitHeight + 16
        visible: opacity > 0
        enabled: open
        opacity: open ? 1 : 0
        Behavior on opacity { NumberAnimation { duration: menu.open ? Kirigami.Units.longDuration : Kirigami.Units.longDuration / 2; easing.type: Easing.OutCubic } }
        transform: Translate {
            y: menu.open ? 0 : 10
            Behavior on y { enabled: menu.open; NumberAnimation { duration: Kirigami.Units.longDuration; easing.type: Easing.OutCubic } }
        }
        Accessible.role: Accessible.PopupMenu
        Accessible.name: corner.powerText
        Keys.onEscapePressed: close()
        Keys.onDownPressed: step(1)
        Keys.onUpPressed: step(-1)
        Keys.onTabPressed: step(1)
        Keys.onBacktabPressed: step(-1)
        function step(by: int): void {
            let at = -1;
            for (let i = 0; i < lines.count; i++) { if (lines.itemAt(i).activeFocus) { at = i } }
            lines.itemAt(at < 0 ? (by > 0 ? 0 : lines.count - 1) : (at + by + lines.count) % lines.count).forceActiveFocus(Qt.TabFocusReason);
        }

        Rectangle { anchors.fill: parent; radius: 16; color: Kirigami.Theme.backgroundColor; border { width: 1; color: Qt.alpha(Kirigami.Theme.textColor, 0.1) } }
        MouseArea { anchors.fill: parent }
        Column {
            id: column
            anchors { fill: parent; margins: 8 }
            spacing: 2
            Repeater {
                id: lines
                model: corner.choices
                Line {
                    required property var modelData
                    width: column.width
                    iconName: modelData.icon
                    text: modelData.text
                    onClicked: { menu.close(); modelData.go() }
                }
            }
        }
    }
}
