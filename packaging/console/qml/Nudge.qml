// The answer to a press that leads nowhere: things move a little that way and come back.
import QtQuick

SequentialAnimation {
    id: nudge
    property bool calm: false
    property real x: value * dx
    property real y: value * dy
    property int dx: 0
    property int dy: 0
    property real value: 0
    function go(x: int, y: int): bool { dx = x; dy = y; restart(); return false }
    NumberAnimation { target: nudge; property: "value"; to: nudge.calm ? -3 : -9; duration: 70; easing.type: Easing.OutQuad }
    NumberAnimation { target: nudge; property: "value"; to: 0; duration: 180; easing.type: Easing.OutCubic }
}
