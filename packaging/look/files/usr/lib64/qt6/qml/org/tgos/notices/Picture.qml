// A picture that a program sent along, or its sign. A picture gets the corners that every picture has here, a sign has its own shape.
import QtQuick
import org.kde.kirigami as Kirigami

Round {
    id: picture
    property var source                  // a name of an icon, or a picture that came over the bus
    readonly property bool valid: sign.valid

    implicitWidth: 32
    implicitHeight: 32
    readonly property bool large: Math.min(width, height) >= 32
    radius: large ? 8 : 4

    Kirigami.Icon {
        id: sign
        anchors.fill: parent
        source: picture.source
        fallback: "dialog-information"
    }
}
