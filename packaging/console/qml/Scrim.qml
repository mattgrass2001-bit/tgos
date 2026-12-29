// What lies between a program and a panel over it: darker toward the panel, so the program stays in sight. It keeps the mouse from the program.
import QtQuick

Rectangle {
    id: scrim
    signal pressed()
    gradient: Gradient { orientation: Gradient.Horizontal; GradientStop { position: 0.4; color: "#33030509" } GradientStop { position: 1; color: "#b8030509" } }
    MouseArea { anchors.fill: parent; onClicked: scrim.pressed() }
}
