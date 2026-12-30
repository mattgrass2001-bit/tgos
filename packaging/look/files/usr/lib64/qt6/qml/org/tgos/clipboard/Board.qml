// What was copied, the newest first, with a search above it. Behind an entry are two pages in the same place: its code for a phone's camera, and a field to change its text.
// The tray's sign and the pop-up of Meta+V both show this. The search keeps the keyboard all the time, and the arrow keys move a mark of the list's own: typing always searches.
import QtQuick
import org.kde.kirigami as Kirigami
import org.kde.kitemmodels as Models
import org.kde.kquickcontrolsaddons as Extra
import org.tgos.look
import "../notices/words.js" as Words

FocusScope {
    id: board

    required property var history        // KDE's list
    property bool titled: true           // it has a title line. In the tray, the tray draws that one, with what is said here
    readonly property string title: page === "code" ? Say.it(i18nd("klipper", "QR Code")) : page === "change" ? Say.it(i18nd("klipper", "Edit contents")) : i18nd("kwin", "Clipboard")
    property bool marks: false           // it was opened by a key, so the first entry is marked at once
    property real tall: 1080             // the screen
    // Half of it, as KDE's own: the twenty entries that KDE keeps would fill all of it each time
    readonly property real room: Math.max(316, Math.round(tall / 2)) - 16
    property real least: 0               // and how low, where the window can't grow for a page
    property string page: "list"
    signal done                          // something was chosen, or there is nothing more to go back from

    readonly property int kinds: Qt.UserRole + 3
    readonly property int names: Qt.UserRole + 1
    readonly property bool empty: history.sourceCount === 0
    readonly property bool secret: history.sourceModel.hasPassword
    readonly property real middle: Math.max(20, 10 + letters.height / 2)         // of an entry's first line, for the signs at its end
    FontMetrics { id: letters; font: Kirigami.Theme.defaultFont }
    property string now: ""              // which entry is on the clipboard

    property bool awake: false           // the pointer has moved. A window that opens under a resting one, or a list that the keys move below it, must not follow it
    property bool stirs: false           // an entry comes, goes or moves, and the others make room. What a search leaves out just isn't there

    // As high as what is in it. It gets no lower while it is open: the entry under the pointer would become another one
    readonly property real natural: page === "code" ? code.implicitHeight : page === "change" ? change.implicitHeight : list.y + (list.count > 0 ? list.contentHeight : 40)
    property real high: 0
    onNaturalChanged: high = open ? Math.max(high, natural) : natural
    property bool open: false
    implicitWidth: Math.round(340 * Math.max(1, Kirigami.Theme.defaultFont.pointSize / 10)) - 16
    implicitHeight: Math.min(room, Math.max(empty ? 0 : least, high))

    // before it is on the screen
    function appear(): void {
        if (!change.unsaved) { page = "list" }
        search.text = "";
        history.starredOnly = false;
        awake = false;
        stirs = false;
        look();
        list.forceLayout();
        list.positionViewAtBeginning();
        list.currentIndex = marks && list.count > 0 ? 0 : -1;
        high = natural;
        if (page === "list") { search.forceActiveFocus() } else { change.take() }
    }

    function go(page: string): void {
        board.page = page;
        if (page === "list") { search.forceActiveFocus() } else if (page === "change") { change.take() } else { code.take() }
    }
    function hit(): void { if (search.asked !== "") { list.currentIndex = list.count > 0 ? 0 : -1 } }
    function first(): Item { search.text = ""; list.forceLayout(); return list.itemAtIndex(0) }
    function choose(entry: Item): void {
        if (!entry) { return }
        if (secret) { history.sourceModel.clearSecret() }       // else KDE goes on saying that the secret is there
        stirs = true;
        history.moveToTop(entry.uuid);
        done();
    }
    function remove(entry: Item): void {
        if (!entry) { return }
        const row = entry.index, marked = row === list.currentIndex;
        stirs = true;
        history.remove(entry.uuid);
        list.forceLayout();                                      // the next one is there at once, also for the pointer
        if (marked) { mark(Math.min(row, list.count - 1)) }
        if (!search.activeFocus) { back() }
    }
    // In KDE's own list: a search leaves the entry out as soon as it has the new text. KDE keeps no text twice, so one that is there already takes the place of the changed entry
    function exchange(old: string, text: string): void {
        const all = history.sourceModel, rows = [...Array(all.rowCount()).keys()], name = row => all.data(all.index(row, 0), names);
        const row = rows.find(i => name(i) === old), twin = rows.find(i => all.data(all.index(i, 0), Qt.DisplayRole) === text);
        stirs = true;
        if (twin !== undefined) {
            const same = name(twin);
            history.moveToTop(same);
            if (name(0) === same) { history.remove(old) }
        } else if (row !== undefined) {
            all.setData(all.index(row, 0), text, Qt.DisplayRole);
            history.moveToTop(name(row));
        } else {
            system.content = text;                               // as many others were copied since, so it's a new one
        }
    }
    function back(): void { search.forceActiveFocus() }
    function clear(): void {
        stirs = true;
        history.clearHistory();
        search.text = "";
        go("list");
        list.forceLayout();
        Qt.callLater(() => high = natural);
    }
    function showCode(entry: Item): void { if (entry?.codable) { code.text = entry.model.display; go("code") } }
    function showChange(entry: Item): void { if (entry?.changeable) { change.begin(entry.model); go("change") } }

    // KDE keeps no pictures unless it's told to. Then the newest entry isn't what the next Ctrl+V pastes
    Extra.Clipboard { id: system }
    function look(): void {
        const all = history.sourceModel, top = all.index(0, 0), kept = system.formats.some(f => f.startsWith("text/")) || !system.formats.some(f => /^image\/|qt-image$/.test(f));
        now = all.rowCount() > 0 && !secret && (kept || all.data(top, kinds) === 4) ? all.data(top, names) : "";
    }
    onSecretChanged: Qt.callLater(look)
    Connections { target: system; function onContentChanged() { Qt.callLater(board.look) } }
    Connections { target: board.history; function onCurrentTextChanged() { Qt.callLater(board.look) } }
    Component.onCompleted: look()

    // a file's name as somebody reads it, and not "%C3%9Cbersicht"
    function readable(text: string): string {
        try { return decodeURIComponent(text) } catch (error) { return text }
    }
    // Only the beginning of a text: through many megabytes at each letter, the desktop would stand still. What was replaced before KDE had read it is an entry without a text
    function finds(asked: string): var {
        const all = history;
        return row => {
            const at = all.index(row, 0), text = String(all.data(at, Qt.DisplayRole) ?? "").slice(0, 200000);
            return (text !== "" || all.data(at, kinds) === 4) && (text.startsWith("file:") ? readable(text) : text).toLowerCase().includes(asked);
        };
    }
    Models.KSortFilterProxyModel {
        id: found
        sourceModel: board.history
        filterRowCallback: board.finds(search.asked)
    }

    // letters that are typed while a button has the keyboard belong to the search
    Keys.onPressed: event => {
        if (page !== "list" || search.activeFocus) {
            if (event.key === Qt.Key_Escape && page !== "list") { go("list"); event.accepted = true }
            return;
        }
        event.accepted = true;
        if (event.key === Qt.Key_Escape) {
            search.forceActiveFocus();
        } else if (event.key === Qt.Key_Down || event.key === Qt.Key_Up) {
            search.forceActiveFocus();
            step(event.key === Qt.Key_Down ? 1 : -1);
        } else if (event.key === Qt.Key_Delete) {
            search.forceActiveFocus();
            if (!event.isAutoRepeat) { remove(list.currentItem) }
        } else if (event.text.length > 0 && event.text > " " && !(event.modifiers & (Qt.ControlModifier | Qt.AltModifier | Qt.MetaModifier))) {
            search.forceActiveFocus();
            search.insert(search.length, event.text);
        } else {
            event.accepted = false;
        }
    }
    function step(by: int): void { mark(Math.max(0, Math.min(list.count - 1, list.currentIndex + by))) }
    function mark(row: int): void {
        if (list.count === 0) { return }
        awake = false;
        list.currentIndex = row;
        list.positionViewAtIndex(row, ListView.Contain);
        // the keyboard stays in the search, so a screen reader has to be told what the arrow keys chose
        search.Accessible.announce(list.currentItem?.name ?? "", Accessible.Assertive);
    }

    Page {
        here: board.page === "list"

        Item {
            id: head
            width: parent.width
            height: board.titled ? 36 : 0
            visible: board.titled
            Title {
                anchors { left: parent.left; leftMargin: 10; right: buttons.left; verticalCenter: parent.verticalCenter }
                text: i18nd("kwin", "Clipboard")
                horizontalAlignment: Text.AlignLeft
            }
            Row {
                id: buttons
                anchors.right: parent.right
                Push {
                    visible: board.history.starredCount > 0
                    iconName: "starred-symbolic"
                    iconSize: 16
                    text: Say.it(i18nd("klipper", "Starred Only"))
                    checkable: true
                    open: board.history.starredOnly
                    checked: open
                    onClicked: board.history.starredOnly = !board.history.starredOnly
                }
                Push {
                    visible: !board.empty        // with only starred ones left it keeps its place, or the star would come below the pointer
                    enabled: board.history.sourceCount > board.history.starredCount
                    text: Words.of(Qt.locale().name).clear
                    Accessible.name: i18nd("plasma_applet_org.kde.plasma.clipboard", "Clear History")
                    onClicked: board.clear()
                }
            }
        }

        Field {
            id: search
            readonly property string asked: text.trim().toLowerCase()
            anchors { top: head.bottom; topMargin: board.titled ? 4 : 0 }
            width: parent.width
            visible: !board.empty
            leftPadding: Application.layoutDirection === Qt.RightToLeft ? 38 : 36
            rightPadding: Application.layoutDirection === Qt.RightToLeft ? 36 : 38
            horizontalAlignment: TextInput.AlignLeft
            placeholderText: i18nd("libplasma6", "Search")
            inputMethodHints: Qt.ImhNoPredictiveText
            // one ring, at the place that Enter would press
            background: Rectangle {
                readonly property bool ring: search.activeFocus && list.currentIndex < 0
                radius: 8
                color: Qt.alpha(Kirigami.Theme.textColor, 0.07)
                border { width: ring ? 2 : 1; color: ring ? Kirigami.Theme.highlightColor : Qt.alpha(Kirigami.Theme.textColor, 0.14) }
            }
            onAskedChanged: {
                board.stirs = false;
                list.positionViewAtBeginning();
                list.currentIndex = -1;
                Qt.callLater(board.hit);         // the list has not always got its new lines yet
            }
            Kirigami.Icon { anchors { left: parent.left; leftMargin: 10; verticalCenter: parent.verticalCenter } width: 16; height: 16; source: "search-symbolic" }
            Push {
                anchors { right: parent.right; rightMargin: 2; verticalCenter: parent.verticalCenter }
                implicitHeight: 32
                visible: search.text !== ""
                focusPolicy: Qt.NoFocus
                iconName: "edit-clear"
                iconSize: 16
                text: i18nd("libplasma6", "Clear search")
                onClicked: { search.text = ""; search.forceActiveFocus() }
            }
            Keys.onPressed: event => {
                const atEnd = cursorPosition === length && selectedText === "", ahead = Application.layoutDirection === Qt.RightToLeft ? Qt.Key_Left : Qt.Key_Right;
                event.accepted = true;
                switch (event.key) {
                case Qt.Key_Return:
                case Qt.Key_Enter:
                    board.choose(list.currentItem ?? list.itemAtIndex(0));
                    break;
                case Qt.Key_Escape:
                    if (text !== "") { text = "" } else if (board.history.starredOnly) { board.history.starredOnly = false } else { board.done() }
                    break;
                case Qt.Key_Down: board.step(1); break;
                case Qt.Key_Up: board.step(-1); break;
                case Qt.Key_PageDown: board.step(6); break;
                case Qt.Key_PageUp: board.step(-6); break;
                case Qt.Key_Home:
                case Qt.Key_End:
                    if (text === "") { board.mark(event.key === Qt.Key_Home ? 0 : list.count - 1) } else { event.accepted = false }
                    break;
                case Qt.Key_Delete:
                    // one at a time, however long the key is held
                    if (!atEnd || !list.currentItem) { event.accepted = false } else if (!event.isAutoRepeat) { board.remove(list.currentItem) }
                    break;
                case ahead:
                    if (atEnd && list.currentItem) { board.awake = false; list.currentItem.enter() } else { event.accepted = false }
                    break;
                default:
                    event.accepted = false;
                }
            }
        }

        // a password manager marks what it copies. KDE doesn't keep that, and says so
        Item {
            id: hidden
            anchors { top: board.empty ? head.bottom : search.bottom; topMargin: visible ? 8 : 0 }
            width: parent.width
            height: visible ? words.height + forget.height + 6 : 0
            visible: board.secret
            Kirigami.Icon { x: words.x === 44 ? 10 : parent.width - 32; width: 22; height: 22; source: "preferences-security-symbolic" }
            Text {
                id: words
                anchors { left: parent.left; leftMargin: 44; right: parent.right; rightMargin: 10 }
                text: Say.it(i18ndc("klipper", "@info", "The clipboard currently holds a sensitive piece of data that will not be stored in the history."))
                textFormat: Text.PlainText
                color: Kirigami.Theme.textColor
                font: Kirigami.Theme.defaultFont
                wrapMode: Text.Wrap
                horizontalAlignment: Text.AlignLeft
                renderType: Text.NativeRendering
            }
            Push {
                id: forget
                anchors { left: words.left; top: words.bottom; topMargin: 6 }
                framed: true
                text: Say.it(i18ndc("klipper", "@action:button", "Clear Secret Data"))
                onClicked: { board.history.sourceModel.clearSecret(); search.forceActiveFocus() }
            }
        }

        ListView {
            id: list
            anchors { top: hidden.bottom; topMargin: board.empty && !hidden.visible ? 0 : 8 }
            width: parent.width
            // always as high as there is room, so that its lines are made before the window has its size
            height: Math.max(40, (board.open && board.height < board.implicitHeight - 1 ? board.height : board.room) - y)
            model: found
            spacing: 2
            clip: contentHeight > height
            interactive: contentHeight > height + 1
            acceptedButtons: Qt.NoButton         // pressed and moved, an entry is taken out into a window
            boundsBehavior: Flickable.StopAtBounds
            keyNavigationEnabled: false
            highlightFollowsCurrentItem: false
            cacheBuffer: 1000
            currentIndex: -1

            HoverHandler {
                property point from
                onPointChanged: {
                    const at = point.scenePosition;
                    if (board.awake || at.x === from.x && at.y === from.y) { return }
                    board.awake = from.x !== 0 || from.y !== 0;
                    from = at;
                }
                onHoveredChanged: if (!hovered) { from = Qt.point(0, 0) }
            }

            add: Transition { enabled: board.stirs; NumberAnimation { property: "opacity"; from: 0; to: 1; duration: Kirigami.Units.longDuration; easing.type: Easing.OutCubic } }
            remove: Transition { enabled: board.stirs; NumberAnimation { property: "opacity"; to: 0; duration: Kirigami.Units.longDuration / 2; easing.type: Easing.OutCubic } }
            displaced: Transition {
                enabled: board.stirs
                NumberAnimation { property: "y"; duration: Kirigami.Units.longDuration; easing.type: Easing.OutCubic }
                NumberAnimation { property: "opacity"; to: 1; duration: Kirigami.Units.longDuration }
            }

            delegate: Entry {
                shelf: board
                width: list.width
                chosen: ListView.isCurrentItem && (search.activeFocus || holds)
                current: uuid === board.now
            }
        }
        Bar { view: list; anchors.rightMargin: -8 }          // beside the lines, in the margin of the window

        Text {
            anchors { left: parent.left; right: parent.right; top: list.top; leftMargin: 10; rightMargin: 10 }
            height: 40
            visible: list.count === 0 && !(board.empty && board.secret)
            text: board.empty || search.asked === "" && !board.history.starredOnly ? i18nd("plasma_applet_org.kde.plasma.clipboard", "Clipboard is empty") : i18nd("klipper", "No matches")
            textFormat: Text.PlainText
            color: Kirigami.Theme.disabledTextColor
            font: Kirigami.Theme.defaultFont
            elide: Text.ElideRight
            horizontalAlignment: Text.AlignLeft
            verticalAlignment: Text.AlignVCenter
            renderType: Text.NativeRendering
        }
    }

    readonly property bool codeWorks: page === "code" && code.works
    function copyCode(): void { code.copy() }
    Code { id: code; here: board.page === "code"; titled: board.titled; onBack: board.go("list") }
    Change {
        id: change
        here: board.page === "change"
        titled: board.titled
        room: board.room
        onBack: board.go("list")
        onSaved: (old, text) => { board.exchange(old, text); board.go("list") }
    }
}
