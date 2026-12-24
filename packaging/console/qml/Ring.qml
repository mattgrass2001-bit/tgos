// Something is on its way.
import QtQuick
import QtQuick.Shapes

Item {
    id: ring
    property bool calm: false
    property color color: Look.text
    width: 36; height: 36
    Shape {
        id: arc
        anchors.fill: parent
        preferredRendererType: Shape.CurveRenderer
        ShapePath { strokeColor: ring.color; strokeWidth: 4; fillColor: "transparent"; capStyle: ShapePath.RoundCap; PathAngleArc { centerX: 18; centerY: 18; radiusX: 16; radiusY: 16; startAngle: 0; sweepAngle: 270 } }
        RotationAnimator on rotation { running: ring.visible; from: 0; to: 360; duration: ring.calm ? 2400 : 800; loops: Animation.Infinite }
    }
}
