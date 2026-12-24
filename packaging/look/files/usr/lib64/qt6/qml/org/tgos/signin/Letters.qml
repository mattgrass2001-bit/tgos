// Below the field: which letters the keyboard gives, that Caps Lock is on, that the number pad gives no numbers. A password that is typed blind goes wrong for these reasons
import QtQuick
import org.kde.kirigami as Kirigami
import org.kde.plasma.workspace.components as Workspace
import org.tgos.look

Row {
    id: letters
    property bool capsLock: false
    property bool numbersOff: false
    property string numbersOffText
    property string layout               // what the keyboard gives when there is only one: KWin tells the name only where it can change
    property string about
    property int wanted: 0               // the layout of the person who is about to type, if there are several
    signal changed()
    signal told(string text)             // for the ones who hear the screen
    onCapsLockChanged: if (capsLock) { told(caps.text) }
    onNumbersOffChanged: if (numbersOff) { told(numbersOffText) }

    function take(): void { if (wanted < switcher.keyboardLayout.layoutsList.length) { switcher.keyboardLayout.layout = wanted } }
    onWantedChanged: take()
    Connections { target: switcher.keyboardLayout; function onLayoutsListChanged() { if (letters.wanted > 0) { letters.take() } } }
    spacing: 16

    component Said: Row {
        property alias sign: sign.source
        property alias text: word.text
        property alias color: word.color
        height: 36
        spacing: 6
        Kirigami.Icon { id: sign; anchors.verticalCenter: parent.verticalCenter; width: 16; height: 16; color: word.color; isMask: true }
        Text { id: word; anchors.verticalCenter: parent.verticalCenter; textFormat: Text.PlainText; color: Kirigami.Theme.disabledTextColor; font: Kirigami.Theme.defaultFont; renderType: Text.NativeRendering }
    }

    Said {
        visible: letters.layout !== "" && !switcher.hasMultipleKeyboardLayouts
        sign: "input-keyboard-symbolic"
        text: letters.layout
        Accessible.role: Accessible.StaticText
        Accessible.name: letters.layout
    }
    Push {
        visible: switcher.hasMultipleKeyboardLayouts
        wordless: false
        iconName: "input-keyboard-symbolic"
        iconSize: 16
        text: switcher.layoutNames.longName
        Accessible.description: letters.about
        onClicked: { switcher.keyboardLayout.switchToNextLayout(); letters.changed() }
        Workspace.KeyboardLayoutSwitcher { id: switcher; anchors.fill: parent; acceptedButtons: Qt.NoButton }
    }
    Said {
        id: caps
        visible: letters.capsLock
        sign: "input-caps-on-symbolic"
        text: Gaps.it(Gaps.other(i18nd("plasma_login", "Caps Lock is on"), "Caps Lock is on", i18ndc("plasma_shell_org.kde.plasma.desktop", "@info:status", "Caps Lock is on")))
        color: Kirigami.Theme.neutralTextColor
        Accessible.role: Accessible.AlertMessage
        Accessible.name: text
    }
    Said {
        visible: letters.numbersOff
        sign: "dialog-warning"
        text: letters.numbersOffText
        color: Kirigami.Theme.neutralTextColor
        Accessible.role: Accessible.AlertMessage
        Accessible.name: text
    }
}
