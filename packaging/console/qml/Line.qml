// A line drawing in one color, sharp at every size.
import QtQuick
import QtQuick.Shapes
import "lines.js" as Lines

Item {
    id: line
    property string name
    property color color: Look.text
    property real size: 36
    width: size
    height: size
    Shape {
        width: 24; height: 24
        scale: line.size / 24
        transformOrigin: Item.TopLeft
        preferredRendererType: Shape.CurveRenderer
        ShapePath { strokeColor: line.color; strokeWidth: 1.75; fillColor: "transparent"; capStyle: ShapePath.RoundCap; joinStyle: ShapePath.RoundJoin; PathSvg { path: Lines.of[line.name] ?? "" } }
    }
}
