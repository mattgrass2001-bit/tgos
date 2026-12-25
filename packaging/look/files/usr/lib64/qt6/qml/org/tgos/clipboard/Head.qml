// The first line of a page behind an entry: the way back, its name, and at its end what can be done with it. In the tray, the tray has all of that in its own title line
import QtQuick
import QtQuick.Layouts
import org.tgos.look

RowLayout {
    id: head
    property string title
    signal back
    height: visible ? 36 : 0
    spacing: 4

    Push {
        text: i18ndc("plasma_applet_org.kde.plasma.systemtray", "@action:button", "Go Back")
        iconName: Application.layoutDirection === Qt.RightToLeft ? "go-next-symbolic" : "go-previous-symbolic"
        iconSize: 16
        onClicked: head.back()
    }
    Title { Layout.fillWidth: true; text: head.title; horizontalAlignment: Text.AlignLeft }
}
