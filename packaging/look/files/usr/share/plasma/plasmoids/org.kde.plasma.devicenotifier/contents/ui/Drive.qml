// One thing that was plugged in. A press on the line opens it, the button at its end does what is needed next: it opens what is closed, and makes safe to unplug what is
// open. Whatever else can be done with it is below the line, behind the small arrow.
import QtQuick
import QtQuick.Layouts
import QtQuick.Templates as T
import org.kde.kirigami as Kirigami
import org.kde.plasma.components as PlasmaComponents
import org.kde.plasma.workspace.dbus as DBus
import org.tgos.look
import plasma.applet.org.kde.plasma.devicenotifier as Kde

Item {
    id: drive

    required property var device                     // a row of KDE's list, or what was written down of one that is gone
    readonly property var actions: device.deviceActions              // not there anymore when the device is gone
    readonly property int stage: device.deviceState
    readonly property bool busy: device.deviceIsBusy
    readonly property bool mounted: device.deviceMounted

    // KDE's list has "28.9 GiB Removable Media" for a drive without a name. This is the name that Files and the desktop have for it (tgos-drive-names)
    readonly property string called: String(known.properties.HintName ?? "") || device.deviceDescription
    DBus.Properties {
        id: known
        busType: DBus.BusType.System
        service: "org.freedesktop.UDisks2"
        path: (drive.device.deviceUdi ?? "").startsWith("/org/freedesktop/UDisks2/") ? drive.device.deviceUdi : ""
        iface: "org.freedesktop.UDisks2.Block"
    }

    property bool shown: true                        // the panel around it is open
    property bool more: false                        // the lines below are open
    signal opened                                    // the file manager comes
    signal ended(bool well)

    readonly property bool here: stage !== Kde.StateInfo.NotPresent && !!actions
    readonly property bool finished: !busy && [Kde.StateInfo.MountDone, Kde.StateInfo.UnmountDone, Kde.StateInfo.CheckDone, Kde.StateInfo.RepairDone].includes(stage)
    readonly property bool failed: finished && device.deviceOperationResult !== 0
    readonly property bool damaged: here && actions.defaultActionIcon === "tools-wizard"
    // KDE shows the sign for it on the disk that the system runs from too, and then opens it all the same
    readonly property bool ejects: here && actions.defaultActionIcon === "media-eject" && actions.defaultActionText !== i18nd("plasma_applet_org.kde.plasma.devicenotifier", "Open in File Manager")
    readonly property bool sized: mounted && device.deviceSize > 0
    readonly property real fullness: sized ? Math.max(0, Math.min(1, 1 - device.deviceFreeSpace / device.deviceSize)) : 0
    readonly property bool full: fullness >= 0.95

    // KDE keeps what came of it until the next time. Here it goes when the panel closes: the line is an ordinary one again
    property bool heard: false
    // KDE 6.8 never sets how the last thing went before there was one. A drive that something else than KDE opens then has an "Unknown error type"
    readonly property string words: device.deviceMessage === i18nd("plasma_applet_org.kde.plasma.devicenotifier", "Unknown error type") ? "" : device.deviceMessage ?? ""
    readonly property string message: heard || busy ? "" : words
    readonly property bool safe: message !== "" && !failed && !mounted && (stage === Kde.StateInfo.UnmountDone || !here)
    property double since: 0                         // when it became safe
    onSafeChanged: if (safe) { since = Date.now() }
    onWordsChanged: heard = false
    onShownChanged: if (!shown) { heard = true; more = false }
    // the state and how it went change together, and one of them is new first
    onFinishedChanged: if (finished) { Qt.callLater(over) }
    function over(): void {
        if (finished) {
            ended(!failed);
            if (opening && !failed && mounted) { opened() }
            const again = wished && !failed;
            opening = asked = wished = false;
            if (again) { open() }
        }
    }

    // in the units of the name and of Files, those on the box: KDE counts a stick of 32 GB as 28.9 GiB here
    function amount(bytes: double): string { return Qt.locale().formattedDataSize(bytes, bytes >= 1e6 && bytes / 1000 ** Math.floor(Math.log10(bytes) / 3) < 9.95 ? 1 : 0, Locale.DataSizeSIFormat) }

    readonly property string status: {
        switch (busy ? stage : 0) {
        case Kde.StateInfo.Mounting: return i18ndc("plasma_applet_org.kde.plasma.devicenotifier", "Accessing is a less technical word for Mounting; translation should be short and mean 'Currently mounting this device'", "Accessing…");
        case Kde.StateInfo.Unmounting: return patience.running ? i18ndc("plasma_applet_org.kde.plasma.devicenotifier", "Removing is a less technical word for Unmounting; translation should be short and mean 'Currently unmounting this device'", "Removing…")
                                                              : Say.it(i18nd("plasma_applet_org.kde.plasma.devicenotifier", "Don't unplug yet! Files are still being transferred…"));
        case Kde.StateInfo.Checking: return Say.it(i18ndc("plasma_applet_org.kde.plasma.devicenotifier", "Translation should be short and mean 'Currently checking the device for filesystem errors'", "Checking…"));
        case Kde.StateInfo.Repairing: return Say.it(i18ndc("plasma_applet_org.kde.plasma.devicenotifier", "Translation should be short and mean 'The storage device contains filesystem errors and is being repaired'", "Repairing…"));
        }
        return message || (sized ? i18ndc("plasma_applet_org.kde.plasma.devicenotifier", "@info:status Free disk space", "%1 free of %2", amount(device.deviceFreeSpace), amount(device.deviceSize)) : here ? i18nd("plasma_applet_org.kde.plasma.devicenotifier", "Open in File Manager") : "");
    }
    Timer { id: patience; interval: 1000 }
    onStageChanged: if (stage === Kde.StateInfo.Unmounting) { patience.restart() }

    property bool opening: false
    property bool asked: false                       // KDE's program opens it as soon as it can be read
    property bool wished: false                      // pressed while something else, such as KDE's automatic opening, had it: it opens after that
    function act(name: string): void { more = false; actions.actionTriggered(name) }
    function open(): void {
        if (!here) {
            return;
        }
        if (busy) {
            wished = !asked && [Kde.StateInfo.Mounting, Kde.StateInfo.Checking].includes(stage);
            return;
        }
        const names = [...Array(extras.count).keys()].map(i => extras.itemAt(i)?.act);
        if (damaged) {
            more = true;                             // a repair writes on the disk: it is offered, not started
        } else if (names.includes("openWithFileManager")) {
            act("openWithFileManager");
            opened();
        } else if (names.includes("solid_audiocd.desktop")) {
            act("solid_audiocd.desktop");            // there is no folder on it
            opened();
        } else if (!ejects) {
            const waits = names.includes("Mount") || names.includes("Check");
            opening = waits;
            asked = true;
            act(actions.defaultActionName);
            if (!waits) { opened() }
        }
    }

    // up and down go from line to line, left and right to the buttons of a line
    Keys.onPressed: event => {
        const right = event.key === Qt.Key_Right, from = Window.activeFocusItem;
        if (right || event.key === Qt.Key_Left) {
            const on = right !== (Application.layoutDirection === Qt.RightToLeft), next = from?.nextItemInFocusChain(on);
            if (on ? next?.aside : from?.aside) { next.forceActiveFocus(on ? Qt.TabFocusReason : Qt.BacktabFocusReason) }
            event.accepted = true;
        }
    }

    implicitHeight: line.height + below.height

    T.AbstractButton {
        id: line
        width: parent.width
        height: Math.max(52, said.implicitHeight + 8)
        leftPadding: mirrored ? tools.width + 4 : 10
        rightPadding: mirrored ? 10 : tools.width + 4
        focusPolicy: drive.here ? Qt.TabFocus : Qt.NoFocus
        hoverEnabled: drive.here
        Accessible.role: Accessible.Button
        Accessible.name: drive.called
        Accessible.description: drive.status
        Keys.onReturnPressed: click()
        Keys.onEnterPressed: click()
        onClicked: drive.open()

        PlasmaComponents.ToolTip.text: drive.called
        PlasmaComponents.ToolTip.visible: hovered && name.truncated
        PlasmaComponents.ToolTip.delay: Kirigami.Units.toolTipDelay

        background: Press { hovered: line.hovered; pressed: line.down && drive.here; chosen: line.visualFocus }
        contentItem: RowLayout {
            spacing: 12
            Kirigami.Icon {
                source: drive.device.deviceIcon.endsWith("-symbolic") ? drive.device.deviceIcon : drive.device.deviceIcon + "-symbolic"
                fallback: "device-notifier-symbolic"
                Layout.preferredWidth: 22
                Layout.preferredHeight: 22
                opacity: drive.here ? 1 : 0.45
                scale: line.down ? 0.92 : 1
                Behavior on scale { NumberAnimation { duration: line.down ? Kirigami.Units.shortDuration / 2 : Kirigami.Units.longDuration; easing.type: Easing.OutCubic } }
            }
            ColumnLayout {
                id: said
                spacing: 1
                Layout.fillWidth: true
                Text {
                    id: name
                    Layout.fillWidth: true
                    text: drive.called
                    textFormat: Text.PlainText
                    color: Kirigami.Theme.textColor
                    font: Kirigami.Theme.defaultFont
                    elide: Text.ElideRight
                    horizontalAlignment: Text.AlignLeft
                    renderType: Text.NativeRendering
                }
                Text {
                    Layout.fillWidth: true
                    text: drive.status
                    textFormat: Text.PlainText
                    color: drive.busy ? Kirigami.Theme.disabledTextColor : drive.message !== "" ? drive.failed || drive.damaged ? Kirigami.Theme.negativeTextColor : Kirigami.Theme.textColor : drive.full ? Kirigami.Theme.negativeTextColor : Kirigami.Theme.disabledTextColor
                    font: Fonts.small
                    wrapMode: Text.Wrap              // the system's words are never cut off: they say which program still has a file open
                    horizontalAlignment: Text.AlignLeft
                    renderType: Text.NativeRendering
                }
                Rectangle {
                    Layout.fillWidth: true
                    Layout.topMargin: 4
                    visible: drive.sized
                    implicitHeight: 4
                    radius: height / 2
                    color: Qt.alpha(Kirigami.Theme.textColor, 0.2)
                    Rectangle {
                        x: Application.layoutDirection === Qt.RightToLeft ? parent.width - width : 0
                        width: Math.max(4, parent.width * drive.fullness)
                        height: 4
                        radius: height / 2
                        color: drive.full ? Kirigami.Theme.negativeTextColor : Kirigami.Theme.highlightColor
                        Behavior on width { NumberAnimation { duration: Kirigami.Units.longDuration; easing.type: Easing.OutCubic } }
                    }
                }
            }
        }
    }

    Row {
        id: tools
        anchors { right: parent.right; rightMargin: 4 }
        y: (line.height - height) / 2
        Push {
            readonly property bool aside: true
            visible: drive.here && !drive.busy && !drive.safe && extras.others > 0
            iconName: "go-down-symbolic"
            iconSize: 16
            rotation: drive.more ? 180 : 0
            text: i18nd("plasma_applet_org.kde.plasma.systemtray", "More actions")
            Accessible.role: Accessible.ButtonMenu
            onClicked: drive.more = !drive.more
            Behavior on rotation { NumberAnimation { duration: Kirigami.Units.longDuration; easing.type: Easing.OutCubic } }
        }
        // the place at the end keeps its size, whatever stands in it, and takes the presses: the second of two quick ones must not open what the first one closed
        MouseArea {
            width: 36
            height: 36
            Busy { anchors.centerIn: parent; visible: drive.busy }
            Kirigami.Icon { anchors.centerIn: parent; width: 16; height: 16; visible: drive.safe; source: "checkmark-symbolic"; color: Kirigami.Theme.positiveTextColor; isMask: true }
            Push {
                id: main
                readonly property bool aside: true
                anchors.fill: parent
                visible: drive.here && !drive.busy && !drive.safe
                iconName: drive.damaged ? "tools-wizard-symbolic" : drive.ejects ? "media-eject-symbolic" : "document-open-folder-symbolic"
                iconSize: 16
                text: drive.here ? drive.actions.defaultActionText : ""
                onClicked: if (drive.ejects || drive.damaged) { drive.act(drive.actions.defaultActionName) } else { drive.open() }
                PlasmaComponents.ToolTip.text: text
                PlasmaComponents.ToolTip.visible: hovered
                PlasmaComponents.ToolTip.delay: Kirigami.Units.toolTipDelay
            }
        }
    }

    Item {
        id: below
        readonly property bool open: drive.more && drive.here && !drive.busy
        y: line.height
        width: parent.width
        height: open ? all.implicitHeight : 0
        visible: height > 0
        clip: true
        Behavior on height { NumberAnimation { duration: Kirigami.Units.longDuration; easing.type: Easing.OutCubic } }
        Column {
            id: all
            width: parent.width
            Line {
                width: parent.width
                leftPadding: mirrored ? 10 : 44
                rightPadding: mirrored ? 44 : 10
                visible: drive.damaged
                text: drive.damaged ? drive.actions.defaultActionText : ""
                onClicked: drive.act(drive.actions.defaultActionName)
            }
            Repeater {
                id: extras
                property int others: 0
                function look(): void { others = [...Array(count).keys()].filter(i => itemAt(i)?.other).length }
                model: drive.actions ?? null
                onItemAdded: Qt.callLater(look)
                onItemRemoved: Qt.callLater(look)
                Line {
                    required property var model                                            // KDE's names begin with a capital: no property of ours can
                    readonly property string act: model.Name
                    readonly property bool other: act !== "openWithFileManager"           // a press on the line does it
                    width: all.width
                    leftPadding: mirrored ? 10 : 44
                    rightPadding: mirrored ? 44 : 10
                    visible: other
                    text: model.Text
                    onClicked: drive.act(act)
                }
            }
        }
    }
}
