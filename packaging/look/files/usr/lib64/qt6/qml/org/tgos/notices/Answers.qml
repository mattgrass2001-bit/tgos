// What can be done about a notice, and how far a job has come: made only for a notice that has something of it, because a list can have hundreds that have nothing
import QtQuick
import QtQuick.Layouts
import org.kde.kirigami as Kirigami
import org.tgos.look

ColumnLayout {
    id: answers
    required property Item owner
    readonly property bool unsent: reply.text !== ""
    // reckoned from the notice and never from what is visible: a line that is hidden says "not visible" of everything in it, and would stay hidden
    readonly property bool moving: owner.job && !owner.ended
    readonly property int percent: Math.min(100, owner.note.percentage ?? 0)
    readonly property bool opens: owner.ended && !owner.note.jobError && String(owner.target) !== "" && (made.item?.there ?? true)
    readonly property bool offers: !owner.answering && (owner.answers.length > 0 || owner.note.hasReplyAction === true || opens || owner.job && !owner.ended && (owner.note.suspendable === true || owner.note.killable === true))
    readonly property bool any: moving || offers || owner.answering
    spacing: 12

    component Act: Push { framed: !filled }
    component Answer: Act {
        property bool offered: true
        visible: offered
        width: parent?.stacked ? parent.width : Math.min(implicitWidth, parent?.width ?? 0)
    }

    function send(): void { if (reply.text.trim() !== "") { owner.model.reply(owner.at, reply.text, owner.after); owner.answered() } }

    // how far a job has come
    Rectangle {
        Layout.fillWidth: true
        visible: answers.moving
        implicitHeight: 4
        radius: height / 2
        color: Qt.alpha(Kirigami.Theme.textColor, 0.2)
        Accessible.role: Accessible.ProgressBar
        Accessible.name: answers.percent > 0 ? answers.percent + "%" : answers.owner.note.summary ?? ""
        Rectangle {
            x: answers.owner.mirrored ? parent.width - width : 0
            visible: answers.percent > 0
            width: Math.max(4, parent.width * answers.percent / 100)
            height: 4
            radius: height / 2
            color: answers.owner.paused ? Kirigami.Theme.disabledTextColor : Kirigami.Theme.highlightColor
            Behavior on width { NumberAnimation { duration: Kirigami.Units.longDuration; easing.type: Easing.OutCubic } }
        }
        Endless { anchors.fill: parent; visible: answers.percent <= 0 && !answers.owner.paused }
    }
    // a file that is gone again cannot be opened
    Loader {
        id: made
        active: answers.owner.ended && String(answers.owner.target) !== ""
        visible: false
        source: "Made.qml"
        Binding { target: made.item; property: "url"; value: answers.owner.target; when: made.status === Loader.Ready; restoreMode: Binding.RestoreNone }
    }

    // the one that matters stands at the far right, as in every question, and the first one that a program names is that one
    Flow {
        Layout.fillWidth: true
        spacing: 8
        layoutDirection: Qt.RightToLeft
        visible: answers.offers
        // answers that don't fit beside each other stand below each other, all of one width, with the one that matters on top
        readonly property bool stacked: {
            const all = Array.from(children).filter(it => it.offered === true);
            return all.reduce((sum, it) => sum + it.implicitWidth + spacing, -spacing) > width;
        }

        Answer {
            offered: answers.owner.note.hasReplyAction === true
            filled: answers.owner.answers.length > 0
            text: answers.owner.note.replyActionLabel || i18ndc("plasma_applet_org.kde.plasma.notifications", "Reply to message", "Reply")
            onClicked: { answers.owner.answering = true; answers.owner.wantsKeyboard(); reply.forceActiveFocus() }
        }
        Repeater {
            model: answers.owner.answers
            Answer {
                required property int index
                required property var modelData
                // of several answers the first one is the one that matters. One alone is an offer, and stays quiet
                filled: index === 0 && answers.owner.answers.length > 1 && answers.owner.note.hasReplyAction !== true
                text: modelData.label
                onClicked: answers.owner.act(modelData.name)
            }
        }
        Answer {
            offered: answers.owner.job && !answers.owner.ended && answers.owner.note.suspendable === true
            text: answers.owner.paused ? i18ndc("plasma_applet_org.kde.plasma.notifications", "Resume paused job", "Resume") : i18ndc("plasma_applet_org.kde.plasma.notifications", "Pause running job", "Pause")
            onClicked: answers.owner.paused ? answers.owner.model.resumeJob(answers.owner.at) : answers.owner.model.suspendJob(answers.owner.at)
        }
        Answer {
            offered: answers.owner.job && !answers.owner.ended && answers.owner.note.killable === true
            text: i18ndc("plasma_applet_org.kde.plasma.notifications", "Cancel running job", "Cancel")
            onClicked: answers.owner.model.killJob(answers.owner.at)
        }
        Answer {
            offered: answers.opens
            text: answers.owner.details?.totalFiles === 1 ? i18nd("plasma_applet_org.kde.plasma.notifications", "Open") : i18nd("plasma_applet_org.kde.plasma.notifications", "Open Containing Folder")
            onClicked: answers.owner.show(answers.owner.target)
        }
    }

    RowLayout {
        Layout.fillWidth: true
        spacing: 8
        visible: answers.owner.answering
        Field {
            id: reply
            Layout.fillWidth: true
            placeholderText: answers.owner.note.replyPlaceholderText || i18ndc("plasma_applet_org.kde.plasma.notifications", "Text field placeholder", "Type a reply…")
            onAccepted: answers.send()
            Keys.onEscapePressed: { text = ""; answers.owner.answering = false }
        }
        Act {
            filled: true
            enabled: reply.text.trim() !== ""
            text: answers.owner.note.replySubmitButtonText || i18ndc("plasma_applet_org.kde.plasma.notifications", "@action:button", "Send")
            onClicked: answers.send()
        }
    }
}
