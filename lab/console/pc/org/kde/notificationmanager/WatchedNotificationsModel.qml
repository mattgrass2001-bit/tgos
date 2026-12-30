import QtQuick
import tgos.pc

ListModel {
    id: all
    function invokeAction(id: int, name: string): void { Pc.note("notice", id, name) }
    function invokeDefaultAction(id: int): void { Pc.note("notice", id, "default") }
    Component.onCompleted: Pc.notices = all
}
