// A soft darkness behind words that stand on a picture, so that they can be read on any picture that somebody chooses. The rest of the picture stays as it is
import QtQuick
import QtQuick.Shapes
import org.kde.kirigami as Kirigami

Shape {
    id: shade
    property Item around
    property real wide: 260              // how far from the middle the words reach
    property real high: 90
    property real strength: 1
    readonly property color dark: Qt.darker(Kirigami.Theme.backgroundColor, 5)
    function at(part: real): color { return Qt.alpha(dark, part * strength) }

    // a circle, pressed flat: 2.6 times as far as the words reach it has faded away
    width: 2 * wide * 2.6
    height: width
    x: around ? around.x + (around.width - width) / 2 : 0
    y: around ? around.y + (around.height - height) / 2 : 0
    transform: Scale { origin.y: shade.height / 2; yScale: shade.high / shade.wide }
    opacity: around?.opacity ?? 1

    ShapePath {
        strokeWidth: -1
        fillGradient: RadialGradient {
            centerX: shade.width / 2; centerY: centerX; centerRadius: centerX
            focalX: centerX; focalY: centerX
            GradientStop { position: 0; color: shade.at(0.62) }
            GradientStop { position: 0.4; color: shade.at(0.57) }
            GradientStop { position: 0.6; color: shade.at(0.34) }
            GradientStop { position: 0.8; color: shade.at(0.1) }
            GradientStop { position: 1; color: shade.at(0) }
        }
        PathRectangle { width: shade.width; height: shade.width }
    }
}
