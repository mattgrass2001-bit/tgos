// What the security dashboard says in its first line, and the names of what it wants somebody to look at, in the text below, which can take two lines for one. What it asks to press is only there.
import QtQuick

Page {
    id: page
    wait: !said
    note: !said ? "" : words(said)
    rows: !said ? [] : (said.error ? [] : [first(said.title)]).concat(said.error || said.look !== "pass" || said.attention.length ? [{ key: "desktop", text: qsTr("Go to the desktop"), icon: "monitor", act: () => host.desktop() }] : [])

    function first(title: string): var {       // a line is as long as the card, and the end of a longer one can't be seen
        const [what, when] = title.split(/ (?=when it was last checked$)/);
        return { key: "state", text: what, about: when ?? "", icon: said.look === "pass" ? "shield-check" : "circle-alert" };
    }

    function words(said: var): string {
        const there = qsTr("The security dashboard on the desktop says what to do.");
        if (said.error) { return there }
        const found = said.attention.slice(0, 5).map(title => "•  " + title), more = said.attention.length - found.length;
        return [said.look === "pass" && said.text, ...found, more > 0 && qsTr("And %1 more.").arg(more), (said.look !== "pass" || found.length > 0) && there].filter(t => t).join("\n");
    }
    Component.onCompleted: ask("security", {}, answer => said = answer)
}
