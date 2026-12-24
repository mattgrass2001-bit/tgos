// The letters that a screen has beside the usual ones. Not Kirigami.Theme.smallFont: Plasma looks for that setting under a name that nobody writes, and takes 2 points less than
// the usual size in the bar and its pop-ups, while it is 1 point less in every program.
pragma Singleton
import QtQuick

QtObject {
    readonly property font small: Qt.font({family: Application.font.family, pointSize: Application.font.pointSize * 0.9})                      // a second row, the head of a group, a time
    readonly property font title: Qt.font({family: Application.font.family, pointSize: Application.font.pointSize, weight: 600})
    readonly property font page: Qt.font({family: Application.font.family, pointSize: Application.font.pointSize * 1.35, weight: 600})         // the name of a page, a question on a full screen
}
