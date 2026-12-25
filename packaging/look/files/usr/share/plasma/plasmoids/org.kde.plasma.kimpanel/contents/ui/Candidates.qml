// The words to choose from while somebody writes Chinese, Japanese or Korean, beside the text. The input method has the keyboard and says what is chosen; nothing here can be pressed,
// so that a press goes to the program below and its own menus stay open.
import QtQuick
import org.kde.kirigami as Kirigami
import org.kde.layershell as Shell
import org.kde.plasma.core as PlasmaCore
import org.kde.plasma.plasmoid
import plasma.applet.org.kde.plasma.kimpanel as Kde

PlasmaCore.Window {
    id: window
    required property Kde.Kimpanel method

    // What is shown. The input method sends each change in several parts, and all of them have to come in one picture
    property var labels: []
    property var words: []
    property int at: -1
    property bool before: false          // there are more pages
    property bool after: false
    property bool upright: false
    property string typed                // not yet a word, with the caret in it
    property int caret: 0
    property string hint

    readonly property font letters: Plasmoid.configuration.use_default_font ? Kirigami.Theme.defaultFont : Plasmoid.configuration.font
    readonly property int line: Math.max(32, Math.ceil(measure.height) + 12)
    readonly property rect spot: method.spotRect
    readonly property rect room: places.geometryForPoint(spot.x, spot.y)        // the screen where the text is
    readonly property real scale: places.devicePixelRatioForPoint(spot.x, spot.y)
    readonly property int most: Math.min(room.width / scale - 48, Math.round(680 * Math.max(1, letters.pointSize / 10)))        // two pop-ups: a longer row breaks

    // KDE's own is a tooltip that belongs to no window, and Wayland does not show one of those
    flags: Qt.WindowTransparentForInput | Qt.WindowDoesNotAcceptFocus
    Shell.Window.scope: "input-method"
    Shell.Window.layer: Shell.Window.LayerOverlay
    Shell.Window.keyboardInteractivity: Shell.Window.KeyboardInteractivityNone
    Shell.Window.wantsToBeOnActiveScreen: true        // where somebody writes
    Shell.Window.exclusionZone: -1        // counted from the edge of the screen and not from the bar

    function take(): void {
        const list = method.lookupTableVisible, count = list ? Math.min(method.labels.length, method.texts.length) : 0;
        labels = Array.from(method.labels).slice(0, count);
        words = Array.from(method.texts).slice(0, count);
        at = method.lookupTableCursor;
        before = list && method.hasPrev;
        after = list && method.hasNext;
        upright = method.lookupTableLayout === 1 || method.lookupTableLayout === 0 && Plasmoid.configuration.vertical_lookup_table;
        typed = method.preeditVisible ? method.preeditText : "";
        caret = Array.from(typed).slice(0, Math.max(0, method.caretPos)).join("").length;        // counted in whole signs there
        hint = method.auxVisible ? method.auxText : "";
        fit();
        visible = count > 0 || typed !== "" || hint !== "";
    }
    // Below the line that is written, above it where there is no room, and never over it or outside the screen. It is held at the edge that it does not grow away from: then
    // it stands still while the words change
    function place(): void {
        // the input method counts the pixels of a screen, a window's place is in points
        const width = needed.width, height = needed.height, wide = room.width / scale, high = room.height / scale, left = Math.max(8, (spot.x - room.x) / scale), top = (spot.y - room.y) / scale, foot = top + spot.height / scale + 6;
        const over = high - top + (spot.height > 0 ? 6 : 40), below = foot + height + 8 <= high || over + height + 8 > high, right = left + width + 8 > wide;
        Shell.Window.anchors = (below ? Shell.Window.AnchorTop : Shell.Window.AnchorBottom) | (right ? Shell.Window.AnchorRight : Shell.Window.AnchorLeft);
        Shell.Window.margins.left = right ? 0 : left;
        Shell.Window.margins.right = right ? 8 : 0;
        Shell.Window.margins.top = below ? Math.max(8, Math.min(foot, high - height - 8)) : 0;
        Shell.Window.margins.bottom = below ? 0 : Math.max(8, over);
    }
    onSpotChanged: place()

    // While it grows quickly, the window manager can still confirm an older size, and the window would stay at that one
    readonly property size needed: Qt.size(sheet.width + leftPadding + rightPadding, sheet.height + topPadding + bottomPadding)
    function fit(): void { width = needed.width; height = needed.height; place() }
    onNeededChanged: Qt.callLater(fit)
    onWidthChanged: Qt.callLater(fit)
    onHeightChanged: Qt.callLater(fit)

    // Nothing here is placed by a layout or a positioner: they only measure what is on the screen already, and the window has to know its size before it comes
    mainItem: Item {
        id: sheet
        readonly property bool turned: Application.layoutDirection === Qt.RightToLeft
        width: Math.max(head.visible ? head.wanted : 0, list.wide, 32)
        height: Math.max(32, (head.visible ? head.height + (list.high > 0 ? 2 : 0) : 0) + list.high)

        FontMetrics { id: measure; font: window.letters }
        Kde.Screen { id: places }
        Timer { id: soon; interval: 1; onTriggered: window.take() }
        Connections {
            target: window.method
            function onAuxTextChanged(): void { soon.restart() }
            function onPreeditTextChanged(): void { soon.restart() }
            function onLookupTableChanged(): void { soon.restart() }
        }

        component Word: Text {
            textFormat: Text.PlainText
            color: Kirigami.Theme.textColor
            font: window.letters
            horizontalAlignment: Text.AlignLeft
            renderType: Text.NativeRendering
        }

        Item {
            id: head
            readonly property real start: about.visible ? about.width + 8 : 0
            readonly property real wanted: start + (writing.visible ? writing.width : -8) + 20
            LayoutMirroring.enabled: sheet.turned
            LayoutMirroring.childrenInherit: true
            visible: window.typed !== "" || window.hint !== ""
            width: parent.width
            height: Math.max(window.line, writing.height + 12)
            Word {
                id: about
                anchors { left: parent.left; leftMargin: 10; verticalCenter: parent.verticalCenter }
                visible: text !== ""
                width: Math.min(implicitWidth, window.most / 2)
                text: window.hint
                color: Kirigami.Theme.disabledTextColor
                elide: Text.ElideRight
            }
            // a field that nobody can write in: it knows the place of the caret in every script
            TextEdit {
                id: writing
                anchors { left: parent.left; leftMargin: 10 + head.start; verticalCenter: parent.verticalCenter }
                visible: window.typed !== ""
                width: Math.min(Math.ceil(plain.advanceWidth) + 2, window.most - head.start - 20)
                readOnly: true
                activeFocusOnPress: false
                text: window.typed
                textFormat: TextEdit.PlainText
                wrapMode: TextEdit.Wrap
                color: Kirigami.Theme.textColor
                font: window.letters
                horizontalAlignment: TextEdit.AlignLeft
                renderType: TextEdit.NativeRendering
                TextMetrics { id: plain; text: window.typed; font: window.letters }
                Rectangle {
                    readonly property rect at: { writing.width; writing.text; return writing.positionToRectangle(Math.min(window.caret, writing.length)) }
                    x: at.x
                    y: at.y
                    width: 1
                    height: at.height
                    color: Kirigami.Theme.textColor
                }
            }
        }

        Item {
            id: list
            readonly property var items: [...Array(entries.count).keys()].map(i => entries.itemAt(i)).filter(item => item !== null).concat(more.visible ? more : [])
            // where each word stands: below each other, or beside each other until the row is full
            readonly property var map: {
                const map = [];
                let x = 0, y = 0, row = 0, wide = 0;
                for (const item of items) {
                    if (x > 0 && (window.upright || x + item.wanted > window.most)) { x = 0; y += row + 2; row = 0 }
                    map.push({ x: x, y: y });
                    x += item.wanted + 2;
                    row = Math.max(row, item.height);
                    wide = Math.max(wide, x - 2);
                }
                return { places: map, wide: wide, high: y + row };
            }
            readonly property real wide: map.wide
            readonly property real high: map.high
            y: sheet.height - high
            width: parent.width
            height: high
            Accessible.role: Accessible.List
            Accessible.name: Plasmoid.title

            component Entry: Item {
                property int place
                property real wanted
                readonly property var spot: list.map.places[place] ?? { x: 0, y: 0 }
                width: window.upright ? list.width : wanted
                x: sheet.turned ? list.width - spot.x - width : spot.x
                y: spot.y
                LayoutMirroring.enabled: sheet.turned
                LayoutMirroring.childrenInherit: true
            }
            Repeater {
                id: entries
                model: window.words.length        // and not the list: the lines stay while somebody writes, only their words change
                Entry {
                    id: entry
                    required property int index
                    readonly property bool chosen: index === window.at
                    place: index
                    wanted: number.width + word.width + 28
                    height: Math.max(window.line, word.height + 12)
                    Accessible.role: Accessible.ListItem
                    Accessible.name: word.text
                    Accessible.selected: chosen
                    Rectangle { anchors.fill: parent; radius: 8; color: Kirigami.Theme.highlightColor; visible: entry.chosen }
                    Word {
                        id: number
                        anchors { left: parent.left; leftMargin: 10 }
                        y: word.y + (word.height / Math.max(1, word.lineCount) - height) / 2        // letters of another font make a higher line
                        text: window.labels[entry.index] ?? ""
                        color: entry.chosen ? Kirigami.Theme.highlightedTextColor : Kirigami.Theme.disabledTextColor
                    }
                    Word {
                        id: word
                        anchors { left: number.right; leftMargin: 8; verticalCenter: parent.verticalCenter }
                        width: Math.min(Math.ceil(implicitWidth), window.most - number.width - 28)
                        text: window.words[entry.index] ?? ""
                        color: entry.chosen ? Kirigami.Theme.highlightedTextColor : Kirigami.Theme.textColor
                        wrapMode: Text.Wrap
                        maximumLineCount: 2        // some input methods offer what was copied, a whole page of it
                        elide: Text.ElideRight
                    }
                }
            }
            Entry {
                id: more
                visible: window.before || window.after
                place: window.words.length
                wanted: 58
                height: window.upright ? 24 : window.line
                component Way: Kirigami.Icon {
                    property bool lit
                    anchors.verticalCenter: parent.verticalCenter
                    width: 16
                    height: 16
                    opacity: lit ? 1 : 0.32
                }
                Way { id: back; anchors { left: parent.left; leftMargin: 10 } source: window.upright ? "go-up-symbolic" : sheet.turned ? "go-next-symbolic" : "go-previous-symbolic"; lit: window.before }
                Way { anchors { left: back.right; leftMargin: 6 } source: window.upright ? "go-down-symbolic" : sheet.turned ? "go-previous-symbolic" : "go-next-symbolic"; lit: window.after }
            }
        }
    }
}
