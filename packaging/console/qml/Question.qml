// One question in the middle of the screen with its answers side by side. The first answer is the one that changes nothing.
import QtQuick

Item {
    id: question
    property string title
    property string text
    property var answers: []             // [{text, icon, what}]
    property bool open: false
    property bool calm: false
    property bool held: false
    property int index: 0
    readonly property var hints: [{ button: "yes", text: alone ? answers[0]?.text ?? "" : qsTr("Select") }].concat(alone ? [] : [{ button: "no", text: qsTr("Back") }])
    property bool alone: false           // it has only one answer
    signal chosen(string what)

    function move(x: int, y: int): bool {
        if (!x || index + x < 0 || index + x >= answers.length) { return nudge.go(x, y) }
        index += x;
        return true;
    }
    function act(): void { chosen(answers[index].what) }
    onOpenChanged: if (open) { index = 0; word() }
    onAnswersChanged: { index = Math.min(index, Math.max(0, answers.length - 1)); Qt.callLater(word) }

    visible: opacity > 0
    opacity: show.value
    enabled: open
    Spring { id: show; target: question.open ? 1 : 0; response: Look.quick; calm: question.calm }
    Rectangle { anchors.fill: parent; color: "#b804060a"; MouseArea { anchors.fill: parent; onClicked: question.refuse() } }        // nothing behind a question can be pressed
    Rectangle {
        anchors.centerIn: parent
        width: list.count < 3 ? 960 : list.count * 266 + 84
        height: words.height + 100
        radius: Look.big
        color: Look.panel
        border { width: 2; color: Look.edge }
        scale: 0.96 + 0.04 * show.value
        transform: Translate { x: nudge.x; y: nudge.y }
        Accessible.role: Accessible.AlertMessage
        Accessible.name: question.title
        Column {
            id: words
            x: 50; y: 50
            width: parent.width - 100
            spacing: 34
            Column {
                width: parent.width
                spacing: 12
                Text { id: heading; width: parent.width; textFormat: Text.PlainText; wrapMode: Text.Wrap; horizontalAlignment: Text.AlignHCenter; maximumLineCount: 3; elide: Text.ElideRight; color: "white"; font { pixelSize: Look.large; weight: Font.DemiBold } }
                Text { id: detail; visible: text !== ""; width: parent.width; textFormat: Text.PlainText; wrapMode: Text.Wrap; horizontalAlignment: Text.AlignHCenter; maximumLineCount: 11; elide: Text.ElideRight; color: Look.mute; font.pixelSize: Look.plain }
            }
            Row {                        // all equally wide, from one side of the text to the other; one alone stands in the middle
                id: keys
                anchors.horizontalCenter: parent.horizontalCenter
                spacing: 16
                Repeater {
                    id: list
                    Key {
                        required property var modelData
                        required property int index
                        tall: true
                        width: list.count < 3 ? 422 : 250; height: 170
                        text: modelData.text
                        icon: modelData.icon
                        here: question.index === index
                        pressed: here && question.held
                        calm: question.calm
                        onClicked: if (here) { question.act() } else { question.index = index }
                    }
                }
            }
        }
    }
    function refuse(): void { nudge.go(1, 0) }
    Nudge { id: nudge; calm: question.calm }
    // while it fades out it keeps its words, also when what they were about is gone. That can happen in the same moment in which it closes, so what is new is read when all of it is done
    function word(): void { if (open) { heading.text = title; detail.text = text; list.model = answers } }
    onTitleChanged: Qt.callLater(word)
    onTextChanged: Qt.callLater(word)
}
