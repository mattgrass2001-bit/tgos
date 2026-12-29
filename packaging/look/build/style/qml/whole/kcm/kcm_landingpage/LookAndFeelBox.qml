/*
    SPDX-FileCopyrightText: 2025 Vlad Zahorodnii <vlad.zahorodnii@kde.org>

    SPDX-License-Identifier: GPL-2.0-or-later
*/

pragma ComponentBehavior: Bound

import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

import org.kde.kirigami as Kirigami
import org.kde.plasma.landingpage.kcm
import org.tgos.look as Look

Column {
    id: root

    required property ButtonGroup group
    property string packageId
    property int variant

    property alias checked: button.checked
    property alias popupEnabled: indicator.visible
    property alias preview: button.contentItem
    // the two of TGOS are the light and the dark one, as in the welcome. Only the list behind the arrow, with KDE's looks in it, needs the whole name
    property string text: ({"TGOS light": "Light", "TGOS dark": "Dark"})[metaData.name] ?? metaData.name

    readonly property alias previewImage: previewImage
    readonly property int implicitButtonHeight: Kirigami.Units.gridUnit * 5
    readonly property int implicitButtonWidth: implicitButtonHeight * 1.6
    readonly property alias hovered: button.hovered

    signal toggled()
    signal accepted(id: string)

    spacing: Kirigami.Units.smallSpacing

    AbstractButton {
        id: button

        text: root.text

        implicitWidth: root.implicitButtonWidth
        implicitHeight: root.implicitButtonHeight

        ButtonGroup.group: root.group
        checkable: true

        Kirigami.Theme.inherit: false
        Kirigami.Theme.colorSet: Kirigami.Theme.View

        hoverEnabled: true
        padding: 4

        onToggled: root.toggled()

        contentItem: Image {
            id: previewImage
            sourceSize: Qt.size(width * Screen.devicePixelRatio, height * Screen.devicePixelRatio)
            source: metaData.preview
            layer.enabled: true
        }

        background: null

        // The picture is not round, so an edge in the color of the page lies over its corners, and the ring around it
        Rectangle {
            z: 1
            anchors.fill: parent
            radius: 8
            color: "transparent"
            border { width: 4; color: root.Kirigami.Theme.backgroundColor }
        }
        Rectangle {
            z: 1
            anchors.fill: parent
            radius: 8
            color: "transparent"
            border {
                width: button.checked ? 2 : 1
                color: button.checked ? Kirigami.Theme.highlightColor : Qt.alpha(Kirigami.Theme.textColor, button.down ? 0.35 : button.hovered ? 0.25 : 0.1)
            }
        }

        indicator: AbstractButton {
            id: indicator

            // on the corner of the picture
            z: 2
            anchors { right: parent.right; bottom: parent.bottom; margins: 8 }
            hoverEnabled: true
            implicitWidth: 24
            implicitHeight: 24
            padding: 4

            visible: root.popupEnabled

            text: i18nc("@action:button", "Change global theme")
            display: AbstractButton.IconOnly

            Accessible.role: Accessible.ButtonMenu

            property Popup popup

            contentItem: Kirigami.Icon {
                source: "arrow-down"
            }

            background: Rectangle {
                radius: 8
                color: Kirigami.Theme.backgroundColor
                border { width: 1; color: Kirigami.ColorUtils.linearInterpolation(Kirigami.Theme.backgroundColor, Kirigami.Theme.textColor, 0.1) }

                Look.Press {
                    anchors.fill: parent
                    hovered: indicator.hovered
                    pressed: indicator.down || (indicator.popup?.visible ?? false)
                    chosen: indicator.visualFocus
                }
            }

            onClicked: {
                if (popup) {
                    popup.close();
                } else {
                    popup = popupComponent.createObject(root)
                    popup.open();
                }
            }
        }
    }

    Label {
        id: label
        width: button.implicitWidth
        text: root.text
        textFormat: Text.PlainText
        horizontalAlignment: Text.AlignHCenter
        wrapMode: Text.Wrap

        Rectangle {
            anchors.horizontalCenter: parent.horizontalCenter
            anchors.bottom: parent.bottom
            width: parent.paintedWidth
            height: 1
            color: Kirigami.Theme.highlightColor
            opacity: button.visualFocus ? 1 : 0
        }
    }

    Component {
        id: popupComponent

        Popup {
            id: popup
            y: button.height
            implicitHeight: Math.min(contentItem.implicitHeight + topPadding + bottomPadding, Kirigami.Units.gridUnit * 40, root.Window.height - Kirigami.Units.gridUnit * 10)

            focus: true
            popupType: Popup.Item
            padding: 1
            clip: false
            modal: true

            contentItem: ScrollView {
                ScrollBar.horizontal.policy: ScrollBar.AlwaysOff
                contentWidth: listView.implicitWidth
                contentHeight: listView.implicitHeight
                focus: true
                clip: true

                bottomPadding: leftPadding > 0 ? leftPadding : Kirigami.Units.mediumSpacing

                ListView {
                    id: listView
                    Accessible.role: Accessible.List // TODO: remove once Qt sets this automatically
                    Accessible.name: i18nc("@label accessible", "Global theme")
                    focus: true
                    implicitWidth: button.width
                    implicitHeight: contentHeight

                    // Note: Make sure this model is not part of the direct instantiation of the main
                    // page, to avoid doing a lot of potentially unnecessary lookup of LookAndFeel
                    // data from disk. In this case, this popup is dynamically created so we only
                    // load data when the popup is visible.
                    model: LookAndFeelModel {
                        variant: root.variant
                    }

                    delegate: ItemDelegate {
                        id: delegate

                        required property string packageId
                        required property string preview
                        required property string name

                        text: name

                        width: ListView.view.width

                        contentItem: Column {
                            spacing: Kirigami.Units.smallSpacing

                            Image {
                                width: parent.width
                                height: width / 1.6
                                source: delegate.preview
                            }

                            Label {
                                width: parent.width
                                horizontalAlignment: Text.AlignHCenter
                                text: delegate.text
                                textFormat: Text.PlainText
                                elide: Text.ElideRight
                            }
                        }

                        onClicked: {
                            root.accepted(delegate.packageId);
                            popup.close();
                        }
                    }
                }
            }

            background: Kirigami.ShadowedRectangle {
                Kirigami.Theme.inherit: false
                Kirigami.Theme.colorSet: Kirigami.Theme.View

                color: Kirigami.Theme.backgroundColor

                radius: 12

                border.width: 1
                border.color: Kirigami.ColorUtils.linearInterpolation(Kirigami.Theme.backgroundColor, Kirigami.Theme.textColor, 0.1)

                shadow {
                    size: 24
                    yOffset: 4
                    color: Qt.rgba(0, 0, 0, 0.18)
                }
            }

            onAboutToShow: {
                listView.currentIndex = listView.model.indexOf(root.packageId);
            }

            onClosed: {
                if (indicator.popup) {
                    indicator.popup.destroy()
                    indicator.popup = null
                }
            }
        }
    }

    LookAndFeelMetaData {
        id: metaData
        packageId: root.packageId
    }
}
