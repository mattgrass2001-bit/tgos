// Console mode's small messages while a game or another program is in front: the same ones, in a window of their own on KWin's layer over all others. Main.qml has it only while no desktop is there.
// It takes no key, no pointer and no touch, so the game stays the window in use. It is on the screen only while a message shows: until it is gone again, KWin has to put two pictures together
// and can't pass the game's on to the screen as it is.
import QtQuick
import org.kde.layershell as LayerShell

Item {
    id: above
    property bool calm: false
    readonly property alias message: toast
    readonly property alias there: sheet.visible
    readonly property bool ours: Window.active          // our screens are in front, and they have a place for messages themselves
    onOursChanged: if (ours) { leave() }
    function say(words: string, drawing: string): void { sheet.visible = true; toast.say(words, drawing); late.restart() }
    function leave(): void { toast.leave(); if (!sheet.seen) { sheet.visible = false } }
    Timer { id: late; interval: 6000; onTriggered: sheet.visible = false }         // the message goes earlier, unless nobody asks for pictures meanwhile: a TV that is off

    Window {
        id: sheet
        readonly property bool seen: toast.opacity > 0
        onSeenChanged: if (!seen) { visible = false }
        transientParent: null
        screen: above.Window.window?.screen ?? null
        visible: false
        width: 120 * Math.ceil(954 * Look.scale / 120)          // KWin's scales are parts of 120, so this is a whole number of the screen's dots at each of them. Otherwise it would stretch the picture a little
        height: 120 * Math.ceil(150 * Look.scale / 120)
        color: "transparent"
        title: "TGOS"
        flags: Qt.FramelessWindowHint | Qt.WindowTransparentForInput | Qt.WindowDoesNotAcceptFocus
        LayerShell.Window.layer: LayerShell.Window.LayerOverlay
        LayerShell.Window.anchors: LayerShell.Window.AnchorTop | LayerShell.Window.AnchorRight
        LayerShell.Window.keyboardInteractivity: LayerShell.Window.KeyboardInteractivityNone
        LayerShell.Window.activateOnShow: false
        LayerShell.Window.exclusionZone: -1
        LayerShell.Window.scope: "on-screen-display"
        Item {                           // the corner of the sheet that Main.qml has
            anchors { right: parent.right; top: parent.top }
            width: 954; height: 150
            scale: Look.scale
            transformOrigin: Item.TopRight
            Toast { id: toast; calm: above.calm }
        }
    }
}
