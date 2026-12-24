import QtQuick

Page {
    id: page
    wait: !said
    note: !said ? "" : said.error || said.look ? qsTr("Open the security dashboard on the desktop to see what’s going on.") : said.ready ? qsTr("Restart when you’re ready. It takes about a minute.") : said.busy ? qsTr("A new version is on its way. You can keep playing.") : qsTr("Updates arrive by themselves.")
    rows: !said || said.error ? [] : [{ key: "version", text: qsTr("Version"), icon: "download", value: said.running }].concat(said.ready ? [{ key: "restart", text: qsTr("Restart to update"), icon: "rotate-ccw", value: "", opens: true, act: () => host.power() }] : [])
    Component.onCompleted: ask("updates", {}, answer => said = answer)
}
