import QtQuick
import tgos.pc

QtObject {
    property int busType
    property string watchedService
    readonly property bool registered: watchedService === "org.tgos.ConsoleService" ? Pc.service : watchedService !== "org.freedesktop.Notifications" || Pc.plasma
}
