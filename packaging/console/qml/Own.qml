// The icon of a program, as large as somebody wants it on the sheet. KDE draws it in the screen's own points, so it is sharp.
import QtQuick

Item {
    id: own
    property var icon: null              // as KDE has it: a name, a file or a drawing
    property real size: 36
    readonly property bool there: !!load.item?.valid
    readonly property bool waits: load.status === Loader.Loading
    width: size; height: size
    Loader { id: load; visible: own.there; anchors.centerIn: parent; width: own.size * Look.scale; height: width; scale: 1 / Look.scale; active: !!own.icon; source: "Icon.qml"; onLoaded: item.source = Qt.binding(() => own.icon) }
}
