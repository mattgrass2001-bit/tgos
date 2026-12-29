// Something goes on, and nobody knows how far it is: a third of the line goes to and fro.
import QtQuick
import org.kde.kirigami as Kirigami
import org.tgos.look

Item {
    id: line
    Rectangle {
        width: Math.round(line.width / 3)
        height: line.height
        radius: height / 2
        color: Kirigami.Theme.highlightColor
        SequentialAnimation on x {
            running: line.visible && line.Window.visibility !== Window.Hidden && !Standing.covered(line.Screen) && Kirigami.Units.longDuration > 1
            loops: Animation.Infinite
            NumberAnimation { from: 0; to: line.width - Math.round(line.width / 3); duration: 1000; easing.type: Easing.InOutSine }
            NumberAnimation { to: 0; duration: 1000; easing.type: Easing.InOutSine }
        }
    }
}
