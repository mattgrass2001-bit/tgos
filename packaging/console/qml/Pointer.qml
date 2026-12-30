// The mouse. Its arrow (packaging/console/arrow.py) is gone until somebody really moves it, goes at once when a controller or a key is used, and goes by itself when the mouse rests. What it points at is lit
// (Press.qml). The wheel does what up and down do, and the right button goes back.
import QtQuick

Item {
    id: pointer
    property bool shown: false
    property var rest: null              // where it lay last. Only a real move counts: not that it comes in, not one leap that a game or KWin makes with it, not a table that shakes
    property var said: null              // where it was the last time. While something moves on the screen, Qt tells the same place again and again
    property int moves: 0
    signal back()
    signal rolled(int by)
    function hide(): void { shown = false; calm() }
    function calm(): void { moves = 0; rest = hover.hovered ? hover.point.position : null }
    function light(): void { if (shown) { Look.under?.pointed() } }
    MouseArea { anchors.fill: parent; acceptedButtons: Qt.RightButton | Qt.BackButton; cursorShape: pointer.shown ? Qt.ArrowCursor : Qt.BlankCursor; onPressed: pointer.back() }        // a handler's shape changes only with the next picture, and at rest none comes
    HoverHandler {
        id: hover
        parent: pointer.parent           // of everything that can be pressed. Here, above it, nothing below would hear of the mouse
        onHoveredChanged: pointer.hide()
        onPointChanged: {
            if (!hovered) { return }
            const at = point.position, from = pointer.rest, was = pointer.said;
            pointer.said = at;
            if (!from) { pointer.rest = at; return }
            if (was && at.x === was.x && at.y === was.y) { return }
            const way = Math.abs(at.x - from.x) + Math.abs(at.y - from.y);
            if (!way) { return }
            if (!pointer.shown) { pointer.moves++; pause.restart(); if (pointer.moves < 3 || way <= 12) { return } pointer.shown = true }
            pointer.rest = at;
            still.restart();
            Qt.callLater(pointer.light);        // what lies under it hears of this move after this one
        }
    }
    WheelHandler {
        property real turned: 0
        acceptedDevices: PointerDevice.Mouse | PointerDevice.TouchPad
        onWheel: event => { turned += event.angleDelta.y; const by = Math.trunc(turned / 120); if (by) { turned -= 120 * by; pointer.rolled(-by) } }
    }
    Timer { id: pause; interval: 400; onTriggered: if (!pointer.shown) { pointer.calm() } }
    Timer { id: still; interval: 3000; onTriggered: pointer.hide() }
}
