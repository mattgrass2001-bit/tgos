// The mouse's arrow. It is gone until the mouse moves, goes at once when a controller or a key is used, and goes by itself when the mouse rests. It takes no clicks.
import QtQuick

Item {
    id: pointer
    property bool shown: false
    property var rest: null              // where it lay last. Only a real move counts: not that it comes in, not a table that shakes
    function hide(): void { shown = false; rest = hover.hovered ? hover.point.position : null }
    MouseArea { anchors.fill: parent; acceptedButtons: Qt.NoButton; cursorShape: pointer.shown ? Qt.ArrowCursor : Qt.BlankCursor }        // a handler's shape changes only with the next picture, and at rest none comes
    HoverHandler {
        id: hover
        onHoveredChanged: pointer.hide()
        onPointChanged: {
            if (!hovered) { return }
            const at = point.position;
            if (!pointer.rest) { pointer.rest = at }
            else if (Math.abs(at.x - pointer.rest.x) + Math.abs(at.y - pointer.rest.y) > (pointer.shown ? 0 : 12)) { pointer.rest = at; pointer.shown = true; still.restart() }
        }
    }
    Timer { id: still; interval: 3000; onTriggered: pointer.hide() }
}
