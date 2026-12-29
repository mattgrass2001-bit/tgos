// One notice: from whom, what it says, and what can be done about it. The same in the corner of the screen and in the list. No text of it is cut off: what is
// longer than there is room for can be scrolled.
import QtQuick
import QtQuick.Layouts
import org.kde.coreaddons as Core
import org.kde.kcmutils as Settings
import org.kde.kirigami as Kirigami
import org.kde.notificationmanager as Notices
import org.kde.plasma.extras as Extras
import org.tgos.look

FocusScope {
    id: card

    required property var note           // what KDE's model says about it
    required property var model          // that model, which also does what is pressed
    required property int row
    property bool listed: false          // a line of the list, and not on the screen by itself
    property bool together: false        // there, below the name of its program
    property bool ready: true            // a press counts. Not in the first moment on the screen: that press was meant for something else
    property int bleed: 0                // how far the ground reaches over the edge
    property real room: 320              // how high the text may get before it scrolls
    readonly property string way: Ways.to(note)       // where a press leads
    property bool openable: way !== ""
    property double now: Date.now()      // for "5 min ago"

    property bool answering: false       // somebody writes a reply
    property real slid: 0                // how far it went down, or up, below the pointer since that was moved last
    readonly property bool under: over.hovered && over.point.position.y + slid >= 0 && over.point.position.y + slid < height
    readonly property bool touched: under || (menu?.open ?? false) || (preview.item?.busy ?? false)
    readonly property bool unsent: answering && (doing.item?.unsent ?? false)
    signal opened                        // pressed, and there is something to open
    signal wantsKeyboard
    signal leaves                        // a file of it was opened: whoever shows this card makes room for that program
    signal closed                        // somebody closed it here

    readonly property bool mirrored: Application.layoutDirection === Qt.RightToLeft
    readonly property var at: model.index(row, 0)
    readonly property bool job: note.type === Notices.Notifications.JobType
    readonly property bool ended: job && note.jobState === Notices.Notifications.JobStateStopped
    readonly property bool paused: job && note.jobState === Notices.Notifications.JobStateSuspended
    readonly property var details: note.jobDetails ?? null
    readonly property var target: details?.effectiveDestUrl ?? ""
    readonly property int after: note.resident ? Notices.Notifications.None : Notices.Notifications.Close
    readonly property bool hasPicture: note.image !== undefined && note.image !== null
    // a sign that is not the program's own one, or a phone's or a web page's words, say from whom they are
    readonly property string from: together ? note.originName ?? "" : listed ? [note.applicationName, note.originName].filter(t => t).join(" · ") : note.desktopEntry === "org.tgos.Dashboard" ? "" : note.originName ? [note.applicationName, note.originName].filter(t => t).join(" · ")
                                   : hasPicture || !note.applicationIconName || (note.iconName && note.iconName !== note.applicationIconName) ? note.applicationName ?? "" : ""
    readonly property var answers: {
        const names = note.actionNames ?? [], labels = note.actionLabels ?? [], list = [];
        names.forEach((name, i) => { if (labels[i]) { list.push({ name: name, label: labels[i] }) } });
        return list;
    }

    // The words of a warning of TGOS name the disk or the device, and the program that opens doesn't: they stay to be read again. A page of TGOS Security says it all itself
    readonly property bool lasts: note.hints?.["x-tgos-opens"] !== undefined && note.timeout === 0 && !way.startsWith("page ")
    // It isn't over when somebody has looked at the place that it is about: it still asks something, and to close it would be an answer, or it still copies
    readonly property bool goesOn: answers.length > 0 || note.hasReplyAction === true || job && !ended || lasts
    // Plasma closes a notice with its action, but not one that came through the portal, as those of many Flatpak programs do. It has numbers of its own for them
    readonly property bool portal: Number(note.notificationId) >= 0x80000000

    implicitHeight: body.implicitHeight
    Accessible.role: Accessible.Notification
    Accessible.name: title.text
    Accessible.description: note.accessibleDescription || plain(words.text)

    function kde(text: string): string { return i18nd("plasma_applet_org.kde.plasma.notifications", text) }
    // as it is read: KDE's service makes markup of new lines and quotation marks
    function plain(text: string): string {
        const signs = { "lt": "<", "gt": ">", "quot": "\"", "apos": "'", "#39": "'", "nbsp": " ", "amp": "&" };
        return text.replace(/<br\s*\/?>/gi, "\n").replace(/<[^>]*>/g, "").replace(/&(lt|gt|quot|apos|#39|nbsp|amp);/g, (_, sign) => signs[sign]);
    }
    function close(): void { closed(); model.close(at) }
    function open(): void { if (unsent) { wantsKeyboard() } else if (ready && openable) { opened() } }      // a press beside the field throws no reply away
    function act(name: string): void { model.invokeAction(at, name, after); answered() }
    function answered(): void { if (portal && !note.resident) { model.close(at) } }
    // whoever shows the card calls it. True: the notice is left as it is. Its program has heard of the press and takes it away, or nothing could be opened
    function go(): bool {
        if (way === "default") {
            model.invokeDefaultAction(at, after);
            if (portal) { Ways.expect(note.desktopEntry) }
            answered();
        } else if (way.startsWith("press ")) {
            act(way.slice(6));
        } else {
            return !Ways.go(way);
        }
        return true;
    }
    function show(url: var): void {
        if (/^file:/.test(url)) { Ways.view(String(url)) } else { Qt.openUrlExternally(url) }
        leaves();
    }
    function age(): string {
        const since = isNaN(note.updated) ? note.created : note.updated, minutes = Math.floor((now - since.getTime()) / 60000);
        return minutes < 1 ? i18ndc("plasma_applet_org.kde.plasma.notifications", "Notification was added less than a minute ago, keep short", "Just now")
             : minutes < 60 ? i18ndcp("plasma_applet_org.kde.plasma.notifications", "Notification was added minutes ago, keep short", "%1 min ago", "%1 min ago", minutes)
             : minutes < 22 * 60 ? since.toLocaleTimeString(Qt.locale(), Locale.ShortFormat) : Core.Format.formatRelativeDate(since, Locale.ShortFormat);
    }
    function amount(): string {
        const all = details?.totalBytes ?? 0, now = details?.processedBytes ?? 0, parts = [];
        if (all > 0 && now > 0 && now <= all) {
            parts.push(i18ndc("plasma_applet_org.kde.plasma.notifications", "How many bytes have been copied", "%2 of %1", Core.Format.formatByteSize(all), Core.Format.formatByteSize(now)));
        } else if (now > 0) {
            parts.push(Core.Format.formatByteSize(now));
        }
        if (paused) {
            return parts.join(" · ");
        }
        if (details?.speed > 0) {
            parts.push(i18ndc("plasma_applet_org.kde.plasma.notifications", "Bytes per second", "%1/s", Core.Format.formatByteSize(details.speed)));
            const rest = (all - now) / details.speed, words = "plasma_applet_org.kde.plasma.notifications";
            if (rest >= 1 && rest < 60) {
                parts.push(i18ndcp(words, "seconds remaining, keep short", "%1 s remaining", "%1 s remaining", Math.round(rest)));
            } else if (rest >= 60 && rest < 3600) {
                parts.push(i18ndcp(words, "minutes remaining, keep short", "%1 min remaining", "%1 min remaining", Math.round(rest / 60)));
            } else if (rest >= 3600 && rest < 5 * 3600) {
                parts.push(i18ndcp(words, "hours remaining, keep short", "%1 h remaining", "%1 h remaining", Math.round(rest / 3600)));
            }
        }
        return parts.join(" · ");
    }

    HoverHandler {
        id: over
        property real wasX: -1
        property real wasY: -1
        // Qt also says so with each new picture, while the pointer rests
        onPointChanged: if (point.position.x !== wasX || point.position.y !== wasY) { wasX = point.position.x; wasY = point.position.y; card.slid = 0 }
    }
    // from the keyboard, in the list
    readonly property bool chosen: listed && Window.activeFocusItem === card
    Keys.enabled: listed
    Keys.onReturnPressed: event => { if (chosen) { open() } else { event.accepted = false } }
    Keys.onEnterPressed: event => { if (chosen) { open() } else { event.accepted = false } }
    Keys.onSpacePressed: event => { if (chosen) { open() } else { event.accepted = false } }
    Keys.onDeletePressed: if (note.closable) { close() }          // also from one of its buttons

    // the whole card is pressed when there is something behind it
    component Whole: MouseArea {
        acceptedButtons: Qt.LeftButton | Qt.MiddleButton | Qt.RightButton
        cursorShape: card.openable ? Qt.PointingHandCursor : Qt.ArrowCursor
        onClicked: mouse => {
            if (mouse.button === Qt.RightButton) {
                if (!card.menu) { card.menu = choices.createObject(card) }
                card.menu.show(this, mouse.x, mouse.y);
            } else if (mouse.button === Qt.MiddleButton) {
                if (card.note.closable) { card.close() }
            } else {
                card.open();
            }
        }
    }
    Press {
        anchors { fill: parent; margins: -card.bleed }
        radius: card.listed ? 8 : 16
        hovered: card.openable && card.ready && card.under
        pressed: card.openable && card.ready && (ground.pressedButtons | inside.pressedButtons) & Qt.LeftButton
        chosen: card.chosen
    }
    Whole { id: ground; anchors { fill: parent; margins: -card.bleed } }

    // A panel full of notices opens at once because each one makes only what it shows: its menu comes with the first right-click, the buttons where there are any
    property Item menu: null
    Component {
        id: choices
        Item {
            readonly property bool open: list.status === Extras.Menu.Open
            function show(where: Item, x: real, y: real): void { list.visualParent = where; list.open(x, y) }
            TextEdit { id: copier; visible: false }
            Extras.Menu {
                id: list
                Extras.MenuItem {
                    text: i18ndc("plasma_applet_org.kde.plasma.notifications", "@action:inmenu", "Copy")
                    icon: "edit-copy"
                    onClicked: { copier.text = title.text + "\n" + card.plain(words.text); copier.selectAll(); copier.copy() }
                }
                Extras.MenuItem {
                    text: card.note.configureActionLabel || i18nd("plasma_applet_org.kde.plasma.notifications", "Configure")
                    icon: "configure"
                    visible: card.note.configurable ?? false
                    onClicked: card.model.configure(card.at)
                }
                Extras.MenuItem {
                    text: i18nd("plasma_applet_org.kde.plasma.notifications", "Close")
                    icon: "window-close"
                    visible: card.note.closable ?? true
                    onClicked: card.close()
                }
            }
        }
    }

    ColumnLayout {
        id: body
        width: card.width
        spacing: 12

        RowLayout {
            Layout.fillWidth: true
            spacing: 12

            Item {
                Layout.alignment: Qt.AlignTop
                implicitWidth: holding.active ? 44 : 32
                implicitHeight: implicitWidth
                Loader { id: holding; active: (card.note.hints?.["x-tgos-hold"] ?? 0) > 0; sourceComponent: Holding { time: card.note.hints["x-tgos-hold"] } }
                Picture {
                    anchors.fill: parent
                    visible: !holding.active
                    cut: card.hasPicture
                    source: card.hasPicture ? card.note.image : card.note.iconName || card.note.applicationIconName || "dialog-information"
                }
                Kirigami.Icon {
                    anchors { right: parent.right; bottom: parent.bottom; margins: -4 }
                    width: 16
                    height: 16
                    visible: card.hasPicture && source !== "" && valid
                    source: card.note.applicationIconName ?? ""
                }
            }

            Item {
                Layout.fillWidth: true
                implicitHeight: Math.max(holding.active ? 44 : 32, Math.min(texts.implicitHeight, card.room))
                Flickable {
                    id: view
                    anchors.fill: parent
                    contentHeight: Math.max(height, texts.implicitHeight)
                    interactive: texts.implicitHeight > height + 1
                    boundsBehavior: Flickable.StopAtBounds
                    clip: interactive
                    Whole { id: inside; width: view.width; height: view.contentHeight }

                    Column {
                        id: texts
                        width: view.width - (view.interactive ? 10 : 0)
                        spacing: 2
                        // a single line of text stands beside the middle of the picture
                        y: Math.max(0, Math.round((view.height - implicitHeight) / 2))

                        Text {
                            width: parent.width
                            rightPadding: card.listed || card.mirrored ? 0 : 28
                            leftPadding: card.listed || !card.mirrored ? 0 : 28
                            visible: text !== ""
                            text: [card.from, card.listed ? card.age() : ""].filter(t => t).join(" · ")
                            textFormat: Text.PlainText
                            color: Kirigami.Theme.disabledTextColor
                            font: Fonts.small
                            wrapMode: Text.Wrap
                            horizontalAlignment: Text.AlignLeft
                            renderType: Text.NativeRendering
                        }
                        Title {
                            id: title
                            width: parent.width
                            rightPadding: card.mirrored ? 0 : 28            // where the cross appears
                            leftPadding: card.mirrored ? 28 : 0
                            visible: text !== ""
                            text: !card.ended ? card.paused ? i18ndc("plasma_applet_org.kde.plasma.notifications", "Job name, e.g. Copying is paused", "%1 (Paused)", card.note.summary) : card.note.summary || card.note.applicationName || ""
                                  : card.note.jobError ? card.note.summary ? i18ndc("plasma_applet_org.kde.plasma.notifications", "Job name, e.g. Copying has failed", "%1 (Failed)", card.note.summary) : card.kde("Job Failed")
                                  : card.note.summary ? i18ndc("plasma_applet_org.kde.plasma.notifications", "Job name, e.g. Copying has finished", "%1 (Finished)", card.note.summary) : card.kde("Job Finished")
                            elide: Text.ElideNone
                            wrapMode: Text.Wrap
                            horizontalAlignment: Text.AlignLeft
                        }
                        Text {
                            id: words
                            width: parent.width
                            visible: text !== ""
                            text: card.note.body ?? ""
                            textFormat: Text.StyledText
                            color: Kirigami.Theme.disabledTextColor
                            linkColor: Kirigami.Theme.linkColor
                            font: Kirigami.Theme.defaultFont
                            wrapMode: Text.Wrap
                            horizontalAlignment: Text.AlignLeft
                            renderType: Text.NativeRendering
                            onLinkActivated: link => { if (card.ready) { Qt.openUrlExternally(link) } }
                            HoverHandler { cursorShape: words.hoveredLink !== "" ? Qt.PointingHandCursor : undefined }
                        }
                        Text {
                            width: parent.width
                            visible: card.job && !card.ended && text !== ""
                            text: card.job ? card.amount() : ""
                            textFormat: Text.PlainText
                            color: Kirigami.Theme.disabledTextColor
                            font: Fonts.small
                            wrapMode: Text.Wrap
                            horizontalAlignment: Text.AlignLeft
                            renderType: Text.NativeRendering
                        }
                    }
                }
                Bar { view: view; opacity: wanted ? 1 : 0 }       // always there, or nobody would know that the text goes on
            }
        }

        // files that came with it: a picture of the first one, which can be dragged into a window
        Loader {
            id: preview
            Layout.fillWidth: true
            Layout.leftMargin: 44
            active: (card.note.urls?.length ?? 0) > 0
            visible: status === Loader.Ready
            source: "Preview.qml"
            Binding { target: preview.item; property: "card"; value: card; when: preview.status === Loader.Ready; restoreMode: Binding.RestoreNone }
        }

        Loader {
            id: doing
            Layout.fillWidth: true
            Layout.leftMargin: 44
            active: card.answers.length > 0 || card.note.hasReplyAction === true || card.job
            visible: active && (item?.any ?? false)
            sourceComponent: Answers { owner: card }
        }
    }

    // it closes. A running job is only put away: its cross would look like "cancel". In the list it comes back to the screen from here
    Push {
        id: cross
        readonly property bool away: card.note.closable !== true && card.note.dismissed === true
        anchors { right: parent.right; top: parent.top; rightMargin: -4; topMargin: -4 }
        implicitWidth: 24
        implicitHeight: 24
        iconName: away ? "window-restore" : "window-close-symbolic"
        iconSize: 16
        focusPolicy: Qt.NoFocus              // from the keyboard it is the key Delete: one stop for each notice
        text: away ? i18ndc("plasma_applet_org.kde.plasma.notifications", "Opposite of minimize", "Restore") : i18nd("plasma_applet_org.kde.plasma.notifications", "Close")
        visible: card.note.closable === true || card.note.dismissable === true
        opacity: card.under || visualFocus || down ? 1 : 0
        onClicked: if (card.note.closable) { card.close() } else { card.note.dismissed = !away }
        Behavior on opacity { NumberAnimation { duration: Kirigami.Units.shortDuration; easing.type: Easing.OutCubic } }
    }

    // in the first moment on the screen, every press ends here
    MouseArea { anchors { fill: parent; margins: -card.bleed } enabled: !card.ready; visible: enabled; acceptedButtons: Qt.AllButtons }
}
