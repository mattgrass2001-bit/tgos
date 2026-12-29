// The menu: search above, one page below it (what was played and what is pinned, every program, or what the search found), the person and the power button at the foot.
// The text field keeps the keyboard all the time; the arrow keys move a choice of the menu's own. So typing always searches, whatever was pressed before.
import QtQuick
import QtQuick.Layouts
import org.kde.coreaddons as KCoreAddons
import org.kde.kirigami as Kirigami
import org.kde.kirigamiaddons.components as Addons
import org.kde.plasma.extras as PlasmaExtras
import org.kde.plasma.plasmoid
import org.tgos.look

FocusScope {
    id: menu

    required property var start
    readonly property var words: start.words
    readonly property int columns: 6
    readonly property int gap: 14
    // decided when the menu opens: a list of games that comes a moment later must not move what somebody is about to press
    property bool withGames: Plasmoid.configuration.games && roomForGames
    readonly property string page: search.text.trim().length > 0 ? "found" : wantsAll ? "all" : "home"
    property bool wantsAll: false
    property var pinned: start.rootModel.favoritesModel
    property var programs: null
    // the choice of the keyboard on the first page: "games" or "pinned", and which one
    property string zone: ""
    property int place: 0

    // Two rows of what is pinned below the games, three without them. All of it is known before the menu is on the screen: a menu that grows after that stands
    // over the bar the first time.
    FontMetrics { id: letters; font: playing.font }
    FontMetrics { id: normal; font: Kirigami.Theme.defaultFont }
    FontMetrics { id: small; font: Fonts.small }
    readonly property int tileHeight: 70 + 2 * Math.ceil(normal.height)
    readonly property int rowHeight: Math.max(44, Math.ceil(normal.height) + 24)
    readonly property int resultHeight: Math.max(52, Math.ceil(normal.height + small.height) + 18)
    readonly property int gameHeight: Math.round((Layout.preferredWidth - 32) / 3 * 215 / 460) + Math.max(26, Math.ceil(normal.height) + 9)
    // with more than two rows a part of the third shows that there is more. Decided when the menu opens, like the row of games
    property bool tall: withGames
    property bool many: false
    readonly property int home: field.height + 8 + gap + (tall ? playing.height + gameHeight + 16 : 0) + every.height + (tall ? many ? 2.4 : 2 : 2.9) * pins.cellHeight + 8 + foot.height

    // a low screen, or one with a large scale: what is pinned and the way to all programs come first
    readonly property bool roomForGames: start.room >= field.height + 8 + gap + playing.height + gameHeight + 16 + every.height + tileHeight + 8 + foot.height

    Layout.preferredWidth: Math.round(600 * Fonts.grow)
    Layout.minimumWidth: Layout.preferredWidth                 // Plasma keeps a size that was once too small, and only ever lets it shrink
    Layout.maximumWidth: Layout.preferredWidth
    Layout.preferredHeight: Math.min(home, start.room)
    Layout.minimumHeight: Layout.preferredHeight
    Layout.maximumHeight: Layout.preferredHeight

    function findPrograms(): void {
        const all = start.rootModel;
        for (let row = 0; row < all.count; ++row) {
            const model = all.modelForRow(row);
            if (model && model.description === "KICKER_ALL_MODEL") {
                programs = model;
                return;
            }
        }
    }

    function reset(): void {
        search.text = "";
        wantsAll = false;
        zone = "";
        place = 0;
        games.pressed = -1;
        pins.contentY = 0;
        list.currentIndex = -1;
        list.positionViewAtBeginning();
        search.forceActiveFocus();
    }

    function close(): void { start.expanded = false }

    // letters that are typed while a button has the keyboard belong to the search
    Keys.onPressed: event => {
        start.touched = true;
        if (!search.activeFocus && event.text.length > 0 && event.text > " " && !(event.modifiers & (Qt.ControlModifier | Qt.AltModifier | Qt.MetaModifier))) {
            search.forceActiveFocus();
            search.insert(search.length, event.text);
            event.accepted = true;
        } else if (event.key === Qt.Key_Escape) {
            search.forceActiveFocus();
            event.accepted = true;
        }
    }

    function open(model: var, row: int): void {
        if (model.trigger(row, "", null)) {
            close();
        }
    }

    function openGame(row: int): void {
        if (leaving.running || !start.games[row]) {
            return;                      // the second press of a double click
        }
        start.touched = true;
        games.pressed = row;
        start.openGame(start.games[row]);
        leaving.start();
    }

    function openMenu(model: var, entry: Item, x: real, y: real): void {
        actions.show(model, entry, x, y);
    }

    // Enter right behind the last letter: the list still shows what belongs to fewer letters, or nothing. It then waits for the answer to what was typed
    property string entered: ""
    readonly property bool searching: start.runnerModel.querying
    property bool moved: false                   // somebody chose a result: one that comes in above it must not take its place. As long as nobody did, the first one is chosen
    property string result: ""                   // which one that is: its row changes with every result that comes in
    function choose(row: int): void {
        found.currentIndex = Math.max(0, Math.min(found.count - 1, row));
        moved = found.count > 0;
        result = moved ? found.nameOf(found.currentIndex) : "";
        say(result);
    }
    readonly property bool fits: moved || (found.currentItem?.name ?? "").toLowerCase().includes(search.text.trim().toLowerCase())
    // one that was found by a word of its description never fits, and one slow part of the search can hold the rest up for most of a minute
    Timer { id: enough; interval: 750; onTriggered: menu.openFound() }
    function openFound(): void {
        if (entered !== "" && entered === search.text && (fits || !searching || !enough.running && found.count > 0)) {
            entered = "";
            found.keep();
            if (found.count > 0) { open(found.model, moved ? Math.max(0, found.currentIndex) : 0) }
        }
    }
    onSearchingChanged: if (!searching) { Qt.callLater(openFound) }
    onFitsChanged: Qt.callLater(openFound)

    function openChosen(): void {
        if (page === "found") {
            if (entered !== search.text) { enough.restart() }
            entered = search.text;
            openFound();
        } else if (page === "all" && list.currentIndex >= 0) {
            open(list.model, list.currentIndex);
        } else if (page === "home" && zone === "games") {
            openGame(place);
        } else if (page === "home" && zone === "pinned") {
            open(pinned, place);
        }
    }

    // where an arrow key leads on the first page
    function step(sideways: int, down: int): void {
        const rows = withGames ? start.games.length : 0, tiles = pins.count;
        if (zone === "") {
            zone = rows > 0 ? "games" : "pinned";
            place = 0;
        } else if (zone === "games") {
            if (down > 0 && tiles > 0) {
                zone = "pinned";
                place = Math.min(tiles - 1, place * 2);
            } else {
                place = Math.max(0, Math.min(rows - 1, place + sideways));
            }
        } else if (down < 0 && place < columns) {
            if (rows > 0) {
                zone = "games";
                place = Math.min(rows - 1, Math.floor(place / 2));
            }
        } else {
            const next = place + sideways + down * columns;
            place = next < 0 ? 0 : next >= tiles ? (down > 0 && Math.floor(place / columns) === Math.floor((tiles - 1) / columns) ? place : tiles - 1) : next;
        }
        if (zone === "pinned") {
            pins.positionViewAtIndex(place, GridView.Contain);
        }
        say(zone === "games" ? start.games[place]?.name : pins.itemAtIndex(place)?.name);
    }

    // the keyboard stays in the text field, so a screen reader has to be told what the arrow keys chose
    function say(name: var): void {
        if (name) { search.Accessible.announce(name, Accessible.Assertive) }
    }

    readonly property bool active: Window.active
    onActiveChanged: if (active && start.expanded) { start.settled = true }

    // the pointer may rest where the menu opens; only when it moves is somebody about to press something
    HoverHandler {
        property point from
        onHoveredChanged: from = point.position
        onPointChanged: if (hovered && Math.abs(point.position.x - from.x) + Math.abs(point.position.y - from.y) > 6) { menu.start.touched = true }
    }

    Component.onCompleted: start.rootModel.refresh()        // and from then on by itself, when a program comes or goes
    Connections {
        target: menu.start.rootModel
        function onRefreshed() { menu.findPrograms() }
        function onCountChanged() { menu.findPrograms() }
    }
    Connections {
        target: menu.start
        // the first look after the login found no games after all: their place goes to what is pinned, in a menu of the same size
        function onGamesKnownChanged() { if (menu.start.games.length === 0) { menu.withGames = false } }
        function onExpandedChanged() {
            if (menu.start.expanded) {
                leaving.stop();
                games.pressed = -1;
                menu.withGames = menu.roomForGames && (menu.start.gamesKnown ? menu.start.games.length > 0 : Plasmoid.configuration.games);
                menu.tall = menu.withGames;
                menu.many = pins.count > 2 * menu.columns;
                pins.showNew();
                search.forceActiveFocus();
                appear.restart();
                settle.restart();
            } else {
                afterwards.restart();
            }
        }
    }
    // Opened again right after another pop-up, the window has never stopped being the active one for Qt, and `active` doesn't change
    Timer { id: settle; interval: 300; onTriggered: if (menu.active && menu.start.expanded) { menu.start.settled = true } }
    // when the closing window is gone from the screen
    Timer { id: afterwards; interval: Kirigami.Units.longDuration + 50; onTriggered: if (!menu.start.expanded) { menu.reset() } }
    // long enough to see that the press has worked
    Timer { id: leaving; interval: Math.max(250, Kirigami.Units.longDuration); onTriggered: menu.close() }

    NumberAnimation { id: appear; target: pages; property: "opacity"; from: 0; to: 1; duration: Kirigami.Units.longDuration; easing.type: Easing.OutCubic }

    // ---- search -----------------------------------------------------------------------------------------------------------------------------------

    Rectangle {
        id: field
        anchors { left: parent.left; right: parent.right; top: parent.top; margins: 8 }
        height: 40
        radius: 8
        color: Qt.alpha(Kirigami.Theme.textColor, 0.07)
        border { width: 1; color: Qt.alpha(Kirigami.Theme.textColor, 0.14) }

        Kirigami.Icon {
            id: glass
            anchors { left: parent.left; leftMargin: 12; verticalCenter: parent.verticalCenter }
            width: 16; height: 16
            source: "search-symbolic"
            opacity: 0.8
        }

        TextInput {
            id: search
            anchors { left: glass.right; leftMargin: 10; right: clear.left; rightMargin: 6; verticalCenter: parent.verticalCenter }
            focus: true
            activeFocusOnTab: true
            clip: true
            color: Kirigami.Theme.textColor
            selectionColor: Kirigami.Theme.highlightColor
            selectedTextColor: Kirigami.Theme.highlightedTextColor
            selectByMouse: true
            font: Kirigami.Theme.defaultFont
            Accessible.role: Accessible.EditableText
            Accessible.name: menu.words.search
            onTextChanged: { menu.entered = ""; menu.moved = false; menu.result = ""; menu.start.touched = true; menu.start.runnerModel.query = text.trim() }

            Text {
                anchors.fill: parent
                visible: search.text === "" && search.preeditText === ""
                text: menu.words.search
                color: Kirigami.Theme.disabledTextColor
                font: search.font
                verticalAlignment: Text.AlignVCenter
                elide: Text.ElideRight
            }

            Keys.onPressed: event => {
                const back = Application.layoutDirection === Qt.RightToLeft ? 1 : -1, home = menu.page === "home";
                const go = by => {
                    if (menu.page === "found") { menu.choose(found.currentIndex + by) }
                    else { list.currentIndex = Math.max(0, Math.min(list.count - 1, list.currentIndex + by)); menu.say(list.currentItem?.name) }
                };
                menu.start.touched = true;
                event.accepted = true;
                switch (event.key) {
                case Qt.Key_Return:
                case Qt.Key_Enter:
                    if (!event.isAutoRepeat) { menu.openChosen() }
                    break;
                case Qt.Key_Escape:
                    if (text !== "") { text = "" } else if (menu.wantsAll) { menu.wantsAll = false } else { menu.close() }
                    break;
                case Qt.Key_Down:
                    if (home) { menu.step(0, 1) } else { go(1) }
                    break;
                case Qt.Key_Up:
                    if (home) { menu.step(0, -1) } else { go(-1) }
                    break;
                case Qt.Key_PageDown:
                case Qt.Key_PageUp:
                    if (!home) { go(event.key === Qt.Key_PageDown ? 8 : -8) }
                    break;
                case Qt.Key_Left:
                case Qt.Key_Right:
                    if (home) { menu.step(event.key === Qt.Key_Left ? back : -back, 0) } else { event.accepted = false }
                    break;
                case Qt.Key_Menu:
                    if (menu.page === "found" && found.currentItem) { menu.openMenu(found.model, found.currentItem, 40, 20) }
                    else if (menu.page === "all" && list.currentItem) { menu.openMenu(list.model, list.currentItem, 40, 20) }
                    else if (menu.zone === "games") { aside.of(games.children[menu.place], 40, 40) }
                    else if (menu.zone === "pinned") { menu.openMenu(menu.pinned, pins.itemAtIndex(menu.place), 40, 40) }
                    break;
                default:
                    event.accepted = false;
                }
            }
        }

        Push {
            id: clear
            anchors { right: parent.right; rightMargin: 4; verticalCenter: parent.verticalCenter }
            implicitWidth: 32; implicitHeight: 32
            visible: search.text !== ""
            focusPolicy: Qt.NoFocus
            iconName: "edit-clear"
            text: Say.it(i18nd("libplasma6", "Clear search"))
            onClicked: { search.text = ""; search.forceActiveFocus() }
        }
    }

    // ---- the pages: only one is there, and it comes with a small movement --------------------------------------------------------------------------

    Item {
        id: pages
        anchors { left: parent.left; right: parent.right; top: field.bottom; bottom: foot.top; leftMargin: 8; rightMargin: 8; topMargin: menu.gap - 6 }
        clip: true                 // 6 above the pages, where the button of a page begins

        Page {
            y: 6; height: pages.height - 6
            here: menu.page === "home"

            Title { id: playing; height: Math.ceil(letters.height); visible: menu.withGames; x: 4; width: parent.width - 8; text: menu.words.keepPlaying; horizontalAlignment: Text.AlignLeft }

            Row {
                id: games
                property int pressed: -1
                readonly property real card: (width - 2 * spacing) / 3
                visible: menu.withGames
                anchors { left: parent.left; right: parent.right; top: playing.bottom; topMargin: 8 }
                height: menu.withGames ? menu.gameHeight : 0
                spacing: 8

                Repeater {
                    model: menu.withGames ? menu.start.games : 0
                    delegate: Game {
                        required property int index
                        width: games.card
                        height: games.height
                        chosen: menu.zone === "games" && menu.place === index && search.activeFocus
                        starting: games.pressed === index || menu.start.starting === modelData.open
                        startingText: menu.words.starting.replace("%1", () => modelData.name)
                        onActivated: menu.openGame(index)
                        onMenuWanted: (x, y) => aside.of(this, x, y)
                    }
                }
                Repeater {
                    model: menu.withGames && !menu.start.gamesKnown ? 3 : 0
                    delegate: Item {
                        width: games.card
                        height: games.height
                        Skeleton { anchors { left: parent.left; right: parent.right; top: parent.top } height: Math.round(parent.width * 215 / 460) }
                        Skeleton { anchors { left: parent.left; leftMargin: 2; bottom: parent.bottom; bottomMargin: 4 } width: parent.width * 0.55; height: 12; radius: 4 }
                    }
                }
            }

            Title { id: pinnedTitle; anchors { left: parent.left; leftMargin: 4; verticalCenter: every.verticalCenter } text: menu.words.pinned }

            Push {
                id: every
                anchors { right: parent.right; top: menu.withGames ? games.bottom : parent.top; topMargin: menu.withGames ? 8 : -6 }
                text: menu.words.allApps
                iconName: Application.layoutDirection === Qt.RightToLeft ? "go-next-symbolic-rtl" : "go-next-symbolic"
                textFirst: true
                onClicked: { list.currentIndex = -1; menu.wantsAll = true; search.forceActiveFocus() }
            }

            GridView {
                id: pins
                anchors { left: parent.left; right: parent.right; top: every.bottom; topMargin: 4; bottom: parent.bottom }
                clip: true
                cellWidth: Math.floor(width / menu.columns)
                cellHeight: menu.tileHeight
                boundsBehavior: Flickable.StopAtBounds
                model: menu.pinned
                delegate: Entry {
                    tile: true
                    width: pins.cellWidth
                    height: pins.cellHeight
                    chosen: menu.zone === "pinned" && menu.place === index && search.activeFocus
                    onActivated: menu.open(menu.pinned, index)
                    onMenuWanted: (x, y) => menu.openMenu(menu.pinned, this, x, y)
                    movable: true
                    onDragged: (x, y) => { menu.start.touched = true; pins.drag(this, x, y) }
                    onDropped: pins.dragged = null
                }
                displaced: Transition { NumberAnimation { properties: "x,y"; duration: Kirigami.Units.longDuration; easing.type: Easing.OutCubic } }
                removeDisplaced: Transition { NumberAnimation { properties: "x,y"; duration: Kirigami.Units.longDuration; easing.type: Easing.OutCubic } }
                moveDisplaced: Transition { NumberAnimation { properties: "x,y"; duration: Kirigami.Units.longDuration; easing.type: Easing.OutCubic } }
                move: Transition { NumberAnimation { properties: "x,y"; duration: Kirigami.Units.longDuration; easing.type: Easing.OutCubic } }

                // what has just been pinned stands at the end, maybe below the edge
                property bool grown: false
                function showNew(): void { if (grown) { grown = false; positionViewAtEnd() } }

                // A tile that is dragged goes along with the pointer, and the others make room
                property Entry dragged: null
                property point at
                function drag(tile: Entry, x: real, y: real): void {
                    dragged = tile;
                    at = tile.mapToItem(pins, x, y);
                    makeRoom();
                }
                function makeRoom(): void {
                    const down = contentY + Math.max(1, Math.min(height - 2, at.y));
                    let over = indexAt(Math.max(1, Math.min(width - 2, at.x)), down);
                    if (over < 0 && Math.floor(down / cellHeight) >= Math.floor((count - 1) / menu.columns)) { over = count - 1 }
                    if (over >= 0 && over !== dragged.index) { menu.pinned.moveRow(dragged.index, over) }
                }
                Timer {
                    interval: 16
                    repeat: true
                    running: pins.dragged !== null && (pins.at.y < 24 || pins.at.y > pins.height - 24)
                    onTriggered: { pins.contentY = Math.max(0, Math.min(pins.contentHeight - pins.height, pins.contentY + (pins.at.y < 24 ? -4 : 4))); pins.makeRoom() }
                }
                Kirigami.Icon {
                    parent: menu
                    visible: pins.dragged !== null
                    readonly property point spot: { pins.at; return pins.mapToItem(menu, pins.at) }
                    x: spot.x - width / 2
                    y: spot.y - height / 2
                    width: 52
                    height: 52
                    z: 2
                    roundToIconSize: false
                    source: pins.dragged?.icon.source ?? ""
                }
            }
            Bar { view: pins }
        }

        Page {
            y: 6; height: pages.height - 6
            here: menu.page === "all"

            Title { anchors { left: parent.left; leftMargin: 4; verticalCenter: back.verticalCenter } text: menu.words.allApps }

            Push {
                id: back
                anchors { right: parent.right; top: parent.top; topMargin: -6 }
                text: menu.words.pinned
                iconName: Application.layoutDirection === Qt.RightToLeft ? "go-next-symbolic" : "go-previous-symbolic"
                textFirst: true
                onClicked: { menu.wantsAll = false; pins.showNew(); search.forceActiveFocus() }
            }

            ListView {
                id: list
                anchors { left: parent.left; right: parent.right; top: back.bottom; topMargin: 4; bottom: parent.bottom }
                clip: true
                boundsBehavior: Flickable.StopAtBounds
                currentIndex: -1
                highlightMoveDuration: 0
                reuseItems: true
                model: menu.programs
                section { property: "group"; criteria: ViewSection.FullString }
                section.delegate: Text {
                    required property string section
                    width: list.width
                    height: 30
                    leftPadding: 10
                    text: section
                    textFormat: Text.PlainText
                    verticalAlignment: Text.AlignVCenter
                    horizontalAlignment: Text.AlignLeft
                    color: Kirigami.Theme.disabledTextColor
                    font: Fonts.small
                }
                delegate: Entry {
                    width: list.width
                    height: menu.rowHeight
                    chosen: ListView.isCurrentItem
                    onActivated: menu.open(list.model, index)
                    onMenuWanted: (x, y) => menu.openMenu(list.model, this, x, y)
                }
            }
            Bar { view: list }
        }

        Page {
            y: 6; height: pages.height - 6
            here: menu.page === "found"

            ListView {
                id: found
                anchors.fill: parent
                clip: true
                boundsBehavior: Flickable.StopAtBounds
                highlightMoveDuration: 0
                currentIndex: 0
                model: menu.start.runnerModel.count > 0 ? menu.start.runnerModel.modelForRow(0) : null
                // the chosen result keeps the mark wherever it stands now; when it is gone, the first one is chosen
                function nameOf(row: int): string { return model.data(model.index(row, 0), Qt.DisplayRole) ?? "" }
                function keep(): void {
                    let row = menu.moved && currentIndex >= 0 && currentIndex < count && nameOf(currentIndex) === menu.result ? currentIndex : -1;
                    for (let i = 0; menu.moved && row < 0 && i < count; ++i) {
                        if (nameOf(i) === menu.result) { row = i }
                    }
                    menu.moved = row >= 0;
                    currentIndex = count > 0 ? Math.max(0, row) : -1;
                }
                onCountChanged: { keep(); Qt.callLater(menu.openFound) }
                onCurrentIndexChanged: Qt.callLater(keep)
                Connections {
                    target: found.model
                    function onDataChanged() { Qt.callLater(found.keep) }
                    function onLayoutChanged() { Qt.callLater(found.keep) }
                    function onRowsMoved() { Qt.callLater(found.keep) }
                    function onModelReset() { Qt.callLater(found.keep) }
                    // the result of a calculation goes into the field, to go on with it
                    function onRequestUpdateQueryString(term: string) { search.text = term; search.cursorPosition = search.length }
                }
                delegate: Entry {
                    width: found.width
                    height: menu.resultHeight
                    chosen: ListView.isCurrentItem
                    onActivated: menu.open(found.model, index)
                    onMenuWanted: (x, y) => menu.openMenu(found.model, this, x, y)
                }
            }
            Bar { view: found }

            // the search runs: the shape of what comes
            Column {
                anchors { left: parent.left; right: parent.right }
                visible: found.count === 0 && patience.over && menu.start.runnerModel.querying
                Repeater {
                    model: 4
                    Item {
                        required property int index
                        width: found.width; height: menu.resultHeight
                        Skeleton { x: 10; anchors.verticalCenter: parent.verticalCenter; width: 32; height: 32 }
                        Skeleton { x: 54; y: 11; width: 190 - 25 * (parent.index % 3); height: 12; radius: 4 }
                        Skeleton { x: 54; y: 30; width: 120 + 20 * (parent.index % 2); height: 8; radius: 4 }
                    }
                }
            }
            Timer { id: patience; property bool over: false; interval: 120; running: menu.page === "found" && found.count === 0; onRunningChanged: if (running) { over = false } onTriggered: over = true }

            Column {
                anchors.centerIn: parent
                spacing: 12
                visible: found.count === 0 && patience.over && !menu.start.runnerModel.querying
                Kirigami.Icon { anchors.horizontalCenter: parent.horizontalCenter; width: 40; height: 40; source: "search-symbolic"; opacity: 0.4 }
                Text {
                    text: i18ndc("plasma_applet_org.kde.plasma.kickoff", "@info:status", "No matches")
                    color: Kirigami.Theme.disabledTextColor
                    font: Kirigami.Theme.defaultFont
                }
            }
        }
    }

    // ---- the foot ----------------------------------------------------------------------------------------------------------------------------------

    KCoreAddons.KUser { id: person }

    Item {
        id: foot
        anchors { left: parent.left; right: parent.right; bottom: parent.bottom; leftMargin: 4; rightMargin: 4 }
        height: 52

        Rectangle { anchors { left: parent.left; right: parent.right; top: parent.top } height: 1; color: Kirigami.Theme.textColor; opacity: 0.1 }

        Item {
            id: account
            anchors { left: parent.left; verticalCenter: parent.verticalCenter; verticalCenterOffset: 3 }
            width: Math.min(face.width + who.implicitWidth + 28, parent.width - 80)
            height: 40
            activeFocusOnTab: true
            Accessible.role: Accessible.Button
            Accessible.name: menu.words.account + ": " + who.text
            Accessible.onPressAction: go()
            function go(): void { Qt.openUrlExternally("systemsettings://kcm_users"); menu.close() }
            Keys.onReturnPressed: event => { if (!event.isAutoRepeat) { go() } }
            Keys.onSpacePressed: event => { if (!event.isAutoRepeat) { go() } }
            Press { anchors.fill: parent; hovered: hand.containsMouse; pressed: hand.pressed; chosen: account.activeFocus }
            Addons.Avatar { id: face; anchors { left: parent.left; leftMargin: 7; verticalCenter: parent.verticalCenter } width: 28; height: 28; color: Kirigami.Theme.textColor; name: who.text; source: person.faceIconUrl }
            Text {
                id: who
                anchors { left: face.right; leftMargin: 10; right: parent.right; rightMargin: 10; verticalCenter: parent.verticalCenter }
                text: person.fullName || person.loginName
                textFormat: Text.PlainText
                color: Kirigami.Theme.textColor
                font: Kirigami.Theme.defaultFont
                elide: Text.ElideRight
                horizontalAlignment: Text.AlignLeft
            }
            MouseArea { id: hand; anchors.fill: parent; hoverEnabled: true; onClicked: account.go() }
        }

        Push {
            id: power
            anchors { right: parent.right; verticalCenter: parent.verticalCenter; verticalCenterOffset: 3 }
            implicitWidth: 40; implicitHeight: 40
            text: menu.words.power
            iconName: "system-shutdown-symbolic"
            open: choices.status === PlasmaExtras.Menu.Open
            onClicked: choices.openRelative()
        }
    }

    Power {
        id: choices
        visualParent: power
        placement: PlasmaExtras.Menu.TopPosedRightAlignedPopup
        onChosen: menu.close()
    }

    PlasmaExtras.Menu {
        id: aside
        property var game: null
        function of(card: Item, x: real, y: real): void {
            game = card.modelData;
            visualParent = card;
            open(x, y);
        }
        placement: PlasmaExtras.Menu.BottomPosedLeftAlignedPopup
        readonly property var steam: /^steam:\/\/rungameid\/(\d{1,10})$/.exec(game?.open ?? "")          // a longer number is a program that somebody added to Steam
        PlasmaExtras.MenuItem { text: menu.start.more?.word("DesktopShortcut") ?? ""; icon: "user-desktop"; visible: menu.start.more !== null; onClicked: menu.start.more.gameShortcut(aside.game) }
        PlasmaExtras.MenuItem {
            text: menu.start.more?.word("OpenLocation") ?? ""
            icon: "document-open-folder"
            visible: menu.start.more !== null && Boolean(aside.game?.folder)
            onClicked: { menu.close(); menu.start.more.openFolder(aside.game.folder) }
        }
        PlasmaExtras.MenuItem { text: menu.words.hideGame; icon: "view-hidden"; onClicked: { menu.start.hideGame(aside.game); menu.zone = ""; menu.withGames = menu.start.games.length > 0 } }
        PlasmaExtras.MenuItem { separator: true; visible: menu.start.more !== null && aside.steam !== null }
        PlasmaExtras.MenuItem {
            text: menu.start.more?.word("Uninstall") ?? ""
            icon: "edit-delete"
            visible: menu.start.more !== null && aside.steam !== null
            onClicked: { menu.close(); Qt.openUrlExternally("steam://uninstall/" + aside.steam[1]) }          // Steam asks before it does it
        }
    }

    Actions { id: actions; menu: menu; onPinned: pins.grown = true }
}
