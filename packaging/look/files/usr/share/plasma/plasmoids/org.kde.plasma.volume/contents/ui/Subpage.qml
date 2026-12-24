// A page behind a line: back, its name, perhaps a switch for all of it, and at the foot the way to the settings.
import QtQuick
import QtQuick.Layouts
import org.kde.kirigami as Kirigami
import org.tgos.look

Page {
    id: sub
    required property var panel
    required property string name
    property string title
    property string module               // its page in the settings program
    property bool switches: false
    property bool on: false              // as the PC reports it
    property bool wanted: false
    // a radio needs a second or two; until then the switch shows what was asked for, and goes back when nothing came of it
    readonly property bool turning: patience.running
    readonly property bool shown: turning ? wanted : on
    default property alias content: middle.data
    property alias foot: extra.data
    signal switched(bool on)
    property var before: on => true      // may stop a change, to ask first
    property Flickable scrolls: null

    function turn(on: bool): void {
        wanted = on;
        patience.restart();
        switched(on);
    }

    here: panel.page === name
    fromSide: 24
    onOnChanged: patience.stop()
    // what is connected or in use stands at the top
    onHereChanged: if (here && scrolls) { scrolls.contentY = 0 }

    Timer { id: patience; interval: 8000 }

    RowLayout {
        id: head
        width: parent.width
        spacing: 6
        Push {
            text: Say.it(i18ndc("systemsettings", "@action:button go back", "Back"))
            iconName: Application.layoutDirection === Qt.RightToLeft ? "go-next-symbolic" : "go-previous-symbolic"
            iconSize: 16
            onClicked: sub.panel.go("home")
        }
        Title { Layout.fillWidth: true; text: sub.title; horizontalAlignment: Text.AlignLeft }
        Line {
            visible: sub.switches
            implicitWidth: 54
            implicitHeight: 36
            Accessible.name: sub.title
            switches: true
            on: sub.shown
            onClicked: if (sub.before(!sub.shown)) { sub.turn(!sub.shown) }
        }
    }
    Item {
        id: middle
        anchors { left: parent.left; right: parent.right; top: head.bottom; topMargin: 4; bottom: foot.top; bottomMargin: 4 }
    }
    ColumnLayout {
        id: foot
        anchors { left: parent.left; right: parent.right; bottom: parent.bottom }
        spacing: 2
        Rectangle { Layout.fillWidth: true; Layout.leftMargin: 10; Layout.rightMargin: 10; implicitHeight: 1; color: Kirigami.Theme.textColor; opacity: 0.1 }
        ColumnLayout { id: extra; spacing: 2; Layout.fillWidth: true }
        Line { Layout.fillWidth: true; iconName: "configure"; text: i18nd("kcm_bluetooth", "Settings"); onClicked: sub.panel.settings(sub.module) }
    }
}
