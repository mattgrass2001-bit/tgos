// The ground of the menu and of everything else that lies over a program at the right edge. Nearly solid, so that it can be read over anything.
import QtQuick
import QtQuick.Effects

Item {
    RectangularShadow { anchors { fill: parent; topMargin: 30 } radius: Look.big; blur: 64; color: "black"; opacity: 0.55 }       // a formula: a blurred rectangle looks the same and costs far more in each picture
    Rectangle { anchors.fill: parent; radius: Look.big; color: Look.panel; border { width: 2; color: Look.edge } MouseArea { anchors.fill: parent } }
}
