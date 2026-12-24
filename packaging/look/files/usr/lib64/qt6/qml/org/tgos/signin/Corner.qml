// The lower right corner: which desktop starts, the keyboard on the screen, the battery, and sleep and power
import QtQuick
import org.kde.plasma.workspace.keyboardlayout as Keyboards
import org.tgos.look

Row {
    id: corner
    property var sessions: []            // {text, on, go}: only where there is more than one
    property var choices: []             // {text, icon, go}
    property string powerText
    property string keyboardText
    property alias open: drop.open
    signal typing()                      // the keyboard on the screen needs a field that has the focus
    signal escaped()
    spacing: 6

    function close(): void { drop.close() }
    Keys.onPressed: event => {
        const all = visibleChildren.filter(one => one.focusPolicy & Qt.TabFocus), by = (event.key === Qt.Key_Right) - (event.key === Qt.Key_Left);
        if (by) { all[all.findIndex(one => one.activeFocus) + (Application.layoutDirection === Qt.RightToLeft ? -by : by)]?.forceActiveFocus(Qt.TabFocusReason) }
        event.accepted = by !== 0;
    }
    function ask(about: string, list: var): void { drop.show(power, list, true, about) }

    Push {
        id: desktops
        visible: corner.sessions.length > 1
        text: corner.sessions.find(one => one.on)?.text ?? ""
        open: drop.open && drop.from === desktops
        onClicked: drop.show(desktops, corner.sessions, visualFocus)
        Accessible.role: Accessible.ButtonMenu
    }
    Push {
        id: letters
        property int tries: 0            // KWin forgets the wish while the keyboard's program is still starting
        iconName: Keyboards.KWinVirtualKeyboard.visible ? "input-keyboard-virtual-hide-symbolic" : "input-keyboard-virtual-show-symbolic"
        text: corner.keyboardText
        open: tries > 0
        onClicked: {
            if (Keyboards.KWinVirtualKeyboard.visible) {
                Keyboards.KWinVirtualKeyboard.active = false;
            } else {
                corner.typing();
                tries = 10;
                Keyboards.KWinVirtualKeyboard.forceActivate();
            }
        }
        Timer { interval: 700; repeat: true; running: letters.tries > 0; onTriggered: { letters.tries--; Keyboards.KWinVirtualKeyboard.forceActivate() } }
        Connections { target: Keyboards.KWinVirtualKeyboard; function onVisibleChanged() { letters.tries = 0 } }
    }
    // it is only told: without this part the page still works
    Loader { source: "Charge.qml"; visible: item?.there ?? false; anchors.verticalCenter: parent.verticalCenter }
    Push {
        id: power
        visible: corner.choices.length > 0
        iconName: "system-shutdown-symbolic"
        text: corner.powerText
        open: drop.open && drop.from === power
        onClicked: drop.show(power, corner.choices, visualFocus)
        Accessible.role: Accessible.ButtonMenu
    }

    Drop { id: drop; parent: corner.parent; onClosed: corner.typing(); onEscaped: corner.escaped() }
}
