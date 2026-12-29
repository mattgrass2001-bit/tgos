// The panel: two sliders and a few lines, and behind a line with an arrow a page of its own in the same place.
import QtQuick
import QtQuick.Layouts
import org.kde.bluezqt as BluezQt
import org.kde.kcmutils as Settings
import org.kde.kirigami as Kirigami
import org.kde.plasma.plasmoid
import org.tgos.look

FocusScope {
    id: board

    required property var status
    readonly property var words: status.words
    property string page: "home"
    // a page is made when it is first opened, and stays
    property var made: ({ home: true })

    Layout.preferredWidth: Math.round(340 * Fonts.grow)
    Layout.minimumWidth: Layout.preferredWidth
    Layout.maximumWidth: Layout.preferredWidth
    // One height for all pages: a window that changes its size under a resting pointer would take the next click for a click somewhere else. On a PC with
    // few lines, each is a little higher
    Layout.preferredHeight: Math.min(Math.max(home.implicitHeight + 16, 316), status.room)
    Layout.minimumHeight: Layout.preferredHeight
    Layout.maximumHeight: Layout.preferredHeight
    focus: true

    function go(page: string): void {
        made[page] = true;
        madeChanged();
        board.page = page;
        look();
        settling.restart();
        board.forceActiveFocus();
    }
    function close(): void { status.expanded = false }
    // The line to a network's own page comes with the panel or a page, never under a pointer that is about to press the line below it
    property bool signIn: false
    function look(): void { signIn = status.net.needsSignIn }
    function settings(module: string): void {
        Settings.KCMLauncher.openSystemSettings(module);
        close();
    }

    // the arrow keys go from line to line, Escape goes back and then closes
    function step(forward: bool): void {
        const from = Window.activeFocusItem ?? board, next = from.nextItemInFocusChain(forward);
        if (next && next !== from) {
            next.forceActiveFocus(forward ? Qt.TabFocusReason : Qt.BacktabFocusReason);
        }
    }
    // what has the keyboard's mark is in sight
    readonly property Item marked: Window.activeFocusItem
    onMarkedChanged: reveal(marked)
    function reveal(item: Item): void {
        for (let view = item?.parent; view && view !== board; view = view.parent) {
            if (view instanceof Flickable) {
                const top = item.mapToItem(view.contentItem, 0, 0).y, bottom = top + item.height;
                view.contentY = Math.max(0, Math.min(top, Math.max(view.contentY, bottom - view.height)));
                return;
            }
        }
    }
    Keys.onDownPressed: step(true)
    Keys.onUpPressed: step(false)
    Keys.onEscapePressed: page !== "home" ? go("home") : status.opened ? close() : undefined

    Connections {
        target: board.status
        function onExpandedChanged() {
            if (board.status.expanded) {
                board.look();
                board.forceActiveFocus();
            } else {
                board.status.typing = false;
                afterwards.restart();
            }
        }
    }
    Timer { id: settling; interval: 300 }
    Timer { id: afterwards; interval: Kirigami.Units.longDuration + 50; onTriggered: if (!board.status.expanded) { board.page = "home" } }

    Item {
        anchors { fill: parent; margins: 8 }
        clip: true

        // ---- the first page -------------------------------------------------------------------------------------------------------------------

        Page {
            here: board.page === "home"
            fromSide: -24

            // on a low screen, or one with a large scale, not all of it fits
            Flickable {
                id: first
                anchors.fill: parent
                clip: true
                boundsBehavior: Flickable.StopAtBounds
                contentHeight: home.height
                interactive: contentHeight > height

                ColumnLayout {
                    id: home
                    width: first.width - (first.interactive ? 10 : 0)
                    height: Math.max(implicitHeight, first.height)
                    spacing: 2

                    RowLayout {
                        spacing: 0
                        Slide {
                            Layout.fillWidth: true
                            enabled: board.status.sound.sink !== null
                            iconName: board.status.sound.icon
                            name: i18nd("plasma_applet_org.kde.plasma.volume", "Audio Volume")
                            iconText: board.status.sound.muted ? i18ndc("plasma_applet_org.kde.plasma.volume", "@action:button", "Unmute") : i18ndc("plasma_applet_org.kde.plasma.volume", "@action:button", "Mute")
                            iconPressable: true
                            source: board.status.sound.volume
                            to: board.status.sound.most
                            faded: board.status.sound.muted
                            onMoved: value => board.status.sound.set(board.status.sound.sink, value)
                            onReleased: board.status.sound.play(board.status.sound.sink)
                            onIconPressed: board.status.sound.sink.muted = !board.status.sound.sink.muted
                        }
                        Push {
                            text: board.words.sound
                            iconName: Application.layoutDirection === Qt.RightToLeft ? "go-previous-symbolic" : "go-next-symbolic"
                            iconSize: 16
                            implicitWidth: 32
                            onClicked: board.go("sound")
                        }
                    }
                    Repeater {
                        id: screens
                        model: board.status.screens.isBrightnessAvailable ? board.status.screens.displays : null
                        delegate: Slide {
                            required property string label
                            required property string displayName
                            required property int brightness
                            required property int maxBrightness
                            Layout.fillWidth: true
                            Layout.rightMargin: 32
                            title: screens.count > 1 ? label : ""
                            iconName: "brightness-high-symbolic"
                            name: [Say.it(i18ndc("plasma_applet_org.kde.plasma.brightness", "Display brightness", "Brightness")), title].filter(t => t).join(", ")
                            source: maxBrightness > 0 ? 100 * brightness / maxBrightness : 100
                            onMoved: value => board.status.screens.set(displayName, maxBrightness, value)
                        }
                    }
                    Slide {
                        Layout.fillWidth: true
                        Layout.rightMargin: 32
                        visible: board.status.keys.isBrightnessAvailable
                        iconName: "input-keyboard-brightness"
                        name: Say.it(i18nd("plasma_applet_org.kde.plasma.brightness", "Keyboard Backlight"))
                        step: Math.max(5, 100 / Math.max(1, board.status.keys.brightnessMax))        // most keyboards have three levels
                        source: board.status.keys.brightnessMax > 0 ? 100 * board.status.keys.brightness / board.status.keys.brightnessMax : 0
                        onMoved: value => board.status.keys.brightness = Math.round(value / 100 * board.status.keys.brightnessMax)
                    }

                    Rectangle { Layout.fillWidth: true; Layout.margins: 6; Layout.leftMargin: 10; Layout.rightMargin: 10; implicitHeight: 1; color: Kirigami.Theme.textColor; opacity: 0.1 }

                    Line {
                        Layout.fillWidth: true
                        Layout.fillHeight: true
                        Layout.maximumHeight: 58
                        iconName: board.status.net.picture + "-symbolic"
                        text: board.status.net.name
                        value: board.status.net.sign.connecting ? board.words.connecting : board.status.net.value
                        leads: true
                        onClicked: board.go("network")
                    }
                    Line {
                        Layout.fillWidth: true
                        Layout.fillHeight: true
                        Layout.maximumHeight: 58
                        visible: board.signIn
                        iconName: "internet-web-browser"
                        text: i18nd("plasma_applet_org.kde.plasma.networkmanagement", "Open Network Login Page…")
                        onClicked: { Qt.openUrlExternally(board.status.net.status.networkCheckUrl); board.close() }
                    }
                    Line {
                        Layout.fillWidth: true
                        Layout.fillHeight: true
                        Layout.maximumHeight: 58
                        readonly property var devices: BluezQt.Manager.connectedDevices
                        // without an adapter there is nothing to show; one that is switched off by the keyboard reports none, but is known as blocked
                        visible: BluezQt.Manager.adapters.length > 0 || BluezQt.Manager.bluetoothBlocked
                        iconName: !BluezQt.Manager.bluetoothOperational ? "network-bluetooth-inactive-symbolic" : devices.length > 0 ? "network-bluetooth-activated-symbolic" : "network-bluetooth-symbolic"
                        text: i18nd("plasma_applet_org.kde.plasma.bluetooth", "Bluetooth")
                        value: !BluezQt.Manager.bluetoothOperational ? board.words.off : devices.length === 1 ? devices[0].name : devices.length > 1 ? i18ndcp("plasma_applet_org.kde.plasma.bluetooth", "Number of connected devices", "%1 connected device", "%1 connected devices", devices.length) : ""
                        leads: true
                        onClicked: board.go("bluetooth")
                    }
                    Line {
                        Layout.fillWidth: true
                        Layout.fillHeight: true
                        Layout.maximumHeight: 58
                        readonly property var battery: board.status.battery
                        iconName: battery.hasInternalBatteries ? battery.icon + "-symbolic" : "battery-profile-performance-symbolic"
                        text: board.powerName
                        value: battery.hasInternalBatteries ? battery.percent + "%" : board.status.awake.isManuallyInhibited ? board.words.stayAwake : board.modeName(board.status.modes.activeProfile)
                        leads: true
                        onClicked: board.go("power")
                    }
                    Line {
                        Layout.fillWidth: true
                        Layout.fillHeight: true
                        Layout.maximumHeight: 58
                        iconName: board.status.quiet.on ? "notifications-disabled-symbolic" : "notifications-symbolic"
                        text: board.words.quiet ?? i18nd("plasma_applet_org.kde.plasma.notifications", "Do not disturb")
                        about: board.status.quiet.who
                        switches: true
                        on: board.status.quiet.on
                        onClicked: board.status.quiet.set(!on)
                    }
                    Line {
                        Layout.fillWidth: true
                        Layout.fillHeight: true
                        Layout.maximumHeight: 58
                        iconName: "weather-clear-night-symbolic"
                        text: Say.it(i18ndc("plasma_applet_org.kde.plasma.brightness", "@action:button", "Dark Mode"))
                        switches: true
                        on: board.status.shade.shown
                        onClicked: board.status.shade.turn()
                    }
                }
            }
            Bar { view: first }
        }

        component Sheet: Loader {
            id: sheet
            required property string name
            width: parent.width
            height: parent.height
            active: board.made[name] === true
            asynchronous: false
        }

        Sheet { name: "sound"; sourceComponent: SoundPage { panel: board } }
        Sheet { name: "network"; sourceComponent: NetworkPage { panel: board } }
        Sheet { name: "bluetooth"; sourceComponent: BluetoothPage { panel: board } }
        Sheet { name: "power"; sourceComponent: PowerPage { panel: board } }

        // the second press of a double click on a line is not meant for the page that came
        MouseArea { anchors.fill: parent; visible: settling.running; acceptedButtons: Qt.AllButtons }
    }

    readonly property string powerName: status.battery.hasInternalBatteries ? i18nd("plasma_engine_soliddevice", "Battery") : status.modes.isPowerProfileDaemonInstalled ? words.powerMode : i18nd("plasma_applet_org.kde.plasma.battery", "Power Management")
    function modeName(profile: string): string {
        const domain = "plasma_applet_org.kde.plasma.battery";
        return profile === "power-saver" ? i18nd(domain, "Power Save") : profile === "performance" ? i18nd(domain, "Performance") : profile === "balanced" ? i18nd(domain, "Balanced") : "";
    }
}
