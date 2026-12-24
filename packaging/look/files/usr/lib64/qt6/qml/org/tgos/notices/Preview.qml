// A file that came with a notice, such as a new screenshot: a small picture of it, which opens it, and which can be dragged into another window. The types come with KDE's
// notification item, so this file is only loaded where a notice has a file.
import QtQuick
import org.kde.kirigami as Kirigami
import org.kde.kirigami.primitives as Primitives
import org.kde.kquickcontrolsaddons as Extra
import org.tgos.look
import plasma.applet.org.kde.plasma.notifications as Kde

Item {
    id: preview
    property var card: null
    readonly property bool busy: files.visible || dragger.dragActive
    readonly property real shape: thumbnail.hasPreview && picture.nativeWidth > 0 ? picture.nativeHeight / picture.nativeWidth : 0
    readonly property real high: shape > 0 ? Math.min(160, width * shape) : 0
    implicitHeight: thumbnail.busy ? 160 : high > 0 ? high : 40

    Kde.Thumbnailer { id: thumbnail; url: preview.card?.note.urls?.[0] ?? ""; size: Qt.size(640, 640) }
    Kde.DragHelper { id: dragger; dragPixmapSize: 96 }
    Kde.FileMenu { id: files; url: thumbnail.url; visualParent: more; onActionTriggered: preview.card.done() }

    Skeleton { anchors.fill: parent; visible: thumbnail.busy }

    Extra.QImageItem { id: picture; width: shown.width; height: shown.height; image: thumbnail.image; smooth: true; visible: false; layer.enabled: true; layer.smooth: true }
    Primitives.ShadowedTexture {
        id: shown
        visible: preview.high > 0
        height: preview.high
        width: preview.shape > 0 ? height / preview.shape : 0
        radius: 8
        color: "transparent"
        source: picture
        border { width: 1; color: Qt.alpha(Kirigami.Theme.textColor, 0.1) }
    }
    Line {
        id: name
        anchors { left: parent.left; right: more.left }
        visible: !thumbnail.busy && !shown.visible
        iconName: thumbnail.iconName
        text: decodeURIComponent(String(thumbnail.url).replace(/^.*\//, ""))
        onClicked: preview.card.show(thumbnail.url)
    }
    MouseArea {
        id: hold
        property point from
        anchors.fill: shown.visible ? shown : name
        acceptedButtons: Qt.LeftButton | Qt.RightButton
        hoverEnabled: true
        cursorShape: Qt.PointingHandCursor
        preventStealing: true
        Accessible.role: Accessible.Button
        Accessible.name: i18nd("plasma_applet_org.kde.plasma.notifications", "Open")
        onPressed: mouse => from = Qt.point(mouse.x, mouse.y)
        onPositionChanged: mouse => {
            if (pressed && Math.abs(mouse.x - from.x) + Math.abs(mouse.y - from.y) > Application.styleHints.startDragDistance) {
                if (thumbnail.hasPreview) { dragger.startDrag(preview, thumbnail.url, thumbnail.image) } else { dragger.startDrag(preview, thumbnail.url, thumbnail.iconName) }
            }
        }
        onClicked: mouse => {
            if (mouse.button === Qt.RightButton) { files.visualParent = hold; files.open(mouse.x, mouse.y) } else { preview.card.show(thumbnail.url) }
        }
        Press { anchors.fill: parent; hovered: hold.containsMouse; pressed: hold.pressed }
    }
    Push {
        id: more
        anchors.right: parent.right
        iconName: "view-more-symbolic"
        iconSize: 16
        text: i18nd("plasma_applet_org.kde.plasma.notifications", "More Options…")
        open: files.visible
        onClicked: { files.visualParent = more; files.open(-1, -1) }
    }
}
