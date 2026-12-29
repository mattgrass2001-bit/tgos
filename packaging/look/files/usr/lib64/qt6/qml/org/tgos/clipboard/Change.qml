// The text of an entry in a field. Saved, it takes the place of the old one and is on the clipboard
import QtQuick
import QtQuick.Templates as T
import org.kde.kirigami as Kirigami
import org.tgos.look

Page {
    id: page
    property real room: 600
    property bool titled: true
    property string old: ""              // the name of the entry. Not the entry itself: KDE keeps twenty, and what somebody writes here is still there when that one is gone
    property string before: ""
    readonly property bool unsaved: old !== "" && field.text !== before
    signal back
    signal saved(string old, string text)

    fromSide: 24
    implicitHeight: Math.min(room, ground.y + Math.max(100, field.implicitHeight + 4) + 8 + 36)

    function begin(model: var): void {
        old = model.uuid;
        before = model.display;
        field.text = before;
        field.cursorPosition = field.length;
    }
    function take(): void { field.forceActiveFocus() }
    function leave(): void { old = ""; back() }
    function save(): void {
        if (!unsaved) { leave(); return }
        if (field.text === "") { return }
        const name = old, text = field.text;
        old = "";
        saved(name, text);
    }
    Keys.onEscapePressed: leave()
    Shortcut { sequences: [StandardKey.Save]; enabled: page.here; onActivated: page.save() }

    Head { id: head; width: parent.width; visible: page.titled; title: Say.it(i18nd("klipper", "Edit contents")); onBack: page.leave() }

    Rectangle {
        id: ground
        anchors { left: parent.left; right: parent.right; top: head.bottom; topMargin: page.titled ? 4 : 0 }
        height: Math.min(Math.max(100, field.implicitHeight + 4), page.height - y - 44)
        radius: 8
        color: Qt.alpha(Kirigami.Theme.textColor, 0.07)
        border { width: field.activeFocus ? 2 : 1; color: field.activeFocus ? Kirigami.Theme.highlightColor : Qt.alpha(Kirigami.Theme.textColor, 0.14) }
    }
    Flickable {
        id: view
        anchors { fill: ground; margins: 2 }
        contentHeight: field.height
        interactive: contentHeight > height + 1
        acceptedButtons: Qt.NoButton                 // the pointer marks text
        boundsBehavior: Flickable.StopAtBounds
        clip: true
        onHeightChanged: {                           // the page gets its height last, and the place for writing stays in sight
            const place = field.cursorRectangle;
            if (place.y + place.height + 8 > contentY + height) { contentY = Math.max(0, place.y + place.height + 8 - height) }
        }
        T.TextArea.flickable: T.TextArea {
            id: field
            padding: 8
            implicitHeight: contentHeight + 16
            textFormat: TextEdit.PlainText
            wrapMode: TextEdit.Wrap
            color: Kirigami.Theme.textColor
            selectionColor: Kirigami.Theme.highlightColor
            selectedTextColor: Kirigami.Theme.highlightedTextColor
            font: Kirigami.Theme.defaultFont
            renderType: Text.NativeRendering
            selectByMouse: true
            Accessible.name: Say.it(i18nd("klipper", "Edit contents"))
            // as in KDE's own: Enter saves, and with Shift it makes a new line
            Keys.onPressed: event => {
                if ((event.key === Qt.Key_Return || event.key === Qt.Key_Enter) && !(event.modifiers & Qt.ShiftModifier)) { page.save(); event.accepted = true }
            }
        }
    }
    Bar { view: view }

    Row {
        id: foot
        anchors { right: parent.right; top: ground.bottom; topMargin: 8 }
        spacing: 6
        Push { framed: true; text: i18ndc("plasma_shell_org.kde.plasma.desktop", "@action:button", "Cancel"); onClicked: page.leave() }
        Push { filled: true; enabled: page.unsaved && field.text !== ""; text: i18ndc("kcm_pulseaudio", "@action save changes", "Save"); onClicked: page.save() }
    }
}
