pragma Singleton
import QtQuick
import tgos.pc

QtObject {
    id: bus
    property Component answer: QtObject { property bool isFinished: false; property bool isError: false; property var error; property var value; signal finished() }
    function asyncCall(to: var): var {
        const reply = answer.createObject(bus), said = Pc.call(to);
        if (said) {                      // null: nobody answers
            Qt.callLater(() => { reply.isError = !!said.fails; reply.error = { message: said.fails ?? "" }; reply.value = JSON.stringify(said); reply.isFinished = true; reply.finished() });
        }
        return reply;
    }
}
