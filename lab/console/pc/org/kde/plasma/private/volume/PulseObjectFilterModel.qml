import QtQuick
import tgos.pc

ListModel {
    id: all
    property var sourceModel
    property bool filterOutInactiveDevices
    property bool filterVirtualDevices
    Component.onCompleted: { if (!filterVirtualDevices) { for (const s of Pc.sounds) { all.append({ PulseObject: s }) } } }
}
