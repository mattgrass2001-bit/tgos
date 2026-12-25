// What Plasma puts around the sign of one of its parts that stands in the tray. The content does not get a pop-up of its own here: the tray's shows it (Board.qml).
import QtQuick

Item {
    objectName: "org.kde.desktop-CompactApplet"          // the media player asks for this name to know that it has room for a sign only
    anchors.fill: parent

    property Item compactRepresentation
    property Item fullRepresentation
    property Item plasmoidItem

    onCompactRepresentationChanged: {
        if (compactRepresentation) {
            compactRepresentation.parent = this;
            compactRepresentation.anchors.fill = this;
            compactRepresentation.visible = true;
        }
        visible = true;
    }
}
