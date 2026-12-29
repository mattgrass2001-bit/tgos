// The page "Console Mode" in Settings. What its switches do: page.cpp
import QtQuick
import QtQuick.Controls as QQC2
import org.kde.kcmutils as KCM
import org.kde.kirigami as Kirigami

KCM.SimpleKCM {
    id: root

    implicitWidth: Kirigami.Units.gridUnit * 36
    implicitHeight: Kirigami.Units.gridUnit * 24

    headerPaddingEnabled: false     // the message touches the edges, as on KDE's pages
    header: Kirigami.InlineMessage {
        position: Kirigami.InlineMessage.Position.Header
        type: Kirigami.MessageType.Error
        text: kcm.known ? qsTr("That didn’t work. Try again.") : qsTr("These settings can’t be read right now.")
        visible: kcm.failed
        showCloseButton: true
        onVisibleChanged: if (!visible && kcm.failed) { kcm.close() }
    }

    Kirigami.Form {
        Kirigami.FormGroup {
            Kirigami.FormEntry {
                title: qsTr("Console mode:")
                subtitle: qsTr("Fills the screen with your games, made for a TV and a controller. What’s open stays open.")
                contentItem: QQC2.Button {
                    icon.name: "input-gamepad-symbolic"
                    text: qsTr("Open Console Mode")
                    enabled: !kcm.opening
                    Accessible.description: qsTr("Fills the screen with your games, made for a TV and a controller. What’s open stays open.")
                    onClicked: kcm.open()
                }
            }
        }
        Kirigami.FormGroup {
            Kirigami.FormEntry {
                title: qsTr("Signing in:")
                contentItem: QQC2.Switch {
                    text: qsTr("Start in console mode after signing in")
                    enabled: kcm.known
                    checked: kcm.start
                    onToggled: kcm.set("start", checked)
                }
            }
            Kirigami.FormEntry {
                title: qsTr("Controller:")
                subtitle: qsTr("Hold the center (home) button for 5 seconds, on the desktop or in a game.")
                contentItem: QQC2.Switch {
                    text: qsTr("Open it with the controller")
                    enabled: kcm.known
                    checked: kcm.button
                    Accessible.description: qsTr("Hold the center (home) button for 5 seconds, on the desktop or in a game.")
                    onToggled: kcm.set("button", checked)
                }
            }
        }
    }
}
