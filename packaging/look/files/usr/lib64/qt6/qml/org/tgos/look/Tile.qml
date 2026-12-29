// The gray tile of Settings (draw/icons.py) with a line drawing on it, for something that has only a sign and stands between programs with pictures.
import QtQuick
import org.kde.kirigami as Kirigami

Item {
    id: tile
    property alias source: sign.source

    Rectangle {
        anchors { fill: parent; margins: Math.round(tile.width / 32) }
        radius: tile.width * 0.225
        gradient: Gradient { GradientStop { position: 0; color: "#8f99a9" } GradientStop { position: 1; color: "#555e6d" } }
        border { width: 1; color: Qt.rgba(1, 1, 1, 0.2) }
    }
    Kirigami.Icon { id: sign; anchors.centerIn: parent; width: Math.round(tile.width / 32 * 9) * 2; height: width; roundToIconSize: false; isMask: true; color: "#ffffff" }
}
