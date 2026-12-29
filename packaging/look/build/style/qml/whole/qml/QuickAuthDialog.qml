/*  This file is part of the KDE project
    SPDX-FileCopyrightText: 2021 Aleix Pol Gonzalez <aleixpol@kde.org>
    SPDX-FileCopyrightText: 2023 Devin Lin <devin@kde.org>
    SPDX-FileCopyrightText: 2026 The TGOS project

    SPDX-License-Identifier: GPL-2.0-or-later
*/

// The question for the administrator's password. What polkit-kde-agent-1 wants from this window is in its QuickAuthDialog.cpp: the properties, the signals and the
// functions below keep their names. The look is ours: what will be done, the field, two buttons.

import QtQuick
import QtQuick.Layouts
import QtQuick.Controls as QQC2
import org.kde.coreaddons as KCoreAddons
import org.kde.kirigami as Kirigami
import org.kde.polkitkde 1.0

Kirigami.AbstractApplicationWindow {
    id: root
    title: said("Permission", i18n("Authentication Required"))

    // English gets everyday words. KDE's translators wrote theirs for the other languages, and polkit's own sentence says "to" only in English
    readonly property bool english: /^(en|C)/.test(Qt.locale().name)
    readonly property string plainText: {
        const wish = english ? /^Authentication is (?:required|needed) to (.+?)\.?$/.exec(mainText) : null;
        if (!wish) {
            return mainText;
        }
        const mine = who.count < 2 && [me.loginName, `${me.fullName} (${me.loginName})`].includes(who.currentDisplay);
        return (mine ? "Enter your password to " : "Enter an administrator's password to ") + asked(wish[1]);
    }
    // What pkexec runs is the caller's own text and can hold quotes and these very words. So only the end of polkit's sentence is read, and the command stays as it is, letter by letter
    function asked(wish) {
        return wish.replace(/^run `(.+)' as the super user$/, (all, command) => `run \u201c${command}\u201d as administrator`);
    }
    function said(ours, kdes) {
        return english ? ours : kdes;
    }
    KCoreAddons.KUser {
        id: me
    }

    readonly property real wantedHeight: column.implicitHeight + 32
    width: 440
    minimumWidth: 440
    maximumWidth: 440
    height: wantedHeight
    minimumHeight: wantedHeight
    maximumHeight: wantedHeight
    // a window does not follow the three by itself
    onWantedHeightChanged: {
        minimumHeight = Math.min(minimumHeight, wantedHeight);
        maximumHeight = wantedHeight;
        height = wantedHeight;
        minimumHeight = wantedHeight;
    }

    property alias password: field.text
    property int inlineMessageType: Kirigami.MessageType.Information
    property string inlineMessageText
    property var inlineMessageIcon

    property alias identitiesModel: who.model
    property alias identitiesCurrentIndex: who.currentIndex
    property alias selectedIdentity: who.currentValue

    property bool waitingForAuthentication: false

    // passed in by QuickAuthDialog.cpp
    property string mainText
    property string subtitle
    property string descriptionString
    property string descriptionActionId
    property string descriptionVendorName
    property string descriptionVendorUrl

    signal accept()
    signal reject()
    signal userSelected()

    onSelectedIdentityChanged: userSelected()
    onAccept: {
        waitingForAuthentication = true;
        if (field.text !== "") {
            field.enabled = false;
        }
    }

    function rejectPassword() {
        field.clear();
        field.enabled = true;
        waitingForAuthentication = false;
        field.forceActiveFocus();
        shake.start();
    }
    function authenticationFailure() {
        inlineMessageType = Kirigami.MessageType.Error;
        inlineMessageText = said("That password didn't work. Try again.", i18n("Authentication failure, please try again."));
        rejectPassword();
    }
    function request() {
        if (field.text !== "" && waitingForAuthentication) {
            rejectPassword();
        }
        waitingForAuthentication = false;
    }

    onActiveChanged: if (active && field.enabled) {
        field.forceActiveFocus();
    }
    onVisibleChanged: {
        if (visible) {
            field.forceActiveFocus();
        } else {
            root.reject();
        }
    }
    Shortcut {
        sequences: [StandardKey.Cancel]
        onActivated: root.reject()
    }
    RejectPasswordAnimation {
        id: shake
        target: field
    }

    Kirigami.Separator {
        anchors { top: parent.top; left: parent.left; right: parent.right }
    }

    ColumnLayout {
        id: column
        anchors { top: parent.top; left: parent.left; right: parent.right; margins: 16 }
        spacing: 16

        RowLayout {
            spacing: 16

            Kirigami.Icon {
                Layout.alignment: Qt.AlignTop
                source: "dialog-password"
                implicitWidth: 48
                implicitHeight: 48
            }
            ColumnLayout {
                Layout.fillWidth: true
                Layout.alignment: Qt.AlignVCenter
                spacing: 6

                Kirigami.Heading {
                    Layout.fillWidth: true
                    level: 3
                    text: root.plainText
                    textFormat: Text.PlainText
                    wrapMode: Text.Wrap
                }
                // whose password. With several administrators, one can be chosen
                Flow {
                    Layout.fillWidth: true
                    visible: who.currentDisplay !== ""
                    spacing: 6

                    QQC2.Label {
                        color: Kirigami.Theme.disabledTextColor
                        text: root.said("Password of %1".arg(who.currentDisplay), i18n("Authenticating as %1", who.currentDisplay))
                        textFormat: Text.PlainText
                    }
                    SwitchButton {
                        id: who
                        visible: count > 1
                    }
                }
            }
        }

        ColumnLayout {
            spacing: 8

            Kirigami.PasswordField {
                id: field
                Layout.fillWidth: true
                Layout.preferredHeight: 36
                placeholderText: i18n("Password…").replace(/[\s\u00a0]*…$/, "")
                onAccepted: root.accept()
                onTextEdited: if (root.inlineMessageType === Kirigami.MessageType.Error) {
                    root.inlineMessageText = "";
                }
            }
            QQC2.Label {
                Layout.fillWidth: true
                visible: root.inlineMessageText !== ""
                text: root.inlineMessageText
                textFormat: Text.PlainText
                wrapMode: Text.Wrap
                color: root.inlineMessageType === Kirigami.MessageType.Error ? Kirigami.Theme.negativeTextColor : Kirigami.Theme.textColor
                Accessible.role: Accessible.AlertMessage
            }
        }

        GridLayout {
            Layout.fillWidth: true
            visible: details.checked
            columns: 2
            columnSpacing: 12
            rowSpacing: 6

            component Name: QQC2.Label {
                Layout.alignment: Qt.AlignRight | Qt.AlignTop
                color: Kirigami.Theme.disabledTextColor
            }
            component Value: QQC2.Label {
                Layout.fillWidth: true
                textFormat: Text.PlainText
                wrapMode: Text.WrapAtWordBoundaryOrAnywhere
            }
            Name { text: i18n("Action:") }
            Value { text: root.descriptionString }
            Name { text: i18n("ID:") }
            Value { text: root.descriptionActionId }
            Name { text: i18n("Vendor:") }
            Kirigami.UrlButton {
                Layout.fillWidth: true
                horizontalAlignment: Text.AlignLeft
                text: root.descriptionVendorName
                url: root.descriptionVendorUrl
            }
        }

        RowLayout {
            spacing: 8

            QQC2.Button {
                id: details
                Layout.preferredHeight: 36
                text: i18n("Details")
                checkable: true
            }
            Item {
                Layout.fillWidth: true
            }
            QQC2.BusyIndicator {
                Layout.preferredWidth: 22
                Layout.preferredHeight: 22
                visible: root.waitingForAuthentication
            }
            QQC2.Button {
                Layout.preferredHeight: 36
                text: i18n("Cancel")
                onClicked: root.reject()
            }
            QQC2.Button {
                Layout.preferredHeight: 36
                highlighted: true
                enabled: !root.waitingForAuthentication
                text: i18n("OK")
                onClicked: root.accept()
            }
        }
    }
}
