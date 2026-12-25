// What opens over the keys: other letters, languages. KDE's program puts its list of languages on it.
import QtQuick
import org.kde.kirigami as Kirigami

Kirigami.ShadowedRectangle {
    property BreezeConstants theme
    color: BreezeConstants.ground
    radius: 16
    border { width: 1; color: Kirigami.ColorUtils.tintWithAlpha(BreezeConstants.ground, BreezeConstants.ink, 0.1) }
    shadow { size: 24; yOffset: 4; color: Qt.rgba(0, 0, 0, 0.18) }
}
