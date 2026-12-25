// The settings of the tray: KDE's own page.
import QtQuick
import org.kde.plasma.configuration

ConfigModel {
    ConfigCategory { name: i18nd("plasma_applet_org.kde.plasma.systemtray", "General"); icon: "plasma"; source: "Entries.qml" }
}
