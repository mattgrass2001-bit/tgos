// The choice of emoji after Meta+. in the place of KDE's window. KDE's program (plasma-desktop, emojier/app/emojier.cpp) shows what is in here, and once more when the keys are pressed again.
// Shaped and used like the clipboard of Meta+V: the search keeps the keyboard, the arrow keys move a mark, Enter copies and closes. No program may type into another one, so Ctrl+V does the rest.
pragma ComponentBehavior: Bound
import QtQuick
import org.kde.kirigami as Kirigami
import org.kde.layershell as Shell
import org.kde.plasma.components as PlasmaComponents
import org.kde.plasma.core as PlasmaCore
import org.kde.plasma.emoji
import org.kde.plasma.extras as Extras
import org.tgos.look

PlasmaCore.Window {
    id: window
    property bool had: false             // it had the keyboard, so losing it means that somebody went on to another window

    // in the middle of the screen that is used, and neither in the bar nor among the windows of Alt+Tab
    Shell.Window.scope: "emoji"
    Shell.Window.layer: Shell.Window.LayerTop
    Shell.Window.anchors: Shell.Window.AnchorNone
    Shell.Window.keyboardInteractivity: Shell.Window.KeyboardInteractivityOnDemand
    Shell.Window.wantsToBeOnActiveScreen: true
    width: board.implicitWidth + leftPadding + rightPadding
    height: board.implicitHeight + topPadding + bottomPadding
    title: i18nd("org.kde.plasma.emojier", "Emoji Selector")

    function leave(): void { visible = false }
    onActiveChanged: if (active) { had = true } else if (had && !menu.shown) { leave() }
    onVisibleChanged: if (visible) { had = active; board.appear() }          // a hidden window goes on saying that it is active
    Component.onCompleted: visible = true
    // What was copied is there only as long as this program is, until KDE's clipboard has read it. And whoever wants a second one gets the window at once
    Timer { interval: 60000; running: !window.visible; onTriggered: Qt.quit() }

    EmojiModel { id: every }
    RecentEmojiModel { id: recent }
    SearchModelFilter { id: found; search: board.asked; sourceModel: board.asked === "" && board.category === "Recent" ? recent : every }
    CategoryModelFilter { id: chosen; category: board.asked === "" ? board.category : "All"; sourceModel: found }

    mainItem: FocusScope {
        id: board
        readonly property real letters: Math.max(1, Kirigami.Theme.defaultFont.pointSize / 10)
        readonly property string asked: search.text.trim()
        property string category
        property bool variants: false    // of one emoji, for two people
        property bool tones: false       // the skin tones stand in the place of the categories
        property string copied: ""
        property Item over: null         // the pointer is on it
        readonly property Item named: over ?? grid.currentItem
        readonly property var hands: [
            { hand: "🖐️", tone: SkinTone.Neutral, text: Say.it(i18ndc("org.kde.plasma.emojier", "@action:inmenu Skin Tone", "Neutral")) },
            { hand: "🖐🏻", tone: SkinTone.Light, text: Say.it(i18ndc("org.kde.plasma.emojier", "@action:inmenu Skin Tone", "Light")) },
            { hand: "🖐🏼", tone: SkinTone.MediumLight, text: Say.it(i18ndc("org.kde.plasma.emojier", "@action:inmenu Skin Tone", "Medium Light")) },
            { hand: "🖐🏽", tone: SkinTone.Medium, text: Say.it(i18ndc("org.kde.plasma.emojier", "@action:inmenu Skin Tone", "Medium")) },
            { hand: "🖐🏾", tone: SkinTone.MediumDark, text: Say.it(i18ndc("org.kde.plasma.emojier", "@action:inmenu Skin Tone", "Medium Dark")) },
            { hand: "🖐🏿", tone: SkinTone.Dark, text: Say.it(i18ndc("org.kde.plasma.emojier", "@action:inmenu Skin Tone", "Dark")) }
        ]
        // in the order that everybody knows, with a leaf, a cup and a heart for what has no sign of its own; one that KDE adds comes last
        readonly property var known: [
            { name: "Recent", sign: "document-open-recent-symbolic", text: i18ndc("kio6", "@item The place group section name for recent dynamic lists", "Recent") },
            { name: "Smileys and Emotion", sign: "smiley", text: i18ndc("org.kde.plasma.emojier", "Emoji Category", "Smileys and Emotion") },
            { name: "People and Body", sign: "user", text: i18ndc("org.kde.plasma.emojier", "Emoji Category", "People and Body") },
            { name: "Animals and Nature", sign: "battery-profile-powersave-symbolic", text: i18ndc("org.kde.plasma.emojier", "Emoji Category", "Animals and Nature") },
            { name: "Food and Drink", sign: "system-suspend-inhibited", text: i18ndc("org.kde.plasma.emojier", "Emoji Category", "Food and Drink") },
            { name: "Travel and Places", sign: "globe", text: i18ndc("org.kde.plasma.emojier", "Emoji Category", "Travel and Places") },
            { name: "Activities", sign: "games-highscores", text: i18ndc("org.kde.plasma.emojier", "Emoji Category", "Activities") },
            { name: "Objects", sign: "camera-photo-symbolic", text: i18ndc("org.kde.plasma.emojier", "Emoji Category", "Objects") },
            { name: "Symbols", sign: "love-symbolic", text: i18ndc("org.kde.plasma.emojier", "Emoji Category", "Symbols") },
            { name: "Flags", sign: "flag", text: i18ndc("org.kde.plasma.emojier", "Emoji Category", "Flags") }
        ]
        readonly property var categories: known.filter(kind => kind.name === "Recent" || every.categories.includes(kind.name))
            .concat(every.categories.filter(name => !known.some(kind => kind.name === name)).map(name => ({ name: name, sign: "folder", text: name })))

        implicitWidth: Math.round(340 * letters)
        implicitHeight: 8 + 36 + 4 + 36 + 8 + 36 + 4 + 7 * Math.floor((implicitWidth - 16) / 9) + 36          // seven lines of nine
        focus: true
        LayoutMirroring.enabled: Application.layoutDirection === Qt.RightToLeft
        LayoutMirroring.childrenInherit: true

        function appear(): void { show(categories[recent.count > 0 ? 0 : 1].name) }
        function show(name: string): void {
            category = name;
            copied = "";
            search.text = "";
            begin(false);
        }
        function begin(two: bool): void {
            variants = two;
            tones = false;
            over = null;
            grid.currentIndex = two ? 0 : -1;
            grid.positionViewAtBeginning();
            search.forceActiveFocus();
        }
        function take(cell: Item, stay: bool): void {
            if (!cell) { return }
            const text = cell.display, name = cell.toolTip;
            CopyHelper.copyTextToClipboard(text);
            recent.includeRecent(text, name);
            copied = text;
            if (!stay) { window.leave() }
        }
        function skin(which: int): void { every.skinTone = hands[which].tone; tones = false; search.forceActiveFocus() }
        function zoom(by: int): void { every.emojiZoom = by === 0 ? 1 : Math.max(0.5, Math.min(2.75, every.emojiZoom + by * 0.25)) }
        function step(by: int): void {
            if (grid.count === 0) { return }
            grid.currentIndex = grid.currentIndex < 0 ? 0 : grid.currentIndex + by < 0 ? (by < -1 && !variants ? -1 : 0) : Math.min(grid.count - 1, grid.currentIndex + by);
            if (grid.currentIndex >= 0) { grid.positionViewAtIndex(grid.currentIndex, GridView.Contain); search.Accessible.announce(grid.currentItem?.toolTip ?? "", Accessible.Assertive) }
        }
        function back(): void {
            if (variants) { begin(false); hit() } else if (tones) { tones = false; search.forceActiveFocus() } else if (search.text !== "") { search.text = "" } else { window.leave() }
        }
        onAskedChanged: { copied = ""; begin(false); Qt.callLater(hit) }
        // The catalog's order counts words that only describe an emoji as much as its name. The mark goes to the best one: that is its name, its name begins with it, has it as a word, has it in it
        function hit(): void {
            if (asked === "" || grid.count === 0) { return }
            const word = asked.toLowerCase(), names = Array.from({ length: grid.count }, (_, i) => String(chosen.data(chosen.index(i, 0), Qt.ToolTipRole) ?? "").toLowerCase());
            const best = [name => name === word, name => name.startsWith(word + " "), name => ` ${name} `.includes(` ${word} `), name => name.includes(word)].map(fits => names.findIndex(fits)).find(i => i >= 0);
            grid.currentIndex = best ?? 0;
            grid.positionViewAtIndex(grid.currentIndex, GridView.Contain);
        }
        Keys.onEscapePressed: back()
        Instantiator {
            model: 6
            Shortcut { required property int index; sequence: "Ctrl+" + (index + 1); onActivated: board.skin(index) }
        }
        Shortcut { sequences: [StandardKey.ZoomIn, "Ctrl+="]; onActivated: board.zoom(1) }
        Shortcut { sequences: [StandardKey.ZoomOut]; onActivated: board.zoom(-1) }
        Shortcut { sequence: "Ctrl+0"; onActivated: board.zoom(0) }

        component Quiet: Push {
            PlasmaComponents.ToolTip.text: Accessible.name
            PlasmaComponents.ToolTip.visible: hovered && !down
            PlasmaComponents.ToolTip.delay: Kirigami.Units.toolTipDelay
        }

        Item {
            id: head
            x: 8
            y: 8
            width: parent.width - 16
            height: 36
            Quiet {
                id: arrow
                anchors.left: parent.left
                visible: board.variants
                text: i18ndc("plasma_applet_org.kde.plasma.systemtray", "@action:button", "Go Back")
                iconName: Application.layoutDirection === Qt.RightToLeft ? "go-next-symbolic" : "go-previous-symbolic"
                iconSize: 16
                onClicked: board.begin(false)
            }
            Title {
                anchors { left: arrow.visible ? arrow.right : parent.left; leftMargin: arrow.visible ? 4 : 10; right: ends.left; verticalCenter: parent.verticalCenter }
                text: board.variants ? Say.it(i18ndc("org.kde.plasma.emojier", "@title:window A two-tone skin variant can be selected here", "Select Variant")) : window.title
                horizontalAlignment: Text.AlignLeft
            }
            Row {
                id: ends
                anchors.right: parent.right
                Quiet {
                    visible: board.category === "Recent" && board.asked === "" && recent.count > 0 && !board.variants
                    text: i18nd("plasma_applet_org.kde.plasma.clipboard", "Clear History")
                    iconName: "edit-clear-history"
                    iconSize: 16
                    onClicked: { recent.clearHistory(); search.forceActiveFocus() }
                }
                Quiet {
                    readonly property var now: board.hands.find(one => one.tone === every.skinTone) ?? board.hands[0]
                    text: now.hand
                    Accessible.name: now.text
                    open: board.tones
                    onClicked: board.tones = !board.tones
                }
            }
        }

        Field {
            id: search
            anchors { top: head.bottom; topMargin: 4 }
            x: 8
            width: parent.width - 16
            leftPadding: Application.layoutDirection === Qt.RightToLeft ? 38 : 36
            rightPadding: Application.layoutDirection === Qt.RightToLeft ? 36 : 38
            focus: true
            horizontalAlignment: TextInput.AlignLeft
            placeholderText: i18nd("libplasma6", "Search")
            inputMethodHints: Qt.ImhNoPredictiveText
            // one ring, at the place that Enter would press
            background: Rectangle {
                readonly property bool ring: search.activeFocus && grid.currentIndex < 0
                radius: 8
                color: Qt.alpha(Kirigami.Theme.textColor, 0.07)
                border { width: ring ? 2 : 1; color: ring ? Kirigami.Theme.highlightColor : Qt.alpha(Kirigami.Theme.textColor, 0.14) }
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
                const marked = grid.currentIndex >= 0, ahead = Application.layoutDirection === Qt.RightToLeft ? Qt.Key_Left : Qt.Key_Right;
                event.accepted = true;
                if (event.key === Qt.Key_Return || event.key === Qt.Key_Enter || event.matches(StandardKey.Copy) && marked && selectedText === "") {
                    board.take(grid.currentItem ?? grid.itemAtIndex(0), event.modifiers & Qt.ShiftModifier);
                } else if (event.key === Qt.Key_Down) {
                    board.step(grid.columns);
                } else if (event.key === Qt.Key_Up && marked) {
                    board.step(-grid.columns);
                } else if (event.key === Qt.Key_PageDown) {
                    board.step(grid.columns * 5);
                } else if (event.key === Qt.Key_PageUp && marked) {
                    board.step(-grid.columns * 5);
                } else if ((event.key === Qt.Key_Left || event.key === Qt.Key_Right) && marked && (event.key !== ahead || cursorPosition === length)) {
                    board.step(event.key === ahead ? 1 : -1);
                } else if (event.key === Qt.Key_Menu && marked) {
                    menu.of(grid.currentItem);
                } else {
                    event.accepted = false;
                }
            }
        }

        Row {
            id: tabs
            anchors { top: search.bottom; topMargin: 8; horizontalCenter: parent.horizontalCenter }
            height: 36
            opacity: board.variants ? 0 : 1
            enabled: !board.variants
            Repeater {
                model: board.tones ? [] : board.categories
                Quiet {
                    required property var modelData
                    implicitWidth: Math.floor((board.width - 16) / board.categories.length)
                    text: modelData.text
                    iconName: modelData.sign
                    open: board.category === modelData.name && board.asked === ""
                    onClicked: board.show(modelData.name)
                }
            }
            Repeater {
                model: board.tones ? board.hands : []
                Quiet {
                    required property var modelData
                    required property int index
                    implicitWidth: Math.floor((board.width - 16) / 6)
                    text: modelData.hand
                    Accessible.name: modelData.text
                    open: every.skinTone === modelData.tone
                    onClicked: board.skin(index)
                }
            }
        }

        GridView {
            id: grid
            // two people of five tones each are a table of five by five, with one chosen already one of four by two
            readonly property int columns: board.variants ? (every.skinTone === SkinTone.Neutral ? 5 : 4) : Math.max(3, Math.round(9 / every.emojiZoom))
            anchors { top: tabs.bottom; topMargin: 4; bottom: foot.top; horizontalCenter: parent.horizontalCenter }
            width: columns * cellWidth
            cellWidth: Math.floor((board.width - 16) / Math.max(columns, board.variants ? 9 : 0))
            cellHeight: cellWidth
            model: board.variants ? every.twoToneEmojiModel : chosen
            currentIndex: -1
            clip: true
            boundsBehavior: Flickable.StopAtBounds
            keyNavigationEnabled: false
            highlightFollowsCurrentItem: false

            WheelHandler {
                acceptedModifiers: Qt.ControlModifier
                onWheel: event => board.zoom(event.angleDelta.y > 0 ? 1 : -1)
            }

            delegate: Item {
                id: cell
                required property var model
                required property int index
                required property string display
                required property string toolTip
                readonly property bool more: !board.variants && model.twoToneIndex > 0
                width: grid.cellWidth
                height: grid.cellHeight
                Accessible.role: Accessible.Button
                Accessible.name: toolTip
                Accessible.onPressAction: board.take(cell, false)

                Press { anchors { fill: parent; margins: 1 } hovered: hover.hovered; pressed: tap.pressed; chosen: cell.GridView.isCurrentItem }
                Text {
                    anchors.centerIn: parent
                    text: cell.display
                    textFormat: Text.PlainText
                    font { family: "emoji"; pixelSize: Math.round(cell.height * 0.62) }
                    scale: tap.pressed ? 0.92 : 1
                }
                // there are more of it
                Rectangle { visible: cell.more; anchors { right: parent.right; bottom: parent.bottom; margins: 4 } width: 4; height: 4; radius: width / 2; color: Kirigami.Theme.disabledTextColor }

                HoverHandler { id: hover; onHoveredChanged: { if (hovered) { board.over = cell; board.copied = "" } else if (board.over === cell) { board.over = null } } }
                TapHandler {
                    id: tap
                    onTapped: board.take(cell, point.modifiers & Qt.ShiftModifier)
                    onLongPressed: menu.of(cell)
                }
                TapHandler { acceptedButtons: Qt.RightButton; onTapped: menu.of(cell) }
            }
        }
        Bar { view: grid }

        Text {
            id: foot
            anchors { left: parent.left; right: parent.right; bottom: parent.bottom; leftMargin: 18; rightMargin: 18 }
            height: 36
            text: grid.count === 0 ? (board.asked === "" ? Say.it(i18ndc("org.kde.plasma.emojier", "@label placeholder for empty recent emoji list", "No recent emojis")) : i18nd("klipper", "No matches"))
                  : board.copied !== "" ? "✓ " + board.copied : board.named?.toolTip ?? ""
            textFormat: Text.PlainText
            color: Kirigami.Theme.disabledTextColor
            font: Kirigami.Theme.defaultFont
            elide: Text.ElideRight
            horizontalAlignment: Text.AlignLeft
            verticalAlignment: Text.AlignVCenter
            renderType: Text.NativeRendering
        }

        Extras.Menu {
            id: menu
            property Item cell: null
            readonly property bool shown: status === Extras.Menu.Open
            visualParent: cell
            placement: Extras.Menu.BottomPosedLeftAlignedPopup
            function of(item: Item): void { cell = item; openRelative() }
            Extras.MenuItem {
                visible: menu.cell?.more ?? false
                text: Say.it(i18ndc("org.kde.plasma.emojier", "@title:window A two-tone skin variant can be selected here", "Select Variant"))
                icon: "view-more-symbolic"
                onClicked: { every.twoToneEmojiModel.twoToneIndex = menu.cell.model.twoToneIndex; board.begin(true) }
            }
            Extras.MenuItem { text: i18ndc("org.kde.plasma.emojier", "@item:inmenu", "Copy Character"); icon: "edit-copy"; onClicked: board.take(menu.cell, false) }
            Extras.MenuItem { text: i18ndc("org.kde.plasma.emojier", "@item:inmenu", "Copy Description"); icon: "edit-copy"; onClicked: { CopyHelper.copyTextToClipboard(menu.cell.toolTip); window.leave() } }
        }
    }
}
