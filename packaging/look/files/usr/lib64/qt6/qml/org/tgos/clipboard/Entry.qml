// One thing that was copied: the beginning of a text, a picture, or files with their names. A press puts it on the clipboard again, and it can be dragged into a window.
// What else can be done with it stands at its end while the pointer or the keyboard is there; the text fades out below that and never moves.
import QtQuick
import QtQuick.Effects
import QtQuick.Templates as T
import org.kde.kirigami as Kirigami
import org.kde.plasma.components as PlasmaComponents
import org.tgos.look
import org.tgos.notices

T.AbstractButton {
    id: entry
    required property Item shelf
    required property var model
    required property int index
    required property string uuid
    required property int type
    required property bool starred
    property bool chosen: false          // by the keyboard
    property bool current: false         // it's on the clipboard now

    readonly property bool picture: type === 4
    readonly property bool files: type === 8
    readonly property string whole: picture ? "" : String(model.display ?? "")
    readonly property bool codable: !picture && !files && whole.length < 3000          // more doesn't fit into a code
    readonly property bool changeable: !picture && !files && whole.length < 500000     // Qt lays out all of a text at once, and the desktop stands still for so long
    readonly property bool blank: !/\S/.test(whole)
    readonly property string name: picture ? String(model.display).replace(/^\W+/, "") : files ? (names ?? []).map(f => f.name).join(", ") : body.words
    readonly property bool holds: tools.item?.activeFocus ?? false

    // the first files of a list that can have thousands
    readonly property var names: !files ? [] : whole.split(" ", 3).map(url => {
        const place = url.startsWith("file://") ? url.slice(7) : url, path = shelf.readable(place.length > 1 && place.endsWith("/") ? place.slice(0, -1) : place), cut = path.lastIndexOf("/");
        return { url: url, local: url.startsWith("file:"), name: url.startsWith("file:") ? path.slice(cut + 1) || "/" : path, folder: path.slice(0, cut) || "/" };
    })
    readonly property int more: files ? whole.split(" ").length - (names?.length ?? 0) : 0

    function enter(): void { tools.item?.enter() }

    implicitHeight: Math.max(40, body.height + 20)
    focusPolicy: Qt.NoFocus              // the search keeps the keyboard
    hoverEnabled: true
    Accessible.role: Accessible.ListItem
    Accessible.name: name
    Accessible.description: starred ? Say.it(i18nd("klipper", "Star")) : ""
    Accessible.selected: chosen
    onClicked: shelf.choose(entry)

    HoverHandler { id: over }
    readonly property bool shown: over.hovered && shelf.awake || chosen && (!shelf.awake || holds)

    DragHandler {
        target: null
        onActiveChanged: {
            if (active) {
                body.Drag.mimeData = entry.picture ? { "text/uri-list": [entry.model.decoration] } : entry.files ? { "text/uri-list": entry.whole.split(" ") } : { "text/plain": entry.whole };
            }
            body.Drag.active = active;
        }
    }

    background: Press { hovered: over.hovered && entry.shelf.awake; pressed: entry.down; chosen: entry.chosen }

    contentItem: Item {
        id: inside

        // what fades out below the buttons
        Item {
            id: veil
            property real drawn: entry.shown ? 1 : 0
            Behavior on drawn { NumberAnimation { duration: Kirigami.Units.shortDuration; easing.type: Easing.OutCubic } }
            anchors.fill: parent
            clip: GraphicsInfo.api === GraphicsInfo.Software
            layer.enabled: drawn > 0 && GraphicsInfo.api !== GraphicsInfo.Software
            layer.effect: MultiEffect { maskEnabled: true; maskThresholdMin: 0.5; maskSpreadAtMin: 1; maskSource: mask }

            Item {
                id: body
                readonly property string words: plain.words
                readonly property Item what: entry.picture ? photo.item : entry.files ? papers.item : plain
                x: entry.mirrored ? parent.width - width - 10 : 10
                y: entry.picture || height > 20 ? 10 : Math.round((entry.height - height) / 2)
                width: parent.width - 20 - 26 * (entry.current ? 2 : 1)
                height: what?.implicitHeight ?? 0
                Drag.dragType: Drag.Automatic
                Drag.supportedActions: Qt.CopyAction

                Text {
                    id: plain
                    // Only the beginning of a text that can have millions of letters. Empty lines and the space before a line would use up the three lines
                    readonly property string words: {
                        if (entry.picture || entry.files) { return "" }
                        if (entry.blank) { return entry.whole === "" ? "…" : entry.whole.slice(0, 40).replace(/\r\n|\r|\n/g, "↵").replace(/\t/g, "⇥").replace(/\s/g, "␣") }
                        const from = entry.whole.search(/\S/), last = entry.whole.charCodeAt(from + 999);
                        return entry.whole.slice(from, from + (last >= 0xd800 && last < 0xdc00 ? 999 : 1000)).replace(/\s*[\r\n]\s*/g, "\n").replace(/[^\S\n]+/g, " ").replace(/\s+$/, "");
                    }
                    width: parent.width
                    text: words
                    textFormat: Text.PlainText
                    color: entry.blank ? Kirigami.Theme.disabledTextColor : Kirigami.Theme.textColor
                    font: Kirigami.Theme.defaultFont
                    wrapMode: Text.WrapAtWordBoundaryOrAnywhere
                    maximumLineCount: 3
                    elide: Text.ElideRight
                    horizontalAlignment: Text.AlignLeft
                    renderType: Text.NativeRendering
                }
                Loader { id: photo; anchors.left: parent.left; active: entry.picture; sourceComponent: Photo { across: body.width } }
                Loader { id: papers; active: entry.files; width: parent.width; sourceComponent: Papers {} }
            }

            // the one on the clipboard, and a star
            Row {
                anchors { right: parent.right; rightMargin: 10 }
                y: Math.round(entry.shelf.middle) - 8
                spacing: 6
                layoutDirection: Qt.LeftToRight
                Kirigami.Icon { visible: entry.current; width: 16; height: 16; source: "checkmark"; color: Kirigami.Theme.linkColor; isMask: true }
                Kirigami.Icon { visible: entry.starred; width: 16; height: 16; source: "starred-symbolic"; color: Kirigami.Theme.linkColor; isMask: true }
            }
        }
        Item {
            id: mask
            anchors.fill: parent
            visible: false
            layer.enabled: veil.layer.enabled
            Rectangle {
                id: fade
                readonly property real wide: entry.picture || entry.files ? 84 : 144         // the buttons
                readonly property real solid: Math.max(0, 1 - (wide + 50) / width)
                readonly property real gone: Math.max(0, 1 - (wide + 10) / width)
                readonly property color away: Qt.rgba(0, 0, 0, 1 - veil.drawn)
                anchors.fill: parent
                gradient: Gradient {
                    orientation: Gradient.Horizontal
                    GradientStop { position: 0; color: entry.mirrored ? fade.away : "black" }
                    GradientStop { position: entry.mirrored ? 1 - fade.gone : fade.solid; color: entry.mirrored ? fade.away : "black" }
                    GradientStop { position: entry.mirrored ? 1 - fade.solid : fade.gone; color: entry.mirrored ? "black" : fade.away }
                    GradientStop { position: 1; color: entry.mirrored ? "black" : fade.away }
                }
            }
        }

        Loader {
            id: tools
            anchors { right: parent.right; rightMargin: 6 }
            y: Math.round(entry.shelf.middle) - 12
            active: entry.shown || veil.drawn > 0
            sourceComponent: Tools { opacity: veil.drawn }
        }
    }

    // A small picture of it. Of a very long or a very tall one only the middle: all of it would be a hair
    component Photo: Round {
        id: frame
        property real across
        readonly property size full: entry.model.imageSize ?? Qt.size(0, 0)
        readonly property bool known: full.width > 0 && full.height > 0
        readonly property real part: known ? Math.min(1, 120 / full.height, across / full.width) : 1
        implicitWidth: Math.round(known ? Math.max(full.width * part, Math.min(32, full.width)) : 213)
        implicitHeight: Math.round(known ? Math.max(full.height * part, Math.min(32, full.height)) : 120)
        readonly property bool tiny: Math.min(width, height) < 32
        radius: tiny ? 4 : 8
        Image {
            id: shot
            anchors.fill: parent
            asynchronous: true
            source: frame.known ? entry.model.decoration : ""
            sourceSize: Qt.size(Math.ceil(frame.implicitWidth * Screen.devicePixelRatio), Math.ceil(frame.implicitHeight * Screen.devicePixelRatio))
            fillMode: Image.PreserveAspectCrop
            smooth: true
        }
        Skeleton { anchors.fill: parent; radius: frame.radius; visible: shot.status === Image.Loading }
        // too large to be kept, or gone
        Rectangle {
            anchors.fill: parent
            radius: frame.radius
            visible: shot.status === Image.Null || shot.status === Image.Error
            color: Qt.alpha(Kirigami.Theme.textColor, 0.07)
            Kirigami.Icon { anchors.centerIn: parent; width: 22; height: 22; source: "image-missing"; color: Kirigami.Theme.disabledTextColor; isMask: true }
        }
        Rectangle { anchors.fill: parent; radius: frame.radius; color: "transparent"; border { width: 1; color: Qt.alpha(Kirigami.Theme.textColor, 0.1) } }
    }

    // files: a sign and the name of each, and of a single one the folder too
    component Papers: Column {
        id: pile
        spacing: 6
        Repeater {
            model: entry.names
            Item {
                id: paper
                required property var modelData
                readonly property bool alone: entry.names.length === 1 && modelData.local
                width: pile.width
                height: Math.max(22, both.height)
                Round {
                    id: sign
                    anchors { left: parent.left; verticalCenter: parent.verticalCenter }
                    width: 22
                    height: 22
                    radius: 4
                    visible: paper.modelData.local
                    Image {
                        anchors.fill: parent
                        asynchronous: true
                        source: paper.modelData.local ? "image://klipperpreview/" + paper.modelData.url : ""
                        sourceSize: Qt.size(Math.ceil(22 * Screen.devicePixelRatio), Math.ceil(22 * Screen.devicePixelRatio))
                        fillMode: Image.PreserveAspectCrop
                    }
                }
                Column {
                    id: both
                    anchors { left: parent.left; leftMargin: sign.visible ? 34 : 0; right: parent.right; verticalCenter: parent.verticalCenter }
                    spacing: 1
                    Text {
                        width: parent.width
                        text: paper.modelData.name
                        textFormat: Text.PlainText
                        color: Kirigami.Theme.textColor
                        font: Kirigami.Theme.defaultFont
                        elide: Text.ElideMiddle
                        horizontalAlignment: Text.AlignLeft
                        renderType: Text.NativeRendering
                    }
                    Text {
                        width: parent.width
                        visible: paper.alone
                        text: paper.modelData.folder.replace(/^.*\/(?=.)/, "")
                        textFormat: Text.PlainText
                        color: Kirigami.Theme.disabledTextColor
                        font: Fonts.small
                        elide: Text.ElideRight
                        horizontalAlignment: Text.AlignLeft
                        renderType: Text.NativeRendering
                    }
                }
            }
        }
        Text {
            anchors { left: parent.left; leftMargin: 34 }
            visible: entry.more > 0
            text: "+" + entry.more
            textFormat: Text.PlainText
            color: Kirigami.Theme.disabledTextColor
            font: Fonts.small
            renderType: Text.NativeRendering
        }
    }

    component Quiet: Push {
        id: quiet
        property bool lit: false
        implicitWidth: 24
        implicitHeight: 24
        contentItem: Item {
            Kirigami.Icon {
                anchors.centerIn: parent
                width: 16
                height: 16
                source: quiet.iconName
                color: quiet.lit ? Kirigami.Theme.linkColor : Kirigami.Theme.textColor
                isMask: true
                scale: quiet.down ? 0.92 : 1
            }
        }
        PlasmaComponents.ToolTip.text: text
        PlasmaComponents.ToolTip.visible: hovered && !down
        PlasmaComponents.ToolTip.delay: Kirigami.Units.toolTipDelay
    }
    component Tools: FocusScope {
        id: set
        readonly property var there: [act, code, change, away, star].filter(b => b.visible && b.enabled)
        implicitWidth: row.width
        implicitHeight: row.height
        function enter(): void { there[0].forceActiveFocus(Qt.TabFocusReason) }
        Keys.onPressed: event => {
            if (event.key !== Qt.Key_Left && event.key !== Qt.Key_Right) { return }
            const next = there.findIndex(b => b.activeFocus) + ((event.key === Qt.Key_Right) !== entry.mirrored ? 1 : -1);
            if (next < 0) { entry.shelf.back() } else if (next < there.length) { there[next].forceActiveFocus(Qt.TabFocusReason) }
            event.accepted = true;
        }
        Row {
            id: row
            spacing: 6
            Quiet { id: act; iconName: "system-run-symbolic"; text: Say.it(i18nd("klipper", "Invoke action")); onClicked: entry.shelf.history.invokeAction(entry.uuid) }
            Quiet { id: code; visible: !entry.picture && !entry.files; enabled: entry.codable; iconName: "view-barcode-qr"; text: Say.it(i18nd("klipper", "Show QR code")); onClicked: entry.shelf.showCode(entry) }
            Quiet { id: change; visible: code.visible; enabled: entry.changeable; iconName: "document-edit-symbolic"; text: Say.it(i18nd("klipper", "Edit contents")); onClicked: entry.shelf.showChange(entry) }
            Quiet { id: away; iconName: "edit-delete-symbolic"; text: Say.it(i18nd("klipper", "Remove from history")); onClicked: entry.shelf.remove(entry) }
            // where the star of a line stands without the pointer, so that nobody who presses it hits another button
            Quiet { id: star; lit: entry.starred; iconName: "starred-symbolic"; text: entry.starred ? Say.it(i18nd("klipper", "Remove Star")) : Say.it(i18nd("klipper", "Star")); onClicked: { entry.shelf.stirs = true; entry.model.starred = !entry.starred } }
        }
    }
}
