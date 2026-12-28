// Whether a file that a job has made is still there. The type comes with KDE's notification item, so this file is only loaded where it is needed.
import QtQuick
import plasma.applet.org.kde.plasma.notifications as Kde

QtObject {
    id: made
    property url url
    readonly property bool there: file.busy || file.error === 0
    readonly property Kde.FileInfo file: Kde.FileInfo { url: made.url }
}
