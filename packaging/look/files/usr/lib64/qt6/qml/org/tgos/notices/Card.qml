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
    property bool openable: note.hasDefaultAction
    property double now: Date.now()      // for "5 min ago"

    property bool answering: false       // somebody writes a reply
    readonly property bool touched: over.hovered || menu.status === Extras.Menu.Open || (preview.item?.busy ?? false)
    readonly property bool unsent: answering && reply.text !== ""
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

    implicitHeight: body.implicitHeight
    Accessible.role: Accessible.Notification
    Accessible.name: title.text
    Accessible.description: note.accessibleDescription || plain(words.text)

    function kde(text: string): string { return i18nd("plasma_applet_org.kde.plasma.notifications", text) }
    function plain(text: string): string { return text.replace(/<[^>]*>/g, "").replace(/&lt;/g, "<").replace(/&gt;/g, ">").replace(/&amp;/g, "&") }
    function close(): void { closed(); model.close(at) }
    function open(): void { if (ready && openable) { opened() } }
    function act(name: string): void { model.invokeAction(at, name, after) }
    function send(): void { if (reply.text.trim() !== "") { model.reply(at, reply.text, after) } }
    function show(url: var): void {
        Qt.openUrlExternally(url);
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
        }
        if (paused) {
            return parts.join(" · ");
        }
        if (details?.speed > 0) {
            parts.push(i18ndc("plasma_applet_org.kde.plasma.notifications", "Bytes per second", "%1/s", Core.Format.formatByteSize(details.speed)));
        }
        return parts.join(" · ");
    }

    HoverHandler { id: over }
    // from the keyboard, in the list
    Keys.enabled: listed && Window.activeFocusItem === card
    Keys.onReturnPressed: open()
    Keys.onEnterPressed: open()
    Keys.onSpacePressed: open()
    Keys.onDeletePressed: if (note.closable) { close() }

    // the whole card is pressed when there is something behind it
    component Whole: MouseArea {
        acceptedButtons: Qt.LeftButton | Qt.MiddleButton | Qt.RightButton
        cursorShape: card.openable ? Qt.PointingHandCursor : Qt.ArrowCursor
        onClicked: mouse => {
            if (mouse.button === Qt.RightButton) {
                menu.visualParent = this;
                menu.open(mouse.x, mouse.y);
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
        hovered: card.openable && card.ready && over.hovered
        pressed: card.openable && card.ready && (ground.pressedButtons | inside.pressedButtons) & Qt.LeftButton
        chosen: card.Keys.enabled
    }
    Whole { id: ground; anchors { fill: parent; margins: -card.bleed } }

    Extras.Menu {
        id: menu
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
    TextEdit { id: copier; visible: false }

    ColumnLayout {
        id: body
        width: card.width
        spacing: 12

        RowLayout {
            Layout.fillWidth: true
            spacing: 12

            Item {
                Layout.alignment: Qt.AlignTop
                implicitWidth: 32
                implicitHeight: 32
                Picture {
                    anchors.fill: parent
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
                implicitHeight: Math.max(32, Math.min(texts.implicitHeight, card.room))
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
                            font: Kirigami.Theme.smallFont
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
                            font: Kirigami.Theme.smallFont
                            wrapMode: Text.Wrap
                            horizontalAlignment: Text.AlignLeft
                            renderType: Text.NativeRendering
                        }
                    }
                }
                Bar { view: view; opacity: wanted ? 1 : 0 }       // always there, or nobody would know that the text goes on
            }
        }

        // how far a job has come
        Rectangle {
            Layout.fillWidth: true
            Layout.leftMargin: 44
            visible: card.job && !card.ended && card.note.percentage > 0
            implicitHeight: 4
            radius: 2
            color: Qt.alpha(Kirigami.Theme.textColor, 0.2)
            Accessible.role: Accessible.ProgressBar
            Accessible.name: (card.note.percentage ?? 0) + "%"
            Rectangle {
                x: card.mirrored ? parent.width - width : 0
                width: Math.max(4, parent.width * Math.min(100, card.note.percentage ?? 0) / 100)
                height: 4
                radius: 2
                color: card.paused ? Kirigami.Theme.disabledTextColor : Kirigami.Theme.highlightColor
                Behavior on width { NumberAnimation { duration: Kirigami.Units.longDuration; easing.type: Easing.OutCubic } }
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
            Binding { target: preview.item; property: "card"; value: card; when: preview.status === Loader.Ready }
        }

        Flow {
            Layout.fillWidth: true
            Layout.leftMargin: 44
            spacing: 6
            visible: !card.answering && (card.answers.length > 0 || card.note.hasReplyAction === true || card.job && (!card.ended || go.visible))

            Act {
                visible: card.note.hasReplyAction === true
                width: Math.min(implicitWidth, parent.width)
                filled: card.answers.length > 0
                text: card.note.replyActionLabel || i18ndc("plasma_applet_org.kde.plasma.notifications", "Reply to message", "Reply")
                onClicked: { card.answering = true; card.wantsKeyboard(); reply.forceActiveFocus() }
            }
            Repeater {
                model: card.answers
                Act {
                    required property int index
                    required property var modelData
                    width: Math.min(implicitWidth, parent.width)
                    // of several answers the first one is the one that matters. One alone is an offer, and stays quiet
                    filled: index === 0 && card.answers.length > 1 && card.note.hasReplyAction !== true
                    text: modelData.label
                    onClicked: card.act(modelData.name)
                }
            }
            Act {
                visible: card.job && !card.ended && card.note.suspendable === true
                width: Math.min(implicitWidth, parent.width)
                text: card.paused ? i18ndc("plasma_applet_org.kde.plasma.notifications", "Resume paused job", "Resume") : i18ndc("plasma_applet_org.kde.plasma.notifications", "Pause running job", "Pause")
                onClicked: card.paused ? card.model.resumeJob(card.at) : card.model.suspendJob(card.at)
            }
            Act {
                visible: card.job && !card.ended && card.note.killable === true
                width: Math.min(implicitWidth, parent.width)
                text: i18ndc("plasma_applet_org.kde.plasma.notifications", "Cancel running job", "Cancel")
                onClicked: card.model.killJob(card.at)
            }
            Act {
                id: go
                visible: card.ended && !card.note.jobError && String(card.target) !== ""
                width: Math.min(implicitWidth, parent.width)
                text: card.details?.totalFiles === 1 ? i18nd("plasma_applet_org.kde.plasma.notifications", "Open") : i18nd("plasma_applet_org.kde.plasma.notifications", "Open Containing Folder")
                onClicked: card.show(card.target)
            }
        }

        RowLayout {
            Layout.fillWidth: true
            Layout.leftMargin: 44
            spacing: 6
            visible: card.answering
            Field {
                id: reply
                Layout.fillWidth: true
                placeholderText: card.note.replyPlaceholderText || i18ndc("plasma_applet_org.kde.plasma.notifications", "Text field placeholder", "Type a reply…")
                onAccepted: card.send()
                Keys.onEscapePressed: { text = ""; card.answering = false }
            }
            Act {
                filled: true
                enabled: reply.text.trim() !== ""
                text: card.note.replySubmitButtonText || i18ndc("plasma_applet_org.kde.plasma.notifications", "@action:button", "Send")
                onClicked: card.send()
            }
        }
    }

    // it closes. A running job is only put away: its cross would look like "cancel"
    Push {
        anchors { right: parent.right; top: parent.top; rightMargin: -4; topMargin: -4 }
        implicitWidth: 24
        implicitHeight: 24
        iconName: "window-close-symbolic"
        iconSize: 16
        focusPolicy: Qt.NoFocus              // from the keyboard it is the key Delete: one stop for each notice
        text: i18nd("plasma_applet_org.kde.plasma.notifications", "Close")
        visible: card.note.closable === true || card.note.dismissable === true
        opacity: over.hovered || visualFocus || down ? 1 : 0
        onClicked: if (card.note.closable) { card.close() } else { card.note.dismissed = true }
        Behavior on opacity { NumberAnimation { duration: Kirigami.Units.shortDuration; easing.type: Easing.OutCubic } }
    }

    // in the first moment on the screen, every press ends here
    MouseArea { anchors { fill: parent; margins: -card.bleed } enabled: !card.ready; visible: enabled; acceptedButtons: Qt.AllButtons }
}
