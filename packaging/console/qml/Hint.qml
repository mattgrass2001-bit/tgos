// A button of the controller and what it does.
import QtQuick

Row {
    id: hint
    property string button               // as in Sign.qml
    property string text
    spacing: 14
    Rectangle {
        anchors.verticalCenter: parent.verticalCenter
        width: 40; height: 40; radius: Look.key
        color: "#2effffff"
        border { width: 2; color: "#73ffffff" }
        Sign { anchors.centerIn: parent; button: hint.button }
    }
    Text { anchors.verticalCenter: parent.verticalCenter; text: hint.text; textFormat: Text.PlainText; color: Look.text; font { pixelSize: Look.plain; weight: Font.DemiBold } }
}
