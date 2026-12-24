// The menu: search above, one page below it (what was played and what is pinned, every program, or what the search found), the person and the power button at the foot.
// The text field keeps the keyboard all the time; the arrow keys move a choice of the menu's own. So typing always searches, whatever was pressed before.
import QtQuick
import QtQuick.Layouts
import org.kde.coreaddons as KCoreAddons
import org.kde.kirigami as Kirigami
import org.kde.kirigamiaddons.components as Addons
import org.kde.plasma.extras as PlasmaExtras
import org.kde.plasma.private.sessions as Sessions
import org.kde.plasma.plasmoid

FocusScope {
    id: menu

    required property var start
    readonly property var words: start.words
    readonly property int columns: 6
    readonly property int gap: 14
    // decided when the menu opens: a list of games that comes a moment later must not move what somebody is about to press
    property bool withGames: Plasmoid.configuration.games
    readonly property string page: search.text.trim().length > 0 ? "found" : wantsAll ? "all" : "home"
    property bool wantsAll: false
    property var pinned: start.rootModel.favoritesModel
    property var programs: null
    // the choice of the keyboard on the first page: "games" or "pinned", and which one
    property string zone: ""
    property int place: 0

    // two rows of what is pinned below the games, three without them
    readonly property int home: field.height + 8 + gap + (withGames ? playing.height + games.height + 16 : 0) + every.height + (withGames ? 2 : 2.9) * pins.cellHeight + 8 + foot.height

    Layout.preferredWidth: 600
    Layout.minimumWidth: 420
    Layout.maximumWidth: 600
    Layout.preferredHeight: Math.min(home, Screen.desktopAvailableHeight - 90)
    Layout.minimumHeight: Math.min(360, Layout.preferredHeight)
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
        games.starting = -1;
        pins.contentY = 0;
        list.positionViewAtBeginning();
        search.forceActiveFocus();
    }

    function close(): void { start.expanded = false }

    function open(model: var, row: int): void {
        if (model.trigger(row, "", null)) {
            close();
        }
    }

    function openGame(row: int): void {
        games.starting = row;
        start.openGame(start.games[row]);
        leaving.start();
    }

    function openMenu(model: var, entry: Item, x: real, y: real): void {
        actions.show(model, entry, x, y);
    }

    function openChosen(): void {
        if (page === "found" && found.count > 0) {
            open(found.model, Math.max(0, found.currentIndex));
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
    }

    Component.onCompleted: start.rootModel.refresh()        // and from then on by itself, when a program comes or goes
    Connections {
        target: menu.start.rootModel
        function onRefreshed() { menu.findPrograms() }
        function onCountChanged() { menu.findPrograms() }
    }
    Connections {
        target: menu.start
        function onExpandedChanged() {
            if (menu.start.expanded) {
                menu.withGames = menu.start.gamesKnown ? menu.start.games.length > 0 : Plasmoid.configuration.games;
                search.forceActiveFocus();
                appear.restart();
            } else {
                afterwards.restart();
            }
        }
    }
    // when the closing window is gone from the screen
    Timer { id: afterwards; interval: Kirigami.Units.longDuration + 50; onTriggered: if (!menu.start.expanded) { menu.reset() } }
    // long enough to see that the press has worked
    Timer { id: leaving; interval: Math.max(250, Kirigami.Units.longDuration); onTriggered: menu.close() }

    NumberAnimation { id: appear; target: pages; property: "opacity"; from: 0; to: 1; duration: Kirigami.Units.longDuration; easing.type: Easing.OutCubic }

    component Heading: Text {
        color: Kirigami.Theme.textColor
        font { family: Kirigami.Theme.defaultFont.family; pointSize: Kirigami.Theme.defaultFont.pointSize; weight: Font.DemiBold }
        textFormat: Text.PlainText
        renderType: Text.NativeRendering
    }

    component Button: Item {
        id: button
        property string text
        property string iconName
        property bool textFirst: false
        property bool open: false
        signal clicked
        implicitWidth: line.implicitWidth + 20
        implicitHeight: 36
        activeFocusOnTab: true
        Accessible.role: Accessible.Button
        Accessible.name: text
        Accessible.onPressAction: clicked()
        Keys.onSpacePressed: clicked()
        Keys.onReturnPressed: clicked()
        Keys.onEnterPressed: clicked()
        Press { anchors.fill: parent; radius: 9; hovered: hand.containsMouse; pressed: hand.pressed; chosen: button.activeFocus || button.open }
        RowLayout {
            id: line
            anchors.centerIn: parent
            spacing: 6
            layoutDirection: button.textFirst ? Qt.RightToLeft : Qt.LeftToRight
            Kirigami.Icon { source: button.iconName; visible: button.iconName !== ""; implicitWidth: button.textFirst ? 16 : 22; implicitHeight: implicitWidth }
            Text { visible: text !== "" && (button.textFirst || button.iconName === ""); text: button.text; color: Kirigami.Theme.textColor; font: Kirigami.Theme.defaultFont; renderType: Text.NativeRendering }
        }
        MouseArea { id: hand; anchors.fill: parent; hoverEnabled: true; onClicked: button.clicked() }
    }

    // ---- search -----------------------------------------------------------------------------------------------------------------------------------

    Rectangle {
        id: field
        anchors { left: parent.left; right: parent.right; top: parent.top; margins: 8 }
        height: 40
        radius: 10
        color: Qt.alpha(Kirigami.Theme.textColor, 0.07)
        border { width: 1; color: Qt.alpha(Kirigami.Theme.textColor, 0.1) }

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
            clip: true
            color: Kirigami.Theme.textColor
            selectionColor: Kirigami.Theme.highlightColor
            selectedTextColor: Kirigami.Theme.highlightedTextColor
            selectByMouse: true
            font: Kirigami.Theme.defaultFont
            Accessible.role: Accessible.EditableText
            Accessible.name: menu.words.search
            onTextChanged: menu.start.runnerModel.query = text.trim()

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
                const view = menu.page === "found" ? found : list;
                event.accepted = true;
                switch (event.key) {
                case Qt.Key_Return:
                case Qt.Key_Enter:
                    menu.openChosen();
                    break;
                case Qt.Key_Escape:
                    if (text !== "") { text = "" } else if (menu.wantsAll) { menu.wantsAll = false } else { menu.close() }
                    break;
                case Qt.Key_Down:
                    home ? menu.step(0, 1) : view.incrementCurrentIndex();
                    break;
                case Qt.Key_Up:
                    home ? menu.step(0, -1) : view.decrementCurrentIndex();
                    break;
                case Qt.Key_PageDown:
                case Qt.Key_PageUp:
                    view.currentIndex = Math.max(0, Math.min(view.count - 1, view.currentIndex + (event.key === Qt.Key_PageDown ? 8 : -8)));
                    break;
                case Qt.Key_Left:
                case Qt.Key_Right:
                    if (home) { menu.step(event.key === Qt.Key_Left ? back : -back, 0) } else { event.accepted = false }
                    break;
                case Qt.Key_Menu:
                    if (menu.page === "found" && found.currentItem) { menu.openMenu(found.model, found.currentItem, 40, 20) }
                    else if (menu.page === "all" && list.currentItem) { menu.openMenu(list.model, list.currentItem, 40, 20) }
                    else if (menu.zone === "pinned") { menu.openMenu(menu.pinned, pins.itemAtIndex(menu.place), 40, 40) }
                    break;
                default:
                    event.accepted = false;
                }
            }
        }

        Button {
            id: clear
            anchors { right: parent.right; rightMargin: 4; verticalCenter: parent.verticalCenter }
            implicitWidth: 32; implicitHeight: 32
            visible: search.text !== ""
            activeFocusOnTab: false
            iconName: "edit-clear"
            onClicked: { search.text = ""; search.forceActiveFocus() }
        }
    }

    // ---- the pages: only one is there, and it comes with a small movement --------------------------------------------------------------------------

    Item {
        id: pages
        anchors { left: parent.left; right: parent.right; top: field.bottom; bottom: foot.top; leftMargin: 8; rightMargin: 8; topMargin: menu.gap }
        clip: true

        component Page: Item {
            id: sheet
            required property bool here
            width: parent.width
            height: parent.height
            visible: opacity > 0
            enabled: here
            opacity: here ? 1 : 0
            y: here ? 0 : 10
            Behavior on opacity { NumberAnimation { duration: sheet.here ? Kirigami.Units.longDuration : Kirigami.Units.shortDuration / 2; easing.type: Easing.OutCubic } }
            Behavior on y { NumberAnimation { duration: Kirigami.Units.longDuration; easing.type: Easing.OutCubic } }
        }

        Page {
            here: menu.page === "home"

            Heading { id: playing; visible: menu.withGames; x: 4; width: parent.width - 8; text: menu.words.keepPlaying; horizontalAlignment: Text.AlignLeft }

            Row {
                id: games
                property int starting: -1
                readonly property real card: (width - 2 * spacing) / 3
                visible: menu.withGames
                anchors { left: parent.left; right: parent.right; top: playing.bottom; topMargin: 8 }
                height: visible ? Math.round(card * 215 / 460) + 26 : 0
                spacing: 10

                Repeater {
                    model: menu.withGames ? menu.start.games : 0
                    delegate: Game {
                        required property int index
                        width: games.card
                        height: games.height
                        chosen: menu.zone === "games" && menu.place === index
                        starting: games.starting === index
                        startingText: menu.words.starting.replace("%1", modelData.name)
                        onActivated: menu.openGame(index)
                    }
                }
                Repeater {
                    model: menu.withGames && !menu.start.gamesKnown ? 3 : 0
                    delegate: Item {
                        width: games.card
                        height: games.height
                        Skeleton { anchors { left: parent.left; right: parent.right; top: parent.top } height: Math.round(parent.width * 215 / 460); radius: 10 }
                        Skeleton { anchors { left: parent.left; leftMargin: 2; bottom: parent.bottom; bottomMargin: 4 } width: parent.width * 0.55; height: 12; radius: 6 }
                    }
                }
            }

            Heading { id: pinnedTitle; anchors { left: parent.left; leftMargin: 4; verticalCenter: every.verticalCenter } text: menu.words.pinned }

            Button {
                id: every
                anchors { right: parent.right; top: menu.withGames ? games.bottom : parent.top; topMargin: menu.withGames ? 8 : -6 }
                text: menu.words.allApps
                iconName: Application.layoutDirection === Qt.RightToLeft ? "go-next-symbolic-rtl" : "go-next-symbolic"
                textFirst: true
                onClicked: { menu.wantsAll = true; search.forceActiveFocus() }
            }

            GridView {
                id: pins
                anchors { left: parent.left; right: parent.right; top: every.bottom; topMargin: 4; bottom: parent.bottom }
                clip: true
                cellWidth: Math.floor(width / menu.columns)
                cellHeight: 104
                boundsBehavior: Flickable.StopAtBounds
                model: menu.pinned
                delegate: Entry {
                    tile: true
                    width: pins.cellWidth
                    height: pins.cellHeight
                    chosen: menu.zone === "pinned" && menu.place === index
                    onActivated: menu.open(menu.pinned, index)
                    onMenuWanted: (x, y) => menu.openMenu(menu.pinned, this, x, y)
                }
                displaced: Transition { NumberAnimation { properties: "x,y"; duration: Kirigami.Units.longDuration; easing.type: Easing.OutCubic } }
                removeDisplaced: Transition { NumberAnimation { properties: "x,y"; duration: Kirigami.Units.longDuration; easing.type: Easing.OutCubic } }
            }
        }

        Page {
            here: menu.page === "all"

            Heading { x: 4; anchors.verticalCenter: back.verticalCenter; text: menu.words.allApps }

            Button {
                id: back
                anchors { right: parent.right; top: parent.top; topMargin: -6 }
                text: menu.words.pinned
                iconName: Application.layoutDirection === Qt.RightToLeft ? "go-next-symbolic" : "go-previous-symbolic"
                textFirst: true
                onClicked: { menu.wantsAll = false; search.forceActiveFocus() }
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
                    font: Kirigami.Theme.smallFont
                }
                delegate: Entry {
                    width: list.width
                    height: 44
                    chosen: ListView.isCurrentItem
                    onActivated: menu.open(list.model, index)
                    onMenuWanted: (x, y) => menu.openMenu(list.model, this, x, y)
                }
            }
            Bar { view: list }
        }

        Page {
            here: menu.page === "found"

            ListView {
                id: found
                anchors.fill: parent
                clip: true
                boundsBehavior: Flickable.StopAtBounds
                highlightMoveDuration: 0
                currentIndex: 0
                model: menu.start.runnerModel.count > 0 ? menu.start.runnerModel.modelForRow(0) : null
                onCountChanged: currentIndex = count > 0 ? 0 : -1
                delegate: Entry {
                    width: found.width
                    height: 52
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
                        width: found.width; height: 52
                        Skeleton { x: 10; anchors.verticalCenter: parent.verticalCenter; width: 32; height: 32 }
                        Skeleton { x: 54; y: 11; width: 190 - 25 * (parent.index % 3); height: 12; radius: 6 }
                        Skeleton { x: 54; y: 30; width: 120 + 20 * (parent.index % 2); height: 9; radius: 5 }
                    }
                }
            }
            Timer { id: patience; property bool over: false; interval: 120; running: menu.page === "found" && found.count === 0; onRunningChanged: if (running) { over = false } onTriggered: over = true }

            Column {
                anchors.centerIn: parent
                spacing: 10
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

    // a thin mark of where one is in a long list; it can be dragged
    component Bar: Rectangle {
        id: bar
        required property ListView view
        readonly property bool wanted: view.contentHeight > view.height
        anchors.right: view.right
        width: grip.containsMouse || grip.pressed ? 8 : 4
        radius: 4
        height: Math.max(32, view.height * view.visibleArea.heightRatio)
        y: view.y + (view.height - height) * (view.contentHeight > view.height ? (view.contentY - view.originY) / (view.contentHeight - view.height) : 0)
        color: Qt.alpha(Kirigami.Theme.textColor, 0.35)
        opacity: wanted && (view.moving || grip.containsMouse || grip.pressed || over.hovered) ? 1 : 0
        Behavior on opacity { NumberAnimation { duration: Kirigami.Units.longDuration } }
        Behavior on width { NumberAnimation { duration: Kirigami.Units.shortDuration } }
        HoverHandler { id: over; parent: bar.view }
        MouseArea {
            id: grip
            property real from: 0
            anchors { fill: parent; leftMargin: -8 }
            hoverEnabled: true
            preventStealing: true
            onPressed: mouse => from = mouse.y
            onPositionChanged: mouse => {
                if (pressed) {
                    const room = bar.view.height - bar.height, y = Math.max(0, Math.min(room, bar.y - bar.view.y + mouse.y - from));
                    bar.view.contentY = bar.view.originY + y / Math.max(1, room) * (bar.view.contentHeight - bar.view.height);
                }
            }
        }
    }

    // ---- the foot ----------------------------------------------------------------------------------------------------------------------------------

    KCoreAddons.KUser { id: person }
    Sessions.SessionManagement { id: session }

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
            Keys.onReturnPressed: go()
            Keys.onSpacePressed: go()
            Press { anchors.fill: parent; radius: 10; hovered: hand.containsMouse; pressed: hand.pressed; chosen: account.activeFocus }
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

        Button {
            id: power
            anchors { right: parent.right; verticalCenter: parent.verticalCenter; verticalCenterOffset: 3 }
            implicitWidth: 40; implicitHeight: 40
            text: menu.words.power
            iconName: "system-shutdown-symbolic"
            open: choices.status === PlasmaExtras.Menu.Open
            onClicked: choices.openRelative()
        }
    }

    PlasmaExtras.Menu {
        id: choices
        visualParent: power
        placement: PlasmaExtras.Menu.TopPosedRightAlignedPopup
        PlasmaExtras.MenuItem { text: i18nd("libkicker", "Lock"); icon: "system-lock-screen"; visible: session.canLock; onClicked: { menu.close(); session.lock() } }
        PlasmaExtras.MenuItem { text: i18nd("libkicker", "Log Out"); icon: "system-log-out"; visible: session.canLogout; onClicked: { menu.close(); session.requestLogout() } }
        PlasmaExtras.MenuItem { separator: true }
        PlasmaExtras.MenuItem { text: i18ndc("libkicker", "Suspend to RAM", "Sleep"); icon: "system-suspend"; visible: session.canSuspend; onClicked: { menu.close(); session.suspend() } }
        PlasmaExtras.MenuItem { text: i18nd("libkicker", "Restart"); icon: "system-reboot"; visible: session.canReboot; onClicked: { menu.close(); session.requestReboot() } }
        PlasmaExtras.MenuItem { text: i18nd("libkicker", "Shut Down"); icon: "system-shutdown"; visible: session.canShutdown; onClicked: { menu.close(); session.requestShutdown() } }
    }

    Actions { id: actions; menu: menu }
}
