// What is behind the clock: the notices that nobody has seen yet, the calendar, the events of a day and the time in other places.
import QtQuick
import QtQuick.Layouts
import org.kde.kirigami as Kirigami
import org.kde.plasma.core as PlasmaCore
import org.kde.plasma.plasmoid
import org.kde.plasma.private.digitalclock as Zones
import org.tgos.look
import org.tgos.notices as Kept

FocusScope {
    id: board
    required property var clock
    readonly property bool open: clock.expanded

    Layout.preferredWidth: Math.round(340 * clock.letters)
    Layout.minimumWidth: Layout.preferredWidth
    Layout.maximumWidth: Layout.preferredWidth
    Layout.preferredHeight: tall
    Layout.minimumHeight: Layout.preferredHeight
    Layout.maximumHeight: Layout.preferredHeight
    focus: true

    function close(): void { clock.expanded = false }
    // the arrow keys go from line to line, Escape goes back and then closes
    function step(forward: bool): void {
        const from = Window.activeFocusItem ?? board, next = from.nextItemInFocusChain(forward);
        if (next && next !== from) { next.forceActiveFocus(forward ? Qt.TabFocusReason : Qt.BacktabFocusReason) }
    }
    Keys.onDownPressed: step(true)
    Keys.onUpPressed: step(false)
    Keys.onEscapePressed: close()

    // The window gets a new height in one step and never while something moves: a compositor that is one step behind would leave it at a height from the middle of the way. It grows
    // before the lines make room and shrinks after they have closed up. What stands next to the bar stays where it is meanwhile, so the calendar does not move
    readonly property real wanted: Math.min(Math.ceil(notices.implicitHeight + all.rest), clock.room)
    property real tall: wanted
    property bool settled: false
    readonly property bool hangs: Plasmoid.location === PlasmaCore.Types.TopEdge
    onWantedChanged: if (!settled || wanted > tall) { tall = wanted } else { closing.restart() }
    Timer { id: closing; interval: Kirigami.Units.longDuration + 50; onTriggered: board.tall = board.wanted }
    Timer { id: opening; interval: Kirigami.Units.longDuration; onTriggered: board.settled = true }

    onOpenChanged: {
        settled = false;
        opening.stop();
        if (open) {
            tall = wanted;
            opening.restart();
            month.reset();
            forceActiveFocus();
        }
    }

    component Rule: Rectangle { Layout.fillWidth: true; Layout.margins: 8; Layout.leftMargin: 10; Layout.rightMargin: 10; implicitHeight: 1; color: Kirigami.Theme.textColor; opacity: 0.1 }

    Flickable {
        id: whole
        anchors { left: parent.left; right: parent.right; margins: 8 }
        height: Math.min(all.implicitHeight, parent.height - 16)
        y: board.hangs ? 8 : parent.height - 8 - height
        contentHeight: Math.max(height, all.implicitHeight)
        interactive: contentHeight > height + 1
        clip: interactive
        boundsBehavior: Flickable.StopAtBounds

        ColumnLayout {
            id: all
            readonly property real rest: month.implicitHeight + 17 + (agenda.visible ? agenda.implicitHeight + 17 : 0) + (zones.visible ? zones.implicitHeight + 17 : 0) + 16
            width: whole.width
            spacing: 0

            Kept.List {
                id: notices
                Layout.fillWidth: true
                Layout.preferredHeight: implicitHeight
                open: board.open
                room: Math.max(112, board.clock.room - all.rest)        // on the smallest screen still the title and one of them
                onDone: board.close()
                Behavior on Layout.preferredHeight { enabled: board.settled; NumberAnimation { duration: Kirigami.Units.longDuration; easing.type: Easing.OutCubic } }
            }
            Rule {}
            Month {
                id: month
                Layout.fillWidth: true
                clock: board.clock
                onCame: agenda.load()
                onDayChanged: agenda.load()
            }
            Rule { visible: agenda.visible }
            ColumnLayout {
                id: agenda
                Layout.fillWidth: true
                visible: month.events
                spacing: 2
                property var list: []
                function load(): void { if (month.events) { list = month.daysModel.eventsForDate(month.day) } }
                Title { Layout.leftMargin: 10; Layout.fillWidth: true; Layout.preferredHeight: 28; verticalAlignment: Text.AlignVCenter; text: month.day.toLocaleDateString(Qt.locale(), Locale.LongFormat) }
                Text {
                    Layout.leftMargin: 10
                    Layout.preferredHeight: 28
                    visible: agenda.list.length === 0
                    text: month.same(month.day, month.today) ? i18nd("plasma_applet_org.kde.plasma.digitalclock", "No events for today") : i18nd("plasma_applet_org.kde.plasma.digitalclock", "No events for this day")
                    color: Kirigami.Theme.disabledTextColor
                    font: Kirigami.Theme.defaultFont
                    renderType: Text.NativeRendering
                }
                Repeater {
                    model: agenda.list
                    RowLayout {
                        id: event
                        required property var modelData
                        readonly property bool timed: !modelData.isAllDay && modelData.startDateTime.getTime() !== modelData.endDateTime.getTime() && (modelData.startDateTime.getHours() + modelData.startDateTime.getMinutes() + modelData.endDateTime.getHours() + modelData.endDateTime.getMinutes()) > 0
                        Layout.fillWidth: true
                        Layout.leftMargin: 10
                        Layout.rightMargin: 10
                        Layout.bottomMargin: 4
                        spacing: 8
                        Rectangle { Layout.alignment: Qt.AlignTop; Layout.topMargin: 6; implicitWidth: 8; implicitHeight: 8; radius: 4; color: event.modelData.eventColor || Kirigami.Theme.highlightColor }
                        ColumnLayout {
                            spacing: 0
                            Text { Layout.fillWidth: true; text: event.modelData.title; textFormat: Text.PlainText; wrapMode: Text.Wrap; color: Kirigami.Theme.textColor; font: Kirigami.Theme.defaultFont; renderType: Text.NativeRendering }
                            Text {
                                Layout.fillWidth: true
                                visible: text !== ""
                                text: [event.timed ? board.clock.time(event.modelData.startDateTime, false) + " – " + board.clock.time(event.modelData.endDateTime, false) : "", event.modelData.description].filter(t => t).join(" · ")
                                textFormat: Text.StyledText
                                wrapMode: Text.Wrap
                                color: Kirigami.Theme.disabledTextColor
                                linkColor: Kirigami.Theme.linkColor
                                font: Kirigami.Theme.smallFont
                                renderType: Text.NativeRendering
                                onLinkActivated: link => Qt.openUrlExternally(link)
                            }
                        }
                    }
                }
            }
            Rule { visible: zones.visible }
            ColumnLayout {
                id: zones
                Layout.fillWidth: true
                visible: board.clock.places.length > 1
                spacing: 0
                Repeater {
                    model: zones.visible ? board.clock.places : []
                    RowLayout {
                        id: place
                        required property string modelData
                        readonly property Zone where: Zone { timeZone: place.modelData }
                        Layout.fillWidth: true
                        Layout.preferredHeight: 32
                        Layout.leftMargin: 10
                        Layout.rightMargin: 10
                        spacing: 10
                        Text { Layout.fillWidth: true; text: Zones.TimeZonesI18n.i18nCity(String(place.where.timeZone)) || place.where.timeZoneCode; textFormat: Text.PlainText; elide: Text.ElideRight; color: Kirigami.Theme.textColor; font: Kirigami.Theme.defaultFont; renderType: Text.NativeRendering }
                        Text {
                            readonly property var then: place.where.dateTime
                            text: board.clock.time(then, false) + (then.getDate() !== board.clock.here.dateTime.getDate() ? " " + month.names.dayName(then.getDay(), Locale.ShortFormat) : "")
                            textFormat: Text.PlainText
                            color: Kirigami.Theme.disabledTextColor
                            font: Kirigami.Theme.defaultFont
                            renderType: Text.NativeRendering
                        }
                    }
                }
            }
        }
    }
}
