// What the mouse does to something that can be pressed. What lies under its arrow is lit as if the controller had gone there, so it looks the same and there is never a second one, and it goes down while
// the mouse's button is. Only a real move counts (Pointer.qml), not something that comes to lie under an arrow at rest.
import QtQuick

Item {
    id: press
    signal pointed()                     // somebody points at it, or presses it
    signal clicked()
    signal dragged(bool begins)          // the button goes down, or the mouse moves with it: `x_` says where
    readonly property bool down: area.containsPress
    readonly property alias x_: area.mouseX
    readonly property bool under: enabled && area.containsMouse        // the mouse area itself also sees the mouse when what it is in takes nothing now
    onUnderChanged: if (under) { Look.under = press } else if (Look.under === press) { Look.under = null }
    anchors.fill: parent
    MouseArea {
        id: area
        anchors.fill: parent
        hoverEnabled: true
        onPressed: { press.pointed(); press.dragged(true) }
        onPositionChanged: if (pressed) { press.dragged(false) }
        onClicked: press.clicked()
    }
}
