// A person: their picture in a circle, or a sign
import QtQuick
import org.kde.kirigami as Kirigami

Item {
    id: face
    property url picture
    property string sign: "user-identity-symbolic"
    implicitWidth: 80
    implicitHeight: 80

    Rectangle {
        anchors.fill: parent
        radius: width / 2
        color: Qt.alpha(Kirigami.Theme.textColor, 0.12)
        border { width: 1; color: Qt.alpha(Kirigami.Theme.textColor, 0.1) }
        Kirigami.Icon {
            anchors.centerIn: parent
            visible: image.status !== Image.Ready
            width: parent.width >= 64 ? 32 : 16
            height: width
            source: face.sign
        }
    }
    Kirigami.ShadowedImage {
        id: image
        anchors.fill: parent
        visible: status === Image.Ready
        radius: width / 2
        source: face.picture
        sourceSize: Qt.size(face.width * Screen.devicePixelRatio, face.height * Screen.devicePixelRatio)
        fillMode: Image.PreserveAspectCrop
    }
}
