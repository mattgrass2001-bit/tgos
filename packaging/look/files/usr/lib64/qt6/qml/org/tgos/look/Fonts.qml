// The letters that a screen has beside the usual ones. Not Kirigami.Theme.smallFont: Plasma looks for that setting under a name that nobody writes, and takes 2 points less than
// the usual size in the bar and its pop-ups, while it is 1 point less in every program.
pragma Singleton
import QtQuick

QtObject {
    readonly property font small: Qt.font({family: Application.font.family, pointSize: Application.font.pointSize * 0.9})                      // a second row, the head of a group, a time
    readonly property font title: Qt.font({family: Application.font.family, pointSize: Application.font.pointSize, weight: 600})
    // A pop-up of a fixed width gets this much wider for somebody who reads larger letters than the usual 10 points: words would end in dots otherwise.
    readonly property real grow: Math.max(1, Math.min(1.5, Application.font.pointSize / 10))
    readonly property font mark: Qt.font({family: Application.font.family, pointSize: Application.font.pointSize * 0.77, weight: 600})         // a number in a mark at the corner of a picture
    readonly property font page: Qt.font({family: Application.font.family, pointSize: Application.font.pointSize * 1.35, weight: 600})         // the name of a page, a question on a full screen
}
