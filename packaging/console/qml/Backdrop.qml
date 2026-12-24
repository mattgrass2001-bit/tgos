// The picture of the game that the controller is on. It changes when the controller has rested for a moment, not while someone runs along the row.
import QtQuick

Item {
    id: back
    property string image
    property bool calm: false
    property bool now: false             // do not wait: the picture belongs to the page
    property Image shown: one

    onImageChanged: rest.restart()
    Component.onCompleted: { one.source = image; one.opacity = 1 }

    Rectangle { anchors.fill: parent; z: -1; gradient: Gradient { GradientStop { position: 0; color: "#1b2740" } GradientStop { position: 0.75; color: "#07090d" } } }      // without any game
    Timer {
        id: rest
        interval: back.now ? 0 : 250
        onTriggered: {
            const next = back.shown === one ? two : one;
            if (back.shown.source.toString() !== back.image) { next.source = back.image; back.shown = next }
        }
    }
    component Picture: Image {
        id: sheet
        anchors.fill: parent
        fillMode: Image.PreserveAspectCrop
        asynchronous: true
        sourceSize: Qt.size(back.width * Screen.devicePixelRatio, 0)
        opacity: 0
        z: back.shown === sheet ? 1 : 0
        states: State { when: back.shown === sheet && sheet.status === Image.Ready; PropertyChanges { sheet.opacity: 1 } }
        transitions: Transition { NumberAnimation { property: "opacity"; duration: back.calm ? 100 : 400; easing.type: Easing.InOutQuad } }
    }
    Picture { id: one }
    Picture { id: two }
}
