// Instead of a notice's sign, while somebody holds a controller's center button: a dial that fills up until console mode opens. It has the shape and the colors of the one that opens console mode
// (packaging/console/qml/dial.frag), from cold to hot, so one leads into the other. The hint `x-tgos-hold` says how long it takes, in milliseconds (tgos.console.button).
import QtQuick
import QtQuick.Shapes
import org.kde.kirigami as Kirigami

Item {
    id: dial
    required property int time
    property real full: 0                // 0 to 1
    readonly property color cold: Qt.rgba(0.14, 0.41, 0.90, 1)
    readonly property color warm: Qt.rgba(1.0, 0.62, 0.30, 1)
    readonly property color hot: Qt.rgba(1.0, 0.23, 0.10, 1)
    readonly property color heat: full < 0.55 ? between(cold, warm, full / 0.55) : between(warm, hot, (full - 0.55) / 0.45)
    function between(from: color, to: color, part: real): color { return Qt.rgba(from.r + (to.r - from.r) * part, from.g + (to.g - from.g) * part, from.b + (to.b - from.b) * part, 1) }
    implicitWidth: 44
    implicitHeight: 44
    NumberAnimation on full { from: 0; to: 1; duration: Math.max(1, dial.time) }

    component Arc: ShapePath {
        property real part: 1
        fillColor: "transparent"
        capStyle: ShapePath.RoundCap
        strokeWidth: 3
        PathAngleArc { centerX: dial.width / 2; centerY: dial.height / 2; radiusX: dial.width / 2 - 2; radiusY: radiusX; startAngle: 135; sweepAngle: 270 * part }          // three quarters of a circle, open below
    }
    Shape {
        anchors.fill: parent
        preferredRendererType: Shape.CurveRenderer
        Arc { strokeColor: Qt.alpha(Kirigami.Theme.textColor, 0.16) }
        Arc { strokeColor: dial.heat; part: Math.max(0.001, dial.full) }
    }
    Kirigami.Icon {
        anchors.centerIn: parent
        width: 22
        height: 22
        source: "input-gamepad-symbolic"
        color: Kirigami.Theme.textColor
        isMask: true
    }
}
