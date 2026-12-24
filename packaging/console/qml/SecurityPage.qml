// What the security dashboard says in its first line. What it asks to press is only there.
import QtQuick

Page {
    id: page
    wait: !said
    note: !said ? "" : !said.error && said.look === "pass" ? said.text : qsTr("The security dashboard on the desktop says what to do.")
    rows: !said || said.error ? [] : [{ key: "state", text: said.title, icon: said.look === "pass" ? "shield-check" : "circle-alert" }]
    Component.onCompleted: ask("security", {}, answer => said = answer)
}
