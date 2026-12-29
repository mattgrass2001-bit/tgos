// The picture of the game that the controller is on. It changes when the controller has rested for a moment, not while someone runs along the row.
// Steam's pictures are 1920 by 620. Such a one keeps its shape and fades out below, where the words are: filling a 4K screen with it would enlarge each dot to more than three.
import QtQuick
import QtQuick.Effects

Item {
    id: back
    property string image
    property bool calm: false
    property bool now: false             // do not wait: the picture belongs to the page
    property Picture shown: one
    readonly property color ground: "#07090d"

    onImageChanged: rest.restart()
    Component.onCompleted: one.source = image

    Rectangle { anchors.fill: parent; z: -1; gradient: Gradient { GradientStop { position: 0; color: "#22304e" } GradientStop { position: 0.8; color: back.ground } } }      // without any game
    Timer {
        id: rest
        interval: back.now ? 0 : 250
        onTriggered: {
            const next = back.shown === one ? two : one;
            if (back.shown.source.toString() !== back.image) { next.source = back.image; back.shown = next }
        }
    }
    component Picture: Item {
        id: sheet
        property alias source: art.source
        readonly property real shape: art.implicitWidth > 0 ? art.implicitHeight / art.implicitWidth : 0
        readonly property bool whole: shape * back.width >= back.height * 0.92           // it reaches the bottom by itself
        readonly property bool on: back.shown === sheet
        readonly property bool up: on && art.status === Image.Ready
        readonly property bool dead: art.status === Image.Error
        readonly property bool below: !on && back.image !== "" && !back.shown.dead && back.shown.opacity < 1       // it stays until the next one covers it. Without a next one it goes
        anchors.fill: parent
        opacity: up || below ? 1 : 0
        Behavior on opacity { enabled: sheet.up || !sheet.on; NumberAnimation { duration: back.calm ? 100 : 400; easing.type: Easing.InOutQuad } }
        z: on ? 1 : 0
        Rectangle { anchors.fill: parent; color: back.ground }
        Image {                          // its colors, far away, so that the ground below is not dead
            anchors.fill: parent
            visible: !sheet.whole
            source: sheet.whole ? "" : art.source
            sourceSize: Qt.size(16, 9)
            asynchronous: true
            opacity: 0.32
        }
        Image {
            id: art
            width: parent.width
            height: sheet.whole ? parent.height : Math.round(width * sheet.shape)
            fillMode: Image.PreserveAspectCrop
            asynchronous: true
            sourceSize: Qt.size(Look.dots(back.width, 1).width, 0)
            visible: sheet.whole             // the layer stays on while the next picture loads: the effect below would keep the one that is gone
            layer { enabled: !sheet.whole; smooth: true; textureSize: Look.dots(art.width, art.height) }
        }
        Rectangle { id: fades; anchors.fill: art; visible: false; layer { enabled: !sheet.whole; textureSize: Qt.size(16, 512) } gradient: Gradient { GradientStop { position: 0.5; color: "white" } GradientStop { position: 1; color: "transparent" } } }
        Loader { anchors.fill: art; active: !sheet.whole; sourceComponent: MultiEffect { source: art; autoPaddingEnabled: false; maskEnabled: true; maskSource: fades; maskThresholdMin: 0.5; maskSpreadAtMin: 1 } }
    }
    Picture { id: one }
    Picture { id: two }
}
