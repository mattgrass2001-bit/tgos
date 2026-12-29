// A month; a press on its name shows the months of the year, and one more the years. The days, their events and the calendars of other countries come from KDE's calendar module.
import QtQuick
import org.kde.kirigami as Kirigami
import org.kde.plasma.workspace.calendar as Dates
import org.tgos.look

FocusScope {
    id: board

    required property var clock
    readonly property var chosen: clock.chosen
    readonly property var names: Qt.locale(Qt.locale().uiLanguages[0])       // the names of months are words of the language, whatever region writes the dates
    readonly property bool events: chosen.enabledCalendarPlugins.length > 0
    property int level: 0                // 0 a month, 1 a year, 2 twelve years
    property date day: new Date()        // whose events are shown
    readonly property var today: clock.here.dateTime
    readonly property date seen: days.displayedDate
    readonly property bool away: level > 0 || seen.getMonth() !== today.getMonth() || seen.getFullYear() !== today.getFullYear()
    readonly property alias daysModel: days.daysModel
    signal came                          // news about the events of a day

    readonly property int row: Math.max(36, Math.round(letters.height * 1.9))
    readonly property int weekWidth: chosen.showWeekNumbers ? 32 : 0
    readonly property real cell: (width - weekWidth) / 7
    implicitHeight: 40 + 24 + 6 * row

    FontMetrics { id: letters; font: Kirigami.Theme.defaultFont }

    Dates.EventPluginsManager { id: kinds; enabledPlugins: board.chosen.enabledCalendarPlugins }
    Dates.Calendar {
        id: days
        days: 7
        weeks: 6
        firstDayOfWeek: board.chosen.firstDayOfWeek >= 0 ? board.chosen.firstDayOfWeek : Qt.locale().firstDayOfWeek
        today: board.today
        Component.onCompleted: daysModel.setPluginsManager(kinds)
    }
    Connections {
        target: days.daysModel
        function onAgendaUpdated(date) { board.came() }
    }

    function same(a: date, b: date): bool { return a.getFullYear() === b.getFullYear() && a.getMonth() === b.getMonth() && a.getDate() === b.getDate() }
    function reset(): void {
        // each of them makes all days anew, and the panel would open later for nothing
        if (away) { days.resetToToday() }
        level = 0;
        if (!same(day, today)) { day = today }
    }
    function go(steps: int): void {
        if (level === 0) {
            for (let i = 0; i < Math.abs(steps); ++i) { if (steps > 0) { days.nextMonth() } else { days.previousMonth() } }
        } else {
            days.goToYear(Math.max(1, seen.getFullYear() + steps * (level === 1 ? 1 : 12)));
        }
        sheet.come(steps * (Application.layoutDirection === Qt.RightToLeft ? -24 : 24), 0);
    }
    function step(by: int): void {
        const next = new Date(day.getFullYear(), day.getMonth(), day.getDate() + by), months = (next.getFullYear() - seen.getFullYear()) * 12 + next.getMonth() - seen.getMonth();
        day = next;
        if (months !== 0) { go(months) }
    }
    onLevelChanged: sheet.come(0, 10)

    Keys.onPressed: event => {
        if (event.key === Qt.Key_PageUp || event.key === Qt.Key_PageDown) { go(event.key === Qt.Key_PageDown ? 1 : -1); event.accepted = true }
        else if (event.key === Qt.Key_Home) { reset(); event.accepted = true }
        else if (event.key === Qt.Key_Escape && level > 0) { level -= 1; event.accepted = true }
    }
    WheelHandler {
        property real turned: 0
        onWheel: wheel => {
            turned += wheel.angleDelta.y * (wheel.inverted ? -1 : 1);
            const steps = Math.trunc(turned / 120);
            turned -= steps * 120;
            if (steps !== 0) { board.go(-steps) }
        }
    }

    // ---- the line above ---------------------------------------------------------------------------------------------------------------------------

    Push {
        id: name
        anchors.left: parent.left
        text: board.level === 0 ? board.names.standaloneMonthName(board.seen.getMonth(), Locale.LongFormat) + " " + board.seen.getFullYear()
              : board.level === 1 ? String(board.seen.getFullYear()) : years.first + " – " + (years.first + 11)
        contentItem: Item {
            implicitWidth: title.implicitWidth
            Title { id: title; anchors.centerIn: parent; text: name.text; scale: name.down ? 0.92 : 1; Behavior on scale { NumberAnimation { duration: name.down ? Kirigami.Units.shortDuration / 2 : Kirigami.Units.longDuration; easing.type: Easing.OutCubic } } }
        }
        implicitWidth: title.implicitWidth + 20
        implicitHeight: 36                   // always one line. A button's own height is that of its words in the width of the month before
        enabled: board.level < 2
        opacity: 1
        onClicked: board.level += 1
    }
    Row {
        anchors.right: parent.right
        layoutDirection: Application.layoutDirection === Qt.RightToLeft ? Qt.RightToLeft : Qt.LeftToRight
        Push {
            visible: board.away
            text: i18ndc("plasmashellprivateplugin", "Reset calendar to today", "Today")
            onClicked: board.reset()
        }
        Push { iconName: "go-previous-symbolic"; iconSize: 16; text: board.level === 0 ? i18nd("plasmashellprivateplugin", "Previous Month") : i18nd("plasmashellprivateplugin", "Previous Year"); onClicked: board.go(-1) }
        Push { iconName: "go-next-symbolic"; iconSize: 16; text: board.level === 0 ? i18nd("plasmashellprivateplugin", "Next Month") : i18nd("plasmashellprivateplugin", "Next Year"); onClicked: board.go(1) }
    }

    // ---- what changes -----------------------------------------------------------------------------------------------------------------------------

    Item {
        id: sheet
        y: 40
        width: parent.width
        height: parent.height - 40
        property real fromX: 0
        property real fromY: 0
        property real there: 1
        opacity: there
        transform: Translate { x: (1 - sheet.there) * sheet.fromX; y: (1 - sheet.there) * sheet.fromY }
        NumberAnimation { id: coming; target: sheet; property: "there"; from: 0; to: 1; duration: Kirigami.Units.longDuration; easing.type: Easing.OutCubic }
        function come(x: real, y: real): void {
            fromX = x;
            fromY = y;
            coming.restart();
        }

        component Small: Text {
            color: Kirigami.Theme.disabledTextColor
            font: Fonts.small
            textFormat: Text.PlainText
            horizontalAlignment: Text.AlignHCenter
            verticalAlignment: Text.AlignVCenter
            fontSizeMode: Text.HorizontalFit
            minimumPointSize: 6
            renderType: Text.NativeRendering
        }

        FocusScope {
            id: month
            anchors.fill: parent
            visible: board.level === 0
            activeFocusOnTab: board.events
            Accessible.role: Accessible.Table
            Accessible.name: board.day.toLocaleDateString(Qt.locale(), Locale.LongFormat)
            Keys.onLeftPressed: event => { if (board.events) { board.step(Application.layoutDirection === Qt.RightToLeft ? 1 : -1) } else { event.accepted = false } }
            Keys.onRightPressed: event => { if (board.events) { board.step(Application.layoutDirection === Qt.RightToLeft ? -1 : 1) } else { event.accepted = false } }
            Keys.onUpPressed: event => { if (board.events) { board.step(-7) } else { event.accepted = false } }
            Keys.onDownPressed: event => { if (board.events) { board.step(7) } else { event.accepted = false } }

            Row {
                x: LayoutMirroring.enabled ? 0 : board.weekWidth
                Repeater {
                    model: 7
                    Small { required property int index; width: board.cell; height: 24; text: board.names.dayName((days.firstDayOfWeek + index) % 7, Locale.ShortFormat) }
                }
            }
            Column {
                y: 24
                visible: board.weekWidth > 0
                anchors.left: parent.left
                Repeater { model: board.weekWidth > 0 ? days.weeksModel : 0; Small { required property var modelData; width: board.weekWidth; height: board.row; text: modelData } }
            }
            Grid {
                y: 24
                anchors.right: parent.right
                columns: 7
                Repeater {
                    model: days.daysModel
                    Item {
                        id: one
                        required property int index
                        required property var model
                        readonly property date date: new Date(model.yearNumber, model.monthNumber - 1, model.dayNumber)
                        readonly property bool now: board.same(date, board.today)
                        width: board.cell
                        height: board.row
                        Accessible.role: Accessible.Cell
                        Accessible.name: date.toLocaleDateString(Qt.locale(), Locale.LongFormat)

                        Rectangle {
                            anchors.centerIn: parent
                            width: Math.min(parent.width - 4, Math.max(32, parent.height - 4))
                            height: parent.height - 4
                            radius: 8
                            visible: one.now
                            color: Kirigami.Theme.highlightColor
                        }
                        Press {
                            anchors.centerIn: parent
                            width: Math.min(parent.width - 4, Math.max(32, parent.height - 4))
                            height: parent.height - 4
                            hovered: hold.containsMouse
                            pressed: hold.pressed
                            chosen: board.events && month.activeFocus && board.same(one.date, board.day)
                        }
                        // the day whose events stand below
                        Rectangle {
                            anchors.centerIn: parent
                            width: Math.min(parent.width - 4, Math.max(32, parent.height - 4))
                            height: parent.height - 4
                            radius: 8
                            visible: board.events && !one.now && board.same(one.date, board.day)
                            color: Qt.alpha(Kirigami.Theme.textColor, 0.1)
                        }
                        Column {
                            anchors.centerIn: parent
                            Text {
                                width: board.cell
                                text: one.model.dayLabel || one.model.dayNumber
                                textFormat: Text.PlainText
                                color: one.now ? Kirigami.Theme.highlightedTextColor : one.model.isCurrent ? Kirigami.Theme.textColor : Kirigami.Theme.disabledTextColor
                                font: one.now ? Fonts.title : Kirigami.Theme.defaultFont
                                horizontalAlignment: Text.AlignHCenter
                                renderType: Text.NativeRendering
                            }
                            Small {
                                id: under
                                width: board.cell - 4
                                visible: text !== "" && implicitWidth <= width          // the day in another calendar fits, the name of a holiday stands below the month
                                text: board.events ? one.model.subDayLabel ?? "" : ""
                                color: one.now ? Kirigami.Theme.highlightedTextColor : Kirigami.Theme.disabledTextColor
                            }
                        }
                        Rectangle {
                            x: Math.round(parent.width / 2) + (under.visible ? 10 : -2)
                            y: under.visible ? 5 : parent.height - 8
                            width: 4
                            height: 4
                            radius: height / 2
                            visible: board.events && (one.model.containsMajorEventItems || one.model.containsMinorEventItems) === true
                            color: one.now ? Kirigami.Theme.highlightedTextColor : one.model.eventColor || Kirigami.Theme.highlightColor
                        }
                        MouseArea {
                            id: hold
                            anchors.fill: parent
                            enabled: board.events
                            hoverEnabled: true
                            onClicked: {
                                month.forceActiveFocus(Qt.MouseFocusReason);
                                board.step(Math.round((Date.UTC(one.date.getFullYear(), one.date.getMonth(), one.date.getDate()) - Date.UTC(board.day.getFullYear(), board.day.getMonth(), board.day.getDate())) / 86400000));
                            }
                        }
                    }
                }
            }
        }

        // the months of a year, or twelve years
        Grid {
            id: years
            readonly property int first: board.seen.getFullYear() - (board.seen.getFullYear() - 1) % 12
            anchors.fill: parent
            visible: board.level > 0
            columns: 3
            Repeater {
                model: 12
                Push {
                    id: field
                    required property int index
                    readonly property int year: board.level === 2 ? years.first + index : board.seen.getFullYear()
                    readonly property bool now: year === board.today.getFullYear() && (board.level === 2 || index === board.today.getMonth())
                    width: years.width / 3
                    height: years.height / 4
                    wordless: false
                    text: board.level === 2 ? String(year) : board.names.standaloneMonthName(index, Locale.LongFormat)
                    contentItem: Text {
                        text: field.text
                        textFormat: Text.PlainText
                        color: field.now ? Kirigami.Theme.linkColor : Kirigami.Theme.textColor
                        font: field.now ? Fonts.title : Kirigami.Theme.defaultFont
                        horizontalAlignment: Text.AlignHCenter
                        verticalAlignment: Text.AlignVCenter
                        fontSizeMode: Text.HorizontalFit
                        minimumPointSize: 7
                        renderType: Text.NativeRendering
                    }
                    onClicked: {
                        if (board.level === 2) { days.goToYear(year) } else { days.goToMonth(index + 1) }
                        board.level -= 1;
                    }
                }
            }
        }
    }
}
