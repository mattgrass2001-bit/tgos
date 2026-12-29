// SPDX-FileCopyrightText: 2013 Sebastian Kügler, 2014 Martin Gräßlin, 2016 Kai Uwe Broulik, 2017 Roman Gilg, 2024 Nate Graham, 2026 The TGOS Authors
// SPDX-License-Identifier: LGPL-2.0-or-later
// Written anew for TGOS, with parts of KDE's file of this name.
// One window in the preview above a button of the bar: its name, how it looks now, and a cross to close it. A press anywhere else brings the window forward.
// The names of the properties and of `toolTipDelegate`, `tasks`, `tasksModel` and `pulseAudio` are those of KDE's program that this file belongs to.
pragma ComponentBehavior: Bound

import QtQuick
import QtQuick.Layouts
import org.kde.kirigami as Kirigami
import org.kde.plasma.plasmoid
import org.tgos.look

Item {
    id: root

    required property var model
    required property int index
    required property var submodelIndex
    required property int appPid
    required property string display
    required property bool isMinimized
    required property bool isOnAllVirtualDesktops
    required property var virtualDesktops
    required property list<string> activities
    required property bool isReadyForPainting
    property bool hasTrackInATitle: false
    property int orientation: ListView.Vertical

    readonly property bool pictured: toolTipDelegate.isWin && Plasmoid.configuration.showToolTips
    // from the entry itself: by its place in the list, each window behind one that was closed got a new picture and was gray until then
    readonly property var winId: toolTipDelegate.isWin ? model?.WinIdList?.[0] ?? toolTipDelegate.windows[index] : undefined
    readonly property bool active: toolTipDelegate.isGroup && (toolTipDelegate.parentTask?.model.IsActive ?? false) && index === tasksModel.activeTask.row
    readonly property bool withPlayer: toolTipDelegate.playerData !== null && index !== -1 && (hasTrackInATitle ? display.includes(toolTipDelegate.playerData.track) : index === 0)
    readonly property int gap: toolTipDelegate.isWin ? 8 : 6             // the name alone is as small as every other tooltip

    // "usr — Dolphin" is "usr" here: the button already says which program it is. KWin numbers windows with the same name, and that number stays.
    // Only the name of the program goes, by one of its names or that of its file: "Daft Punk - One More Time" is a song
    readonly property var names: [toolTipDelegate.appName, toolTipDelegate.genericName, String(toolTipDelegate.launcherUrl).replace(/^.*[/:]|\.desktop$/g, "").split(".").pop()]
    function same(one: string, other: string): bool {
        const [a, b] = [one, other].map(x => ` ${x.toLowerCase().replace(/[\s\-–—_.:()"']+/g, " ").trim()} `);
        return a.length > 2 && b.length > 2 && (a.includes(b) || b.includes(a));
    }
    readonly property string title: {
        if (!toolTipDelegate.isWin) {
            return toolTipDelegate.appName || toolTipDelegate.genericName;
        }
        const parts = display.match(/^(?:(.*\S)\s+)?[—–-]\s+(.*?)(?:\s*<\d+>)*$/);
        const name = parts && names.some(one => same(one, parts[2])) ? parts[1] ?? "" : display;
        const number = name === display ? "" : display.match(/<\d+>/g)?.pop() ?? "";
        return `${name} ${number}`.trim() || toolTipDelegate.appName;
    }

    // a closed window leaves no empty place behind
    ListView.onPooled: width = height = 0
    ListView.onReused: width = height = undefined

    implicitWidth: pictured || toolTipDelegate.isGroup ? toolTipDelegate.tooltipInstanceMaximumWidth
        : Math.min(toolTipDelegate.tooltipInstanceMaximumWidth, Math.max(content.implicitWidth, withPlayer || sound.active ? 240 : 0) + 2 * gap)
    implicitHeight: content.implicitHeight + (toolTipDelegate.isWin ? 12 : 6)

    Press {
        anchors.fill: parent
        radius: 4                          // 8 of the window less the 4 around it
        visible: toolTipDelegate.isWin
        hovered: (area.item?.containsMouse ?? false) || cross.hovered
        pressed: area.item?.containsPress ?? false
    }
    // unloaded with a closed window, or the next one in its place would start as if the pointer were on it
    Loader {
        id: area
        anchors.fill: parent
        active: root.index !== -1
        sourceComponent: ToolTipWindowMouseArea { rootTask: toolTipDelegate.parentTask; modelIndex: root.submodelIndex; winId: root.winId }
    }

    ColumnLayout {
        id: content
        anchors { left: parent.left; right: parent.right; top: parent.top; margins: root.gap; topMargin: toolTipDelegate.isWin ? 4 : 3 }
        spacing: 4

        RowLayout {
            Layout.fillWidth: true
            spacing: 6
            Text {
                Layout.fillWidth: true
                text: root.title
                textFormat: Text.PlainText
                color: Kirigami.Theme.textColor
                font: root.active ? Fonts.title : Kirigami.Theme.defaultFont
                elide: Text.ElideRight
                horizontalAlignment: Text.AlignLeft
                renderType: Text.NativeRendering
            }
            Kirigami.Badge { visible: root.index === 0 && toolTipDelegate.smartLauncherCountVisible; text: toolTipDelegate.smartLauncherCount }
            Push {
                id: cross
                Layout.rightMargin: -4
                visible: toolTipDelegate.isWin
                implicitWidth: 32
                implicitHeight: 32
                iconName: "window-close"
                iconSize: 16
                radius: 4
                text: Say.it(i18ndc("plasma_applet_org.kde.plasma.taskmanager", "@info:tooltip Close this window", "Close window"))
                onClicked: { tasks.cancelHighlightWindows(); tasksModel.requestClose(root.submodelIndex) }
            }
        }

        Item {
            Layout.fillWidth: true
            Layout.bottomMargin: 4
            implicitHeight: Math.round(width * 9 / 16)
            visible: root.pictured

            Loader {
                id: picture
                anchors.fill: parent
                active: root.pictured && root.isReadyForPainting && root.index !== -1
                asynchronous: true
                source: "PipeWireThumbnail.qml"          // in a file of its own: PipeWire may not be there yet
                opacity: item?.hasThumbnail ? 1 : 0
                Behavior on opacity { NumberAnimation { duration: Kirigami.Units.longDuration; easing.type: Easing.OutCubic } }
            }
            Rectangle {
                anchors.fill: parent
                radius: 4
                visible: opacity > 0
                opacity: 1 - picture.opacity
                color: Qt.alpha(Kirigami.Theme.textColor, 0.07)
                Kirigami.Icon { anchors.centerIn: parent; width: 48; height: 48; source: toolTipDelegate.icon; opacity: 0.45 }
            }
        }

        Loader {
            Layout.fillWidth: true
            active: root.withPlayer && (toolTipDelegate.parentTask?.tooltipControlsEnabled ?? false)
            visible: active
            source: "PlayerController.qml"
        }
        Loader {
            id: sound
            Layout.fillWidth: true
            active: pulseAudio.item !== null && (toolTipDelegate.parentTask?.tooltipControlsEnabled ?? false) && toolTipDelegate.parentTask.hasAudioStream && root.index !== -1
                && (root.hasTrackInATitle ? root.withPlayer : root.index === 0)
            visible: active
            sourceComponent: Slide {
                readonly property Task task: toolTipDelegate.parentTask
                readonly property int loudest: task.audioStreams.reduce((most, stream) => Math.max(most, stream.volume), 0)
                readonly property real normal: pulseAudio.item.normalVolume
                iconName: "audio-volume-" + (task.muted ? "muted" : standing <= 25 ? "low" : standing <= 75 ? "medium" : "high")
                iconPressable: true
                iconText: task.muted ? i18ndc("plasma_applet_org.kde.plasma.taskmanager", "button to unmute app", "Unmute %1", task.appName) : i18ndc("plasma_applet_org.kde.plasma.taskmanager", "button to mute app", "Mute %1", task.appName)
                name: i18ndc("plasma_applet_org.kde.plasma.taskmanager", "Accessibility data on volume slider", "Adjust volume for %1", task.appName)
                faded: task.muted
                source: loudest / normal * 100
                onIconPressed: task.toggleMuted()
                // several sounds of one program keep their distance to each other
                onMoved: value => task.audioStreams.forEach(stream => {
                    stream.model.Volume = loudest > 0 ? Math.min(normal, Math.round(stream.volume / loudest * value / 100 * normal)) : Math.round(value / 100 * normal);
                    stream.model.Muted = value === 0;
                })
            }
        }
    }
}
