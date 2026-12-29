// One game of "Keep playing": the picture its launcher has, or its name on a quiet ground.
import QtQuick
import QtQuick.Effects
import org.kde.kirigami as Kirigami
import org.tgos.look

Item {
    id: game

    required property var modelData
    property bool chosen: false
    property bool starting: false
    property string startingText
    signal activated
    signal menuWanted(real x, real y)

    Accessible.role: Accessible.Button
    Accessible.name: modelData.name
    Accessible.onPressAction: activated()

    scale: area.pressed ? 0.97 : 1
    Behavior on scale { NumberAnimation { duration: area.pressed ? Kirigami.Units.shortDuration / 2 : Kirigami.Units.longDuration; easing.type: Easing.OutCubic } }

    Rectangle {
        id: card
        anchors { left: parent.left; right: parent.right; top: parent.top }
        height: Math.round(width * 215 / 460)
        radius: 8
        color: Qt.alpha(Kirigami.Theme.textColor, 0.08)

        Text {
            visible: picture.status !== Image.Ready && !waiting.visible
            anchors { fill: parent; margins: 10 }
            text: game.modelData.name
            textFormat: Text.PlainText
            color: Kirigami.Theme.textColor
            font: Fonts.title
            horizontalAlignment: Text.AlignHCenter
            verticalAlignment: Text.AlignVCenter
            wrapMode: Text.Wrap
            maximumLineCount: 2
            elide: Text.ElideRight
        }
    }

    Image {
        id: picture
        anchors.fill: card
        source: game.modelData.picture
        asynchronous: true
        autoTransform: true
        sourceSize: Qt.size(Math.ceil(card.width * (Window.window?.devicePixelRatio ?? 1)), 0)
        fillMode: Image.PreserveAspectCrop
        opacity: status === Image.Ready ? 1 : 0
        Behavior on opacity { NumberAnimation { duration: Kirigami.Units.longDuration } }
        layer.enabled: GraphicsInfo.api !== GraphicsInfo.Software      // that one draws no effects: the corners are square there
        layer.effect: MultiEffect {
            maskEnabled: true
            maskThresholdMin: 0.5
            maskSpreadAtMin: 1
            maskSource: mask
        }
    }

    Item {
        id: mask
        anchors.fill: card
        layer.enabled: true
        layer.smooth: true
        visible: false
        Rectangle { anchors.fill: parent; radius: card.radius }
    }

    Skeleton {
        id: waiting
        anchors.fill: card
        radius: card.radius
        visible: picture.status === Image.Loading
    }

    // the edge, and what the pointer and the keyboard do
    Rectangle {
        anchors.fill: card
        radius: card.radius
        color: area.pressed || game.starting ? Qt.rgba(0, 0, 0, 0.45) : area.containsMouse ? Qt.rgba(1, 1, 1, 0.08) : "transparent"
        border { width: game.chosen ? 2 : 1; color: game.chosen ? Kirigami.Theme.focusColor : Qt.alpha(Kirigami.Theme.textColor, 0.12) }
    }

    Text {
        anchors { left: parent.left; right: parent.right; top: card.bottom; topMargin: 6; leftMargin: 2 }
        text: game.starting ? game.startingText : game.modelData.name
        textFormat: Text.PlainText
        color: Kirigami.Theme.textColor
        font: Kirigami.Theme.defaultFont
        elide: Text.ElideRight
        horizontalAlignment: Text.AlignLeft
        renderType: Text.NativeRendering
    }

    MouseArea {
        id: area
        anchors.fill: parent
        hoverEnabled: true
        acceptedButtons: Qt.LeftButton | Qt.RightButton
        property bool finger: false            // onPressAndHold says of every press that Qt made it
        onPressed: mouse => finger = mouse.source !== Qt.MouseEventNotSynthesized
        onPressAndHold: mouse => { if (finger) { game.menuWanted(mouse.x, mouse.y) } else { mouse.accepted = false } }
        // the menu comes with the release: one that opens during the press keeps the release, and this place then takes no second press
        onClicked: mouse => { if (mouse.button === Qt.RightButton) { game.menuWanted(mouse.x, mouse.y) } else { game.activated() } }
    }
}
