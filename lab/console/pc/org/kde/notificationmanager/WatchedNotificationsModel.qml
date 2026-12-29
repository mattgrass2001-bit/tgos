import QtQuick
import tgos.pc

ListModel {
    id: all
    function invokeAction(id: int, name: string): void { Pc.note("notice", id, name) }
    Component.onCompleted: Pc.notices = all
}
