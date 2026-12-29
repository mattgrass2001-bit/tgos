import QtQuick

Page {
    id: page
    wait: !said
    note: !said ? "" : words(said)
    rows: !said ? [] : said.error ? [there] : [{ key: "version", text: qsTr("Version"), icon: "download", value: said.running }].concat(said.ready || said.other ? [{ key: "restart", text: said.ready ? qsTr("Restart to update") : qsTr("Restart"), icon: "rotate-ccw", act: () => host.restart() }] : [], said.look || said.held || said.off ? [there] : [])
    readonly property var there: ({ key: "desktop", text: qsTr("Go to the desktop"), icon: "monitor", act: () => host.desktop() })         // where the dashboard is

    function words(said: var): string {
        if (said.error || said.look) { return qsTr("Open the security dashboard on the desktop to see what’s going on.") }
        if (said.ready) { return qsTr("Restart when you’re ready. It takes about a minute.") }
        if (said.other) { return said.after }
        if (said.held) { return qsTr("Updates are on hold, so this PC stays on this version. The security dashboard on the desktop says how to get them again.") }
        if (said.busy) { return qsTr("Checking for updates. You can keep playing.") }       // it runs every day, and most days it finds nothing
        return said.off ? qsTr("Automatic updates are off, so nothing new comes by itself. The security dashboard on the desktop says how to turn them on.") : qsTr("Updates arrive by themselves.");
    }
    Component.onCompleted: ask("updates", {}, answer => said = answer)
    Timer { interval: 15000; repeat: true; running: !!page.said?.busy && !!page.host?.active; onTriggered: page.ask("updates", {}, answer => { if (!answer.error) { page.said = answer } }) }
}
