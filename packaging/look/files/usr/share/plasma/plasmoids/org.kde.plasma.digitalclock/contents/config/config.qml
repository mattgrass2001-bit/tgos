// The settings of the clock: KDE's own pages, and one for each kind of event that is switched on.
import QtQuick
import org.kde.plasma.configuration
import org.kde.plasma.plasmoid
import org.kde.plasma.workspace.calendar as Dates

ConfigModel {
    id: pages
    ConfigCategory { name: i18nd("plasma_applet_org.kde.plasma.digitalclock", "Appearance"); icon: "preferences-desktop-color"; source: "Appearance.qml" }
    ConfigCategory { name: i18nd("plasma_applet_org.kde.plasma.digitalclock", "Calendar"); icon: "office-calendar"; source: "Calendar.qml" }
    ConfigCategory { name: i18nd("plasma_applet_org.kde.plasma.digitalclock", "Time Zones"); icon: "preferences-system-time"; source: "TimeZones.qml" }

    readonly property Dates.EventPluginsManager kinds: Dates.EventPluginsManager { Component.onCompleted: populateEnabledPluginsList(Plasmoid.configuration.enabledCalendarPlugins) }
    readonly property Instantiator more: Instantiator {
        model: pages.kinds.model
        delegate: ConfigCategory {
            required property string display
            required property string decoration
            required property string configUi
            required property string configModule
            required property string configComponent
            required property string pluginId
            name: display
            icon: decoration
            source: configUi
            configUiModule: configModule
            configUiComponent: configComponent
            visible: Plasmoid.configuration.enabledCalendarPlugins.indexOf(pluginId) >= 0
        }
        onObjectAdded: (index, page) => pages.appendCategory(page)
        onObjectRemoved: (index, page) => pages.removeCategory(page)
    }
}
