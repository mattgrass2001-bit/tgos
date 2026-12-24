// What is playing, with its three buttons, in the lower left corner of a locked screen
import QtQuick
import org.kde.kirigami as Kirigami
import org.kde.plasma.private.mpris as Mpris
import org.tgos.look

Item {
    id: playing
    readonly property string domain: "plasma_shell_org.kde.plasma.desktop"
    height: 40
    visible: players.count > 0 && width >= 200

    Repeater {
        id: players
        model: Mpris.MultiplexerModel {}
        Item {
            id: one
            required property var model
            anchors.fill: parent
            enabled: model.canControl

            Rectangle {
                id: cover
                anchors.left: parent.left
                visible: picture.status === Image.Ready
                width: visible ? 40 : 0
                height: 40
                radius: 8
                color: Qt.alpha(Kirigami.Theme.textColor, 0.12)
                Kirigami.ShadowedImage { id: picture; anchors.fill: parent; radius: 8; source: one.model.artUrl; sourceSize.height: 40 * 2; fillMode: Image.PreserveAspectCrop }
            }
            Column {
                anchors { left: cover.right; leftMargin: cover.visible ? 12 : 0; right: buttons.left; rightMargin: 12; verticalCenter: parent.verticalCenter }
                component Words: Text {
                    width: parent.width
                    textFormat: Text.PlainText
                    elide: Text.ElideRight
                    maximumLineCount: 1
                    horizontalAlignment: Text.AlignLeft
                    font: Kirigami.Theme.defaultFont
                    renderType: Text.NativeRendering
                }
                Words {
                    text: one.model.track || (one.model.playbackStatus > Mpris.PlaybackStatus.Stopped ? i18ndc(playing.domain, "@info:status", "No title") : i18ndc(playing.domain, "@info:status", "No media playing"))
                    color: Kirigami.Theme.textColor
                }
                Words { visible: text !== ""; text: one.model.artist || one.model.identity; color: Kirigami.Theme.disabledTextColor }
            }
            Row {
                id: buttons
                anchors { right: parent.right; verticalCenter: parent.verticalCenter }
                readonly property bool mirrored: Application.layoutDirection === Qt.RightToLeft
                spacing: 2
                Push {
                    visible: one.model.canGoPrevious || one.model.canGoNext
                    enabled: one.model.canGoPrevious
                    iconSize: 16
                    iconName: buttons.mirrored ? "media-skip-forward-symbolic" : "media-skip-backward-symbolic"
                    text: i18ndc(playing.domain, "@action:button Accessible only", "Previous track")
                    onClicked: one.model.container.Previous()
                }
                Push {
                    iconName: one.model.playbackStatus === Mpris.PlaybackStatus.Playing ? "media-playback-pause-symbolic" : "media-playback-start-symbolic"
                    text: i18ndc(playing.domain, "@action:button Accessible only", "Play or Pause media")
                    onClicked: one.model.container.PlayPause()
                }
                Push {
                    visible: one.model.canGoPrevious || one.model.canGoNext
                    enabled: one.model.canGoNext
                    iconSize: 16
                    iconName: buttons.mirrored ? "media-skip-backward-symbolic" : "media-skip-forward-symbolic"
                    text: i18ndc(playing.domain, "@action:button Accessible only", "Next track")
                    onClicked: one.model.container.Next()
                }
            }
        }
    }
}
