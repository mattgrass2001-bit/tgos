// A window as it looks now: as large as fits, with round corners, drawn from all of its points so that small text stays calm.
import QtQuick
import org.kde.kirigami as Kirigami
import org.kde.pipewire as PipeWire
import org.kde.taskmanager as TaskManager

Item {
    id: thumbnail
    readonly property bool hasThumbnail: stream.ready && stream.streamSize.width > 0
    readonly property real part: hasThumbnail ? Math.min(width / stream.streamSize.width, height / stream.streamSize.height, 1) : 0

    PipeWire.PipeWireSourceItem {
        id: stream
        width: Math.round(streamSize.width * thumbnail.part)
        height: Math.round(streamSize.height * thumbnail.part)
        nodeId: request.nodeId
        TaskManager.ScreencastingRequest { id: request; uuid: root.winId }
    }
    // hidden by its copy, not by `visible`: an invisible stream stops
    ShaderEffectSource {
        id: copy
        sourceItem: stream
        hideSource: true
        mipmap: true
        smooth: true
        textureSize: stream.streamSize
    }
    Kirigami.ShadowedTexture {
        anchors.centerIn: parent
        width: stream.width
        height: stream.height
        radius: 4
        color: "transparent"
        border { width: 1; color: Qt.alpha(Kirigami.Theme.textColor, 0.14) }      // a light window on a light ground
        source: copy
    }
}
