pragma Singleton
import QtQuick
import tgos.pc

QtObject {
    id: bus
    property Component answer: QtObject { property bool isFinished: false; property bool isError: false; property var error; property var value; signal finished() }
    function asyncCall(to: var): var {
        const reply = answer.createObject(bus), said = Pc.call(to);
        if (said !== null) {                    // null: nobody answers
            const held = Pc.held, later = held ? then => held.push(then) : to.member === "getWindowInfo" ? then => Qt.callLater(() => Qt.callLater(then)) : Qt.callLater;          // KWin answers after the window is in the list
            later(() => { reply.isError = !!said.fails; reply.error = { message: said.fails ?? "" }; reply.value = to.member === "Ask" ? JSON.stringify(said) : said; reply.isFinished = true; reply.finished() });
        }
        return reply;
    }
}
