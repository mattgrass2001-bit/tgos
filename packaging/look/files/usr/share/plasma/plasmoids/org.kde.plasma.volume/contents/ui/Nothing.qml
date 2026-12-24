// What a list says when it is empty: the shape of its lines while they are being fetched, else why there is nothing.
import QtQuick
import QtQuick.Layouts
import org.kde.kirigami as Kirigami
import org.tgos.look

Item {
    id: nothing
    property bool waiting: false
    property string iconName
    property string text
    property string more                 // a second sentence
    default property alias buttons: buttons.data
    anchors.fill: parent

    Column {
        width: parent.width
        visible: nothing.waiting
        Repeater {
            model: 4
            Item {
                required property int index
                width: parent.width
                height: 40
                Skeleton { x: 10; anchors.verticalCenter: parent.verticalCenter; width: 22; height: 22; radius: 4 }
                Skeleton { x: 44; anchors.verticalCenter: parent.verticalCenter; width: [150, 110, 170, 90][parent.index]; height: 12; radius: 4 }
            }
        }
    }
    ColumnLayout {
        anchors.centerIn: parent
        width: parent.width - 40
        visible: !nothing.waiting
        spacing: 10
        Kirigami.Icon { Layout.alignment: Qt.AlignHCenter; implicitWidth: 40; implicitHeight: 40; source: nothing.iconName; opacity: 0.4 }
        Text {
            Layout.fillWidth: true
            text: nothing.text
            textFormat: Text.PlainText
            color: Kirigami.Theme.disabledTextColor
            font: Kirigami.Theme.defaultFont
            horizontalAlignment: Text.AlignHCenter
            wrapMode: Text.Wrap
        }
        Text {
            Layout.fillWidth: true
            Layout.topMargin: -6
            visible: text !== ""
            text: nothing.more
            textFormat: Text.PlainText
            color: Kirigami.Theme.disabledTextColor
            font: Kirigami.Theme.smallFont
            horizontalAlignment: Text.AlignHCenter
            wrapMode: Text.Wrap
        }
        RowLayout { id: buttons; Layout.alignment: Qt.AlignHCenter; Layout.topMargin: 6; spacing: 6; visible: children.length > 0 }
    }
}
