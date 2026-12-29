// The picture of what is playing. Without one the program that plays it has its own there, on a quiet ground of the same size, so that nothing moves from track to track.
import QtQuick
import QtQuick.Effects
import org.kde.kirigami as Kirigami

Item {
    id: cover
    property string source
    property string program              // the name of its icon
    property int sign: width >= 64 ? 32 : 22
    property real radius: 8

    Rectangle { anchors.fill: parent; radius: cover.radius; color: Kirigami.Theme.textColor; opacity: 0.09; visible: !picture.there }
    Kirigami.Icon { anchors.centerIn: parent; width: cover.sign; height: cover.sign; visible: !picture.there; source: cover.program || "media-album-cover-symbolic"; fallback: "media-album-cover-symbolic" }

    Item {
        anchors.fill: parent
        visible: picture.there
        layer.enabled: visible && GraphicsInfo.api !== GraphicsInfo.Software     // that one draws no effects: the corners are square there
        layer.smooth: true
        layer.effect: MultiEffect { maskEnabled: true; maskThresholdMin: 0.5; maskSpreadAtMin: 1; maskSource: mask }
        Image {
            id: picture
            // the one before stays until the next is here, but not for as long as a web server lets it wait
            property bool late: false
            readonly property bool there: source.toString() !== "" && (status === Image.Ready || status === Image.Loading && paintedWidth > 0 && !late)
            onSourceChanged: patience.restart()
            onStatusChanged: if (status === Image.Ready) { late = false }
            Timer { id: patience; interval: 2000; onTriggered: picture.late = picture.status === Image.Loading }
            anchors.fill: parent
            source: cover.source
            asynchronous: true
            retainWhileLoading: true
            fillMode: Image.PreserveAspectCrop
            sourceSize: Qt.size(2 * width * Screen.devicePixelRatio, 2 * height * Screen.devicePixelRatio)
            mipmap: true
        }
        Item {
            id: mask
            anchors.fill: parent
            layer.enabled: true
            layer.smooth: true
            visible: false
            Rectangle { anchors.fill: parent; radius: cover.radius }
        }
    }
}
