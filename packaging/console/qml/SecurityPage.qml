// What the security dashboard says in its first line, in its own words.
import QtQuick

Page {
    id: page
    wait: !said
    note: !said ? "" : said.error ? qsTr("Open the security dashboard on the desktop.") : said.text
    rows: !said || said.error ? [] : [{ key: "state", text: said.title, icon: said.look === "pass" ? "shield-check" : "circle-alert" }]
    Component.onCompleted: ask("security", {}, answer => said = answer)
}
