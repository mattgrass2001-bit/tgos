import QtQuick
import tgos.pc

QtObject {
    enum Urgency { LowUrgency = 1, NormalUrgency = 2, CriticalUrgency = 4 }
    property bool showNotifications
    property bool showJobs
    Component.onCompleted: Pc.serves = true
    Component.onDestruction: Pc.serves = false
}
