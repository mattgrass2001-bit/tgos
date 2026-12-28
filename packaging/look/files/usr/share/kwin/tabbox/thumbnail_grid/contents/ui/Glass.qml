// Whether KWin blurs what is behind the panel. Plasma always takes the glass inside KWin (blureffectwatcher.cpp of libplasma), also where nothing behind it is blurred.
import QtQuick
import org.kde.kwin as KWin

Item {
    id: glass
    property bool blurs: true
    function ask() {
        asks.call();
    }
    Component.onCompleted: ask()

    KWin.DBusCall {
        id: asks
        service: "org.kde.KWin"
        path: "/Effects"
        dbusInterface: "org.kde.kwin.Effects"
        method: "isEffectLoaded"
        arguments: ["blur"]
        onFinished: values => glass.blurs = values[0] === true
    }
}
