// The pop-up of Meta+V. KDE's program shows it at the pointer, asks for these three functions by name and hides it when it says so
import QtQuick
import org.kde.kirigami as Kirigami
import org.kde.plasma.private.clipboard as Kde
import org.tgos.clipboard

FocusScope {
    id: popup
    signal requestHidePopup

    readonly property bool shown: Window.window?.visible ?? false
    implicitWidth: board.implicitWidth + 16
    implicitHeight: board.implicitHeight + 16
    focus: true
    LayoutMirroring.enabled: Application.layoutDirection === Qt.RightToLeft      // nobody does it for this window
    LayoutMirroring.childrenInherit: true

    // Before it is on the screen: the program takes the size once, and the window doesn't move again
    function updateContentSize(screen: size): void {
        board.tall = screen.height;
        board.appear();
    }
    function editClipboardContent(index: int) { board.showChange(board.first()) }
    function showBarcode(index: int): void { board.showCode(board.first()) }
    // everything was cleared
    onImplicitHeightChanged: if (shown && implicitHeight < height) { Window.window.height -= height - implicitHeight }

    Kde.HistoryModel { id: history }
    Board {
        id: board
        x: 8
        y: 8
        width: implicitWidth                 // the window gets its size from this, and only once
        height: parent.height - 16
        focus: true
        history: history
        open: popup.shown
        marks: true
        least: 300
        onDone: popup.requestHidePopup()
    }
}
