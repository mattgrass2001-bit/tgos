// One sign of the input method in the bar: the language, the kind of letters, and so on. Without a picture it is the first letters of its name.
import QtQuick
import org.kde.kirigami as Kirigami
import org.kde.plasma.core as PlasmaCore
import org.tgos.look

PlasmaCore.ToolTipArea {
    id: item
    required property var home
    required property var sign
    readonly property string label: sign?.label ?? ""
    readonly property string picture: sign?.icon ?? ""

    mainText: label
    subText: sign?.tip ?? ""
    textFormat: Text.PlainText
    activeFocusOnTab: true
    opacity: sign?.hint === "disable" ? 0.45 : 1
    Accessible.role: Accessible.Button
    Accessible.name: label
    Accessible.description: subText
    Accessible.onPressAction: press()
    Keys.onReturnPressed: press()
    Keys.onEnterPressed: press()
    Keys.onSpacePressed: press()
    Keys.onMenuPressed: home.offer(item, sign)
    function press(): void { home.press(item, sign.key) }

    MouseArea {
        id: area
        anchors.fill: parent
        hoverEnabled: true
        acceptedButtons: Qt.LeftButton | Qt.RightButton
        onPressed: item.hideImmediately()
        onClicked: mouse => { if (mouse.button === Qt.RightButton) { item.home.offer(item, item.sign) } else { item.press() } }
    }
    Press {
        anchors { fill: parent; margins: 4; leftMargin: item.home.upright ? 4 : 1; rightMargin: anchors.leftMargin; topMargin: item.home.upright ? 1 : 4; bottomMargin: anchors.topMargin }
        radius: 12
        hovered: area.containsMouse
        pressed: area.pressed
        chosen: item.activeFocus
    }
    Item {
        anchors.centerIn: parent
        width: item.home.size
        height: width
        scale: area.pressed ? 0.92 : 1
        Behavior on scale { NumberAnimation { duration: area.pressed ? Kirigami.Units.shortDuration / 2 : Kirigami.Units.longDuration; easing.type: Easing.OutCubic } }
        Kirigami.Icon { anchors.fill: parent; visible: item.picture !== ""; source: item.picture; animated: false }
        Text {
            anchors.fill: parent
            visible: item.picture === ""
            text: Array.from(item.label).slice(0, /^[\x20-\x7e]{2}/.test(item.label) ? 2 : 1).join("")
            textFormat: Text.PlainText
            color: Kirigami.Theme.textColor
            readonly property int tall: Math.max(8, height - 4)         // it stands for a picture, and is as large as one
            font { family: Kirigami.Theme.defaultFont.family; pixelSize: tall; weight: Font.DemiBold }
            fontSizeMode: Text.Fit
            minimumPixelSize: 8
            horizontalAlignment: Text.AlignHCenter
            verticalAlignment: Text.AlignVCenter
            renderType: Text.NativeRendering
        }
    }
}
