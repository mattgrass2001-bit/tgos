// One of several sheets in the same place: the one that comes fades in with a small movement, the one that goes is gone at once.
import QtQuick
import org.kde.kirigami as Kirigami

Item {
    id: sheet
    required property bool here
    property int fromSide: 0             // it comes from the side instead of from below
    width: parent.width
    height: parent.height
    visible: opacity > 0
    enabled: here
    opacity: here ? 1 : 0
    transform: Translate {
        x: sheet.here ? 0 : sheet.fromSide
        y: sheet.here || sheet.fromSide !== 0 ? 0 : 10
        Behavior on x { NumberAnimation { duration: Kirigami.Units.longDuration; easing.type: Easing.OutCubic } }
        Behavior on y { NumberAnimation { duration: Kirigami.Units.longDuration; easing.type: Easing.OutCubic } }
    }
    Behavior on opacity { NumberAnimation { duration: sheet.here ? Kirigami.Units.longDuration : Kirigami.Units.shortDuration / 2; easing.type: Easing.OutCubic } }
}
