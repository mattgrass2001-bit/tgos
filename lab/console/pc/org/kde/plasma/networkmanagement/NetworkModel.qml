import QtQuick
import tgos.pc

ListModel {
    id: all
    Component.onCompleted: Pc.networks = all
}
