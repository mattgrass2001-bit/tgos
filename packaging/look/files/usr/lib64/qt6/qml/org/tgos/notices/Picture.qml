// A picture that a program sent along, or its sign, with the corners that every picture has here.
import QtQuick
import org.kde.kirigami as Kirigami
import org.kde.kirigami.primitives as Primitives

Item {
    id: picture
    property var source                  // a name of an icon, or a picture that came over the bus
    property bool round: false           // a picture has corners, a sign has its own shape
    readonly property bool valid: sign.valid

    implicitWidth: 32
    implicitHeight: 32

    Kirigami.Icon {
        id: sign
        anchors.fill: parent
        source: picture.source
        fallback: "dialog-information"
        visible: !picture.round
        layer.enabled: picture.round
    }
    Primitives.ShadowedTexture {
        anchors.fill: parent
        visible: picture.round
        source: picture.round ? sign : null
        radius: Math.min(width, height) >= 32 ? 8 : 4
        color: "transparent"
    }
}
