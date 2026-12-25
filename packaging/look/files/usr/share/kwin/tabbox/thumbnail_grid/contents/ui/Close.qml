// The cross on the picture that the pointer is on. It has a ground of its own, since the picture below can have any color.
import QtQuick
import org.kde.kirigami as Kirigami
import org.tgos.look

Rectangle {
    signal closes()
    implicitWidth: cross.implicitWidth
    implicitHeight: cross.implicitHeight
    radius: 8
    color: Kirigami.Theme.backgroundColor

    Push {
        id: cross
        implicitHeight: 32
        iconSize: 16
        iconName: "window-close-symbolic"
        text: i18ndc("kwin", "@info:tooltip as in: 'close this window'", "Close window")
        framed: true
        focusPolicy: Qt.NoFocus
        onClicked: parent.closes()
    }
}
