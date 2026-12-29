// Opens console mode with KDE's own parts, and every page of its settings once: screens.py --kde. What Qt says about one of the files meanwhile is a fault. Nothing is pressed that changes something.
import QtQuick

Main {
    id: m
    trial: true
    property int n: 0
    property var seen: []
    Timer {
        interval: 400; repeat: true; running: true
        onTriggered: {
            const page = m.page === "settings" ? String(m.top.page) : "";
            if (page) { m.seen.push(page.replace(/_QML.*/, "")) }
            if (m.n++ === 0) { m.page = "settings"; return }
            if (m.seen.length === m.top.sections?.length) { console.warn("END", m.seen.join(" "), "windows", !!m.windowsItem, "notices", !!m.noticesItem); Qt.exit(m.windowsItem && m.noticesItem && m.seen.every(p => p) ? 0 : 1); return }
            if (page) { m.go(0, 1) }
        }
    }
}
