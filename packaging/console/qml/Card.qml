// Something that is open, in the switcher: the picture of a game or the icon of a program, and its name.
import QtQuick

Item {
    id: card
    property string name
    property string below                // the title of its window, or what to know about it
    property string image
    property var icon: null              // of a program, as KDE has it
    property string drawing              // Home and Desktop: a line drawing
    property bool closing: false
    property bool here: false
    property bool pressed: false
    property bool calm: false
    readonly property real grown: focus_.value
    height: plate.height                // without one a screen reader takes it for hidden
    signal clicked

    Accessible.role: Accessible.Button
    Accessible.name: name
    Accessible.focusable: true
    Accessible.focused: here
    z: here ? 2 : grown > 0.01 ? 1 : 0

    Spring { id: focus_; target: card.here ? 1 : 0; calm: card.calm }
    Spring { id: push; target: card.pressed ? 1 : 0; response: card.pressed ? 0.09 : 0.26; calm: card.calm }

    Plate {
        id: plate
        width: card.width
        height: 270
        scale: (1 + 0.08 * card.grown) * (1 - 0.05 * push.value)
        radius: Look.big
        grown: card.grown
        image: card.image
        most: 1.08
        word: card.drawing || own.visible || own.status === Loader.Loading ? "" : card.name
        wordSize: 40
        Line { visible: card.drawing !== ""; anchors.centerIn: parent; name: card.drawing; size: 76 }
        Loader { id: own; visible: !!item?.valid && !card.image && !card.drawing; anchors.centerIn: parent; width: 120 * Look.scale; height: width; scale: 1 / Look.scale; active: !!card.icon; source: "Icon.qml"; onLoaded: item.source = Qt.binding(() => card.icon) }
        Rectangle { anchors.fill: parent; radius: plate.radius; color: "#b80a0c10"; visible: card.closing; Ring { anchors.centerIn: parent; calm: card.calm; visible: card.closing } }
        MouseArea { anchors.fill: parent; onClicked: card.clicked() }
    }
    Column {
        y: plate.height + 18 + 14 * card.grown
        x: 6 - 0.04 * plate.width * card.grown           // at the left edge of the picture, also when that has grown
        width: card.width - 12
        spacing: 4
        Text { width: parent.width; text: card.name; textFormat: Text.PlainText; elide: Text.ElideRight; maximumLineCount: 1; color: Qt.rgba(1, 1, 1, 0.8 + 0.2 * card.grown); font { pixelSize: 34; weight: Font.DemiBold } }
        Text { width: parent.width; opacity: card.grown; text: card.closing ? qsTr("Closing…") : card.below; textFormat: Text.PlainText; elide: Text.ElideRight; maximumLineCount: 1; color: Look.mute; font.pixelSize: 28 }
    }
}
