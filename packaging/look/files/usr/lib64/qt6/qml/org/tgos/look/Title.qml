import QtQuick
import org.kde.kirigami as Kirigami

Text {
    color: Kirigami.Theme.textColor
    font { family: Kirigami.Theme.defaultFont.family; pointSize: Kirigami.Theme.defaultFont.pointSize; weight: Font.DemiBold }
    textFormat: Text.PlainText
    elide: Text.ElideRight
    renderType: Text.NativeRendering
}
