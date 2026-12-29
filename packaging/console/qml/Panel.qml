// The ground of the menu and of everything else that lies over a program at the right edge. Nearly solid, so that it can be read over anything.
import QtQuick
import QtQuick.Effects

Item {
    Rectangle { anchors { fill: parent; topMargin: 30 } radius: Look.big; color: "black"; opacity: 0.55; layer.enabled: true; layer.effect: MultiEffect { blurEnabled: true; blur: 1; blurMax: 64; autoPaddingEnabled: true } }
    Rectangle { anchors.fill: parent; radius: Look.big; color: Look.panel; border { width: 2; color: Look.edge } MouseArea { anchors.fill: parent } }
}
