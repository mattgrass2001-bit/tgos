import QtQuick
import tgos.pc

QtObject {
    id: watcher
    property int busType
    property string service
    property string path
    property string iface
    Component.onCompleted: Pc.watchers = Pc.watchers.concat(watcher)
    Component.onDestruction: Pc.watchers = Pc.watchers.filter(w => w !== watcher)
}
