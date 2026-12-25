// Cuts the corners off what is in it: pictures of other programs come with square ones
import QtQuick
import QtQuick.Effects

Item {
    id: round
    property real radius: 8
    property bool cut: true
    layer.enabled: cut && GraphicsInfo.api !== GraphicsInfo.Software       // that one draws no effects: the corners are square there
    layer.smooth: true
    layer.effect: MultiEffect {
        maskEnabled: true
        maskThresholdMin: 0.5
        maskSpreadAtMin: 1
        maskSource: mask
    }
    Item {
        id: mask
        anchors.fill: parent
        layer.enabled: round.layer.enabled
        layer.smooth: true
        visible: false
        Rectangle { anchors.fill: parent; radius: round.radius }
    }
}
