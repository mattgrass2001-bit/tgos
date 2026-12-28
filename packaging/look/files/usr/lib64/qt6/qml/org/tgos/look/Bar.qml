// A thin mark of where one is in a long list; it can be dragged
import QtQuick
import org.kde.kirigami as Kirigami

Rectangle {
    id: bar
    required property Flickable view
    readonly property bool wanted: view.contentHeight > view.height
    anchors.right: view.right
    width: grip.containsMouse || grip.pressed ? 8 : 4
    radius: 4
    height: Math.max(32, view.height * view.visibleArea.heightRatio)
    y: view.y + (view.height - height) * (view.contentHeight > view.height ? (view.contentY - view.originY) / (view.contentHeight - view.height) : 0)
    color: Qt.alpha(Kirigami.Theme.textColor, 0.35)
    opacity: wanted && (view.moving || grip.containsMouse || grip.pressed || over.hovered) ? 1 : 0
    Behavior on opacity { NumberAnimation { duration: Kirigami.Units.longDuration } }
    Behavior on width { NumberAnimation { duration: Kirigami.Units.shortDuration } }
    HoverHandler { id: over; parent: bar.view }
    MouseArea {
        id: grip
        property real from: 0
        anchors { fill: parent; leftMargin: -8 }
        hoverEnabled: true
        preventStealing: true
        onPressed: mouse => from = mouse.y
        onPositionChanged: mouse => {
            if (pressed) {
                const room = bar.view.height - bar.height, y = Math.max(0, Math.min(room, bar.y - bar.view.y + mouse.y - from));
                bar.view.contentY = bar.view.originY + y / Math.max(1, room) * (bar.view.contentHeight - bar.view.height);
            }
        }
    }
}
