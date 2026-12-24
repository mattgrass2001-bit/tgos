// The day, and below it the time: the only big letters of the system
import QtQuick
import org.kde.kirigami as Kirigami
import "day.js" as Day

Column {
    id: clock
    property date now: new Date()
    spacing: 0
    Accessible.role: Accessible.StaticText
    Accessible.name: hours.text + ", " + day.text

    // at the start of the next minute, and again soon if the clock was set in between
    Timer {
        interval: Math.max(50, Math.min(5000, 60000 - (Date.now() % 60000) + 10))
        running: clock.visible
        repeat: true
        triggeredOnStart: true
        onTriggered: { const now = new Date(); if (now.getMinutes() !== clock.now.getMinutes() || Math.abs(now - clock.now) > 60000) { clock.now = now } interval = Math.max(50, Math.min(5000, 60000 - (Date.now() % 60000) + 10)) }
    }

    Text {
        id: day
        anchors.horizontalCenter: parent.horizontalCenter
        text: clock.now.toLocaleDateString(Qt.locale(), Day.withoutYear(Qt.locale().dateFormat(Locale.LongFormat)))
        textFormat: Text.PlainText
        color: Kirigami.Theme.textColor
        font { family: Kirigami.Theme.defaultFont.family; pointSize: Kirigami.Theme.defaultFont.pointSize * 1.35; weight: Font.DemiBold }
        renderType: Text.NativeRendering
    }
    Text {
        id: hours
        anchors.horizontalCenter: parent.horizontalCenter
        text: Day.time(clock.now.toLocaleTimeString(Qt.locale(), Locale.ShortFormat), [Qt.locale().amText, Qt.locale().pmText])
        textFormat: Text.PlainText
        color: Kirigami.Theme.textColor
        font { family: Kirigami.Theme.defaultFont.family; pointSize: Kirigami.Theme.defaultFont.pointSize * 6.4; weight: Font.DemiBold; features: { "tnum": 1 } }
        renderType: Text.NativeRendering
    }
}
