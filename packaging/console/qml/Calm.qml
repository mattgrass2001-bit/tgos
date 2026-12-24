// Whether animations are turned off in KDE's settings.
import QtQuick
import org.kde.kirigami as Kirigami

QtObject { readonly property bool still: Kirigami.Units.longDuration <= 1 }
