// Typing with a controller. A keyboard that is plugged in types here too.
import QtQuick

Item {
    id: typing
    property var request: null           // {title, secret, least, most, done(text)}
    property bool open: false
    property bool calm: false
    property bool held: false
    property string text
    property string title
    property bool secret: false
    property bool plain: false           // the password can be read
    property int least: 1
    property int most: 64
    property int shift: 0                // 0 small, 1 the next letter, 2 all of them
    property bool signs: false
    property int line: 1
    property int column: 0
    readonly property bool fits: text.length >= least && text.length <= most
    readonly property var letters: signs ? ["`~€£¥§°…–—", "!@#$%^&*()", "-_=+[]{}\\|", ";:'\"<>,.?/"] : ["1234567890", "qwertyuiop", "asdfghjkl-", "zxcvbnm._@"]
    readonly property var lines: letters.map(l => [...l].map(c => ({ text: shift ? c.toUpperCase() : c, wide: 1 }))).concat([[{ what: "shift", icon: "arrow-big-up", wide: 1 }, { what: "signs", text: signs ? "abc" : "#+=", wide: 1 },
        { what: "space", text: qsTr("Space"), button: "more", wide: secret ? 4 : 5 }].concat(secret ? [{ what: "see", icon: "eye", wide: 1 }] : [], [{ what: "drop", icon: "delete", button: "cross", wide: 1 }, { what: "done", text: qsTr("Done"), button: "start", wide: 2 }])])
    readonly property var hints: [{ button: "no", text: qsTr("Cancel") }]           // the others stand on the keys
    signal chosen(string text)

    onOpenChanged: if (open) { title = request.title; secret = !!request.secret; least = request.least ?? 1; most = request.most ?? 64; text = ""; plain = false; shift = 0; signs = false; line = 1; column = 0 }

    function middle(l: int, c: int): real { let x = 0; for (let i = 0; i < c; i++) { x += lines[l][i].wide } return x + lines[l][c].wide / 2 }
    function move(x: int, y: int): bool {
        if (x) {
            if (column + x < 0 || column + x >= lines[line].length) { return nudge.go(x, 0) }
            column += x;
            return true;
        }
        if (line + y < 0 || line + y >= lines.length) { return nudge.go(0, y) }
        const at = middle(line, column);
        line += y;
        let best = 0;
        for (let i = 1; i < lines[line].length; i++) { if (Math.abs(middle(line, i) - at) < Math.abs(middle(line, best) - at) - 0.01) { best = i } }
        column = best;
        return true;
    }
    function add(what: string): bool {
        if (text.length + what.length > most) { return nudge.go(1, 0) }
        text += what;
        if (shift === 1) { shift = 0 }
        glimpse.restart();
        return true;
    }
    function drop(): bool { if (text === "") { return nudge.go(-1, 0) } text = text.slice(0, -1); glimpse.stop(); return true }
    function finish(): bool { if (!fits) { return nudge.go(1, 0) } chosen(text); return true }
    function act(): void {
        const key = lines[line][column];
        if (!key.what) { add(key.text) }
        else if (key.what === "shift") { shift = (shift + 1) % 3 }
        else if (key.what === "signs") { signs = !signs; shift = 0 }
        else if (key.what === "space") { add(" ") }
        else if (key.what === "see") { plain = !plain }
        else if (key.what === "drop") { drop() }
        else { finish() }
    }
    Timer { id: glimpse; interval: 1200 }        // the letter that was typed last can be read for a moment

    visible: show.value > 0
    enabled: open
    Spring { id: show; target: typing.open ? 1 : 0; response: Look.slow; calm: typing.calm }
    Rectangle { anchors.fill: parent; color: "#b804060a"; opacity: show.value; MouseArea { anchors.fill: parent; onClicked: typing.refuse() } }
    Rectangle {
        id: board
        readonly property int unit: 128
        anchors { horizontalCenter: parent.horizontalCenter; bottom: parent.bottom; bottomMargin: 128 }
        width: 10 * unit + 60
        height: keys.y + keys.height + 34
        radius: Look.big
        color: Look.panel
        border { width: 2; color: Look.edge }
        opacity: show.value
        transform: Translate { x: nudge.x; y: 70 * (1 - show.value) + nudge.y }
        Words { id: head; x: 40; y: 30; width: parent.width - 80 - (short_.visible ? short_.width + 24 : 0); text: typing.title; textFormat: Text.PlainText; elide: Text.ElideRight; maximumLineCount: 1; color: Look.text; size: Look.plain }
        Words { id: short_; visible: !typing.fits && typing.least > 1; anchors { right: parent.right; rightMargin: 40; baseline: head.baseline } text: qsTr("At least %1 characters").arg(typing.least); color: Look.mute; size: Look.small }        // why Done is gray
        Rectangle {
            id: field
            anchors { left: parent.left; right: parent.right; top: head.bottom; leftMargin: 36; rightMargin: 36; topMargin: 18 }
            height: 92
            radius: Look.key
            color: "#14ffffff"
            clip: true
            border { width: 2; color: Look.edge }
            Accessible.role: Accessible.EditableText
            Accessible.name: typing.title
            Accessible.passwordEdit: typing.secret
            Row {
                x: Math.min(26, field.width - width - 26)
                anchors.verticalCenter: parent.verticalCenter
                spacing: 4
                Words { text: !typing.secret || typing.plain ? typing.text : "•".repeat(Math.max(0, typing.text.length - 1)) + (glimpse.running ? typing.text.slice(-1) : typing.text ? "•" : ""); textFormat: Text.PlainText; color: "white"; size: Look.large }
                Rectangle { width: 3; height: 48; anchors.verticalCenter: parent.verticalCenter; color: Look.active }
            }
        }
        Column {
            id: keys
            x: 30
            anchors { top: field.bottom; topMargin: 24 }
            spacing: 10
            Repeater {
                model: typing.lines.length
                Row {
                    id: strip
                    required property int index
                    Repeater {
                        model: typing.lines[strip.index].length
                        Item {
                            id: place
                            required property int index
                            readonly property var key: typing.lines[strip.index]?.[index] ?? ({ text: "", wide: 1 })
                            readonly property bool here: typing.line === strip.index && typing.column === index
                            readonly property bool on: key.what === "shift" && typing.shift > 0 || key.what === "see" && typing.plain
                            width: board.unit * key.wide; height: 84
                            z: here ? 1 : 0
                            opacity: key.what === "done" && !typing.fits ? 0.4 : 1
                            Accessible.role: Accessible.Button
                            Accessible.name: key.text ?? key.what
                            Spring { id: push; readonly property bool down: place.here && (typing.held || press.down); target: down ? 1 : 0; response: down ? Look.press : Look.quick; calm: typing.calm }
                            Rectangle {
                                id: cap
                                anchors { fill: parent; margins: 5; topMargin: 0; bottomMargin: 0 }
                                radius: Look.key
                                scale: (place.here ? 1.06 : 1) * (1 - 0.07 * push.value)
                                color: place.here ? "white" : place.on ? "#4d7db4ff" : place.key.what ? "#0fffffff" : "#1affffff"
                                Line { visible: !!place.key.icon; anchors.centerIn: parent; name: place.key.icon ?? ""; color: place.here ? Look.ink : Look.text }
                                Words { visible: !place.key.icon; anchors.centerIn: parent; text: place.key.text ?? ""; textFormat: Text.PlainText; color: place.here ? Look.ink : Look.text; inside: cap.scale; size: place.key.what ? Look.plain : Look.large - 8 }
                                Rectangle { visible: typing.shift === 2 && place.key.what === "shift"; anchors { horizontalCenter: parent.horizontalCenter; bottom: parent.bottom; bottomMargin: 10 } width: 26; height: 4; radius: 2; color: place.here ? Look.ink : "white" }
                                Sign { visible: !!place.key.button; anchors { right: parent.right; top: parent.top; rightMargin: 10; topMargin: 8 } button: place.key.button ?? ""; color: place.here ? Look.inkMute : Look.mute; inside: cap.scale; size: 20 }
                            }
                            Press { id: press; onPointed: { typing.line = strip.index; typing.column = place.index } onClicked: typing.act() }
                        }
                    }
                }
            }
        }
    }
    function refuse(): void { nudge.go(1, 0) }
    Nudge { id: nudge; calm: typing.calm }
}
