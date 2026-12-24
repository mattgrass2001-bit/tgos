// Something is on its way: a small turning mark.
import QtQuick
import org.kde.kirigami as Kirigami

Kirigami.Icon {
    id: mark
    implicitWidth: 16
    implicitHeight: 16
    roundToIconSize: false
    source: "process-working-symbolic"
    RotationAnimator on rotation {
        running: mark.visible && Kirigami.Units.longDuration > 1
        loops: Animation.Infinite
        from: 0; to: 360
        duration: 1000
    }
}
