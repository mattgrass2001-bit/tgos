// A button of the controller and what it does.
import QtQuick

Row {
    property string letter
    property string text
    spacing: 14
    Rectangle {
        anchors.verticalCenter: parent.verticalCenter
        width: 40; height: 40; radius: 20
        color: "#2effffff"
        border { width: 2; color: "#73ffffff" }
        Text { anchors.centerIn: parent; text: parent.parent.letter; color: "#f0f2f5"; font { pixelSize: 22; weight: Font.Bold } }
    }
    Text { anchors.verticalCenter: parent.verticalCenter; text: parent.text; color: "#f0f2f5"; font { pixelSize: 32; weight: Font.DemiBold } }
}
