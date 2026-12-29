import QtQuick
import tgos.pc

ListModel {
    id: all
    property var sourceModel
    Component.onCompleted: Pc.networks = all
}
