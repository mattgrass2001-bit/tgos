// A button of the controller and what it does.
import QtQuick

Row {
    property string letter
    property string text
    spacing: 14
    Rectangle {
        anchors.verticalCenter: parent.verticalCenter
        width: 40; height: 40; radius: Look.key
        color: "#2effffff"
        border { width: 2; color: "#73ffffff" }
        Text { anchors.centerIn: parent; text: parent.parent.letter; color: Look.text; font { pixelSize: 22; weight: Font.DemiBold } }
    }
    Text { anchors.verticalCenter: parent.verticalCenter; text: parent.text; color: Look.text; font { pixelSize: 32; weight: Font.DemiBold } }
}
