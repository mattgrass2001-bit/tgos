// Something is on its way: a small turning mark.
import QtQuick
import org.kde.kirigami as Kirigami

Kirigami.Icon {
    id: mark
    implicitWidth: 16
    implicitHeight: 16
    roundToIconSize: false
    source: "process-working-symbolic"
    NumberAnimation on rotation {            // not an Animator: those run too fast on a screen that is quicker than the first one
        running: mark.visible && mark.Window.visibility !== Window.Hidden && !Standing.covered(mark.Screen) && Kirigami.Units.longDuration > 1
        loops: Animation.Infinite
        from: 0; to: 360
        duration: 1000
    }
}
