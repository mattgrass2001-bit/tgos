// What the parts of the desktop have to know of each other. They all live in one engine, so there is one of this.
pragma Singleton
import QtQuick

QtObject {
    property int bars: 0        // how many bars have the status button: the system tray's own one hides while there is one
    property int open: 0        // how many status panels are open: they show the volume and the brightness themselves
}
