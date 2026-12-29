#!/usr/bin/python3
"""Which line drawing stands for which of KDE's icon names: python3 lines.py LUCIDE_ICONS BREEZE   writes lines.json   (needs skia-pathops)

The drawings are those of Lucide (https://lucide.dev, ISC license, see LICENSE.lucide): one hand and one weight for everything that is small, from the status
beside the clock to menus, toolbars and settings pages. lines.json keeps the used ones as outlines, so that icons.py needs neither a download nor this program.
Outlines, not strokes: GTK recolors an icon by filling it, and a stroke would become a blot. Strengths of a network and of a battery are put together here.

NAMES: a drawing, and the names it stands for. TYPES: a sign, its color, its small drawing, and the kinds of files that carry it. A name with "*" stands for
every name of Breeze that fits and stands nowhere else; the first line that fits wins.
"""
import json
import re
import sys
import xml.etree.ElementTree as ET
from fnmatch import fnmatchcase
from pathlib import Path

WEIGHT = 1.75          # on a grid of 24
DIM = .32              # what is there but not lit

NAMES = """
# sound, light, power
volume-x: audio-volume-muted player-volume-muted audio-volume-muted-blocked audio-volume-muted-blocking
volume: audio-volume-low
volume-1: audio-volume-medium
volume-2: audio-volume-high audio-volume-high-warning audio-volume-high-danger player-volume audio-volume audio-on audio-ready preferences-desktop-sound audio-volume-overamplified
mic: audio-input-microphone microphone mic-on mic-ready microphone-sensitivity-high microphone-sensitivity-medium microphone-sensitivity-low irc-voice
mic-off: microphone-sensitivity-muted mic-off
speaker: audio-speakers speaker hifi audio-card
headphones: audio-headphones headphones headphone portable
headset: audio-headset headset hands-free handset
sun: brightness-high video-display-brightness redshift-status-day high-brightness brightness-auto
sun-dim: brightness-low low-brightness
moon: redshift-status-on lighttable weather-clear-night preferences-desktop-display-nightcolor system-suspend system-suspend-hibernate system-suspend-uninhibited
sun-moon: redshift-status-off lighttable-toggle
keyboard: input-keyboard keyboard-layout input-keyboard-virtual input-keyboard-virtual-on input-keyboard-virtual-show preferences-desktop-keyboard keyboard fcitx-kbd input-keyboard-color input-keyboard-brightness input-keyboard-battery
corner-down-left: keyboard-enter
delete: backspace
keyboard-off: input-keyboard-virtual-off input-keyboard-virtual-hide
power: system-shutdown system-shutdown-update standard-connector
rotate-cw: system-reboot system-reboot-update view-refresh gtk-refresh reload osd-rotate-cw object-rotate-right transform-rotate start-over update-props dialog-transform redo-all
rotate-ccw: osd-rotate-ccw object-rotate-left osd-rotate-normal
hard-drive-download: system-hibernate system-save-session
log-out: system-log-out application-exit gtk-quit exit
user-round-arrow-left: system-switch-user
lock: system-lock-screen lock object-locked emblem-locked emblem-encrypted-locked changes-prevent document-encrypt secure-card channel-secure padlock emblem-readonly
lock-open: unlock object-unlocked emblem-encrypted-unlocked changes-allow document-decrypt channel-insecure lock-open
leaf: battery-profile-powersave
gauge: battery-profile-performance speedometer dashboard-show performance kt-speed-limits
scale: battery-profile-balanced license contrast-balance
battery-warning: battery-missing
plug: battery-ups ac-adapter plugged
zap: preferences-system-power-management flash boost quick quickwizard camera-flash utilities-energy-monitor
coffee: system-suspend-inhibited
clock: clock player-time preferences-system-time change-date view-history accept_time_event appointment-new document-open-recent folder-open-recent history
history: document-revert view-restore edit-reset restoration kt-restore-defaults

# networks and devices
ethernet-port: network-wired network-wired-activated network-card
unplug: network-wired-disconnected network-disconnect network-unavailable network-offline offline network-limited offline-settings
wifi-off: network-wireless-off network-wireless-disconnected
bluetooth: network-bluetooth network-wireless-bluetooth preferences-system-bluetooth bluetooth preferences-system-bluetooth-battery
bluetooth-connected: network-bluetooth-activated bluedevil-sendfile preferences-system-bluetooth-activated
bluetooth-off: network-bluetooth-inactive preferences-system-bluetooth-inactive
plane: network-flightmode-on flightmode-on
plane-takeoff: network-flightmode-off flightmode-off
radio-tower: network-wireless-hotspot network-modem
globe: globe internet-services applications-network web-browser-symbolic online preferences-system-network-proxy country locale view-web-browser-dom-tree im-yahoo
globe-lock: network-vpn
plug-zap: network-connect
network: preferences-system-network-remote connection structure preferences-system-network-sharing
server: network-server server-database repository
monitor: computer monitor video-display preferences-desktop-display preferences-desktop-display-randr osd-shutd-laptop org.kde.plasma.icontasks
laptop: computer-laptop osd-shutd-screen laptop
monitor-x: computer-fail
tv: video-television
smartphone: phone smartphone kdeconnect-tray phone-apple-iphone smartphoneconnected
smartphone-charging: phone-battery
tablet: tablet input-tablet
pen-tool: tool_pen createpath draw-bezier-curves draw-path preferences-desktop-tablet
mouse: input-mouse input-mouse-battery preferences-desktop-mouse input-mouse-click-middle
mouse-pointer-2: preferences-desktop-cursors pointer edit-select arrow select followmouse cursor-arrow
mouse-left: input-mouse-click-left
mouse-right: input-mouse-click-right
touchpad: input-touchpad-on preferences-desktop-touchpad input-touchpad
touchpad-off: input-touchpad-off
hand: hand transform-browse preferences-desktop-touchscreen input-touchscreen
gamepad-2: input-gaming preferences-desktop-gaming games-highscores input-gamepad
printer: printer cups printer-laser document-print preferences-devices-printer gtk-print
printer-x: printer-error printer-warning
scan: document-scan scanner
webcam: camera-web webcam
camera: camera-photo camera-on camera-ready photo ksnapshot
camera-off: camera-off
video: camera-video media-record-video
memory-stick: memory
circuit-board: hwinfo
cpu: video-card-inactive cpu preferences-system-linux view-process-system video-card preferences-devices-cpu
hard-drive: drive drive-harddisk drive-harddisk-root drive-harddisk-system drive-multidisk preferences-system-disks disk-quota
usb: drive-removable-media drive-removable-media-usb drive-removable-media-usb-pendrive device-notifier org.kde.plasma.devicenotifier preferences-desktop-peripherals media-mount
memory-stick: media-flash media-flash-memory-stick media-flash-sd-mmc media-flash-smart-media
save: media-floppy document-save gtk-floppy gtk-save
save-all: document-save-all
disc-3: drive-optical media-optical media-optical-audio media-optical-blu-ray media-optical-data media-optical-dvd media-optical-mixed-cd media-optical-recordable media-optical-video tools-media-optical-burn tools-media-optical-burn-image tools-media-optical-copy gtk-cdrom
radio: radio
fingerprint: fingerprint preferences-desktop-fingerprint fingerprint-gui
cable: preferences-desktop-thunderbolt port

# messages, states
bell: notification-inactive notifications preferences-desktop-notification preferences-desktop-notification-bell notification-empty bell-window-system
bell-dot: notification-active notification-progress-active notification-progress-inactive
bell-off: notifications-disabled notification-disabled kalarm-disabled kalarm-partdisabled
info: dialog-information data-information emblem-information help-about info documentinfo showinfo hint help-hint gtk-dialog-info kde ktip
triangle-alert: dialog-warning data-warning emblem-warning emblem-important mail-mark-important security-medium disk-quota-critical disk-quota-high network-error
circle-x: dialog-error data-error emblem-error error errornext exception
ban: action-unavailable emblem-unavailable empty
circle-help: dialog-question question help-contextual help-whatsthis help-browser-symbolic gtk-help
circle-check: dialog-positive data-success emblem-success task-complete vcs-normal answer approved
check: dialog-ok dialog-ok-apply checkmark gtk-apply gtk-ok gtk-yes checkbox itemize-check emblem-default emblem-checked
x: dialog-cancel dialog-close window-close gtk-cancel gtk-close gtk-no tab-close view-close view-left-close view-right-close document-close edit-none delete-item edit-clear-locationbar edit-clear-locationbar-ltr gtk-clear mobile-close-app emblem-remove-tag edit-clear-locationbar-rtl
octagon-x: process-stop gtk-stop project-stop
shield-check: security-high preferences-security
shield-alert: security-low
circle: user-offline notification draw-ellipse
key-round: dialog-password preferences-desktop-user-password password-copy database-change-key preferences-desktop-cryptography password-generate
eye: password-show-on view-visible visibility view-preview document-preview preview dialog-icon-preview viewimage gtk-preview kaccess document-print-preview document-preview-archive
eye-off: password-show-off view-hidden view-private hint-hidden hide_table_column hide_table_row
download: download install software-updates-updates software-updates-additional kpackagekit-updates vcs-pull update-high update-low update-medium
cloud-download: system-upgrade software-updates-release vcs-update-required
shield-plus: software-updates-security software-updates-important kpackagekit-security kpackagekit-important
badge-check: update-none software-updates-inactive kpackagekit-inactive installed package-installed-updated
upload: upload-media document-send document-share share vcs-push emblem-shared gtk-share document-send-rtl
cloud-upload: cloud-upload
cloud: preferences-online-accounts atmosphere
loader: process-working task-process-0 task-process-1 task-process-2 task-process-3 task-process-4 preferences-desktop-launch-feedback
circle-pause: emblem-pause

# arrows and places
arrow-left: go-previous-view draw-arrow-back go-previous-view-page arrow-left-long
arrow-right: go-next-view draw-arrow-forward go-next-view-page draw-arrow go-jump go-jump-locationbar
arrow-up: draw-arrow-up
arrow-down: draw-arrow-down
chevron-left: arrow-left go-previous
chevron-right: arrow-right go-next
chevron-up: arrow-up go-up collapse
chevron-down: arrow-down go-down expand draw-triangle4-symbolic
chevrons-left: arrow-left-double go-first sidebar-collapse-left
chevrons-right: arrow-right-double go-last sidebar-collapse-right
chevrons-up: arrow-up-double
chevrons-down: arrow-down-double
arrow-up-to-line: go-top go-first-view go-first-view-page
arrow-down-to-line: go-bottom go-last-view go-last-view-page
house: go-home home
search: search edit-find system-search go-up-search go-down-search preferences-desktop-search plasma-search krunner folder-saved-search filter-search find-location preferences-desktop-baloo baloo
replace: edit-find-replace document-replace
menu: application-menu show-menu open-menu menu_new preferences-desktop-menu-edit format-justify-fill
ellipsis: view-more view-more-horizontal overflow-menu
ellipsis-vertical: overflow-menu-left overflow-menu-right view-more-vertical
grip-vertical: handle-sort handle-move
move: transform-move edit-move preferences-system-windows-move
external-link: external-link open-link window-new window-duplicate document-open-remote preferences-desktop-default-applications
compass: compass preferences-desktop-navigation places
map-pin: mark-location city postalcode map-gnomonic
map: map-globe map-flat map-mercator
navigation: gps
star: favorite favorites starred emblem-favorite rating bookmark-new-list get-hot-new-stuff new
star-half: rating-half
bookmark: bookmarks bookmark-new bookmarks-organize bookmark-toolbar bookmark-add bookmark-add-folder
bookmark-minus: bookmark-remove
heart: love like donate help-donate kt-donate
flag: flag flag-blue flag-green flag-red flag-yellow milestone
tag: tag label category
tags: tag-new tag-symbolic-multiple
pin: window-pin pin window-keep-above emblem-pinned
pin-off: window-unpin unpin

# editing
copy: edit-copy edit-duplicate edit-copy-path tab-duplicate layer-duplicate document-multiple multiple gtk-copy osd-duplicate entry-clone
clipboard: klipper org.kde.plasma.clipboard edit-paste-list
clipboard-paste: edit-paste gtk-paste
scissors: edit-cut gtk-cut
trash-2: edit-delete uninstall entry-delete-app delete layer-delete entry-delete trash-empty edit-delete-shred gtk-delete edit-clear-all
pencil: document-edit edit edit-rename entry-edit edit-entry gtk-edit open-for-editing draw-freehand view-pim-journal document-sign story-editor modified
undo-2: edit-undo gtk-undo
redo-2: edit-redo gtk-redo
plus: list-add add gtk-add emblem-added value-increase spinbox-increase zoom-in-value entry-new contact-new-item vcs-added
minus: list-remove remove edit-delete-remove value-decrease spinbox-decrease emblem-remove vcs-removed insert-horizontal-rule draw-line
file-plus: document-new new-file gtk-new document-new-from-template
folder-plus: folder-new folder-add
folder-open: document-open document-open-folder project-open archive-extract gtk-open fileopen folder-stash
file-pen: document-save-as document-save-as-template
file-input: document-import archive-insert archive-insert-directory import
file-output: document-export document-export-table export
file-text: document-properties gtk-properties dialog-object-properties viewlog documentation template description
send: mail-send mail-sent message-new-send document-send-mail send_signal-symbolic
link: insert-link edit-link link emblem-symbolic-link relationship association relation
unlink: remove-link edit-link-break
image: insert-image edit-image viewimage-photo view-preview-image preferences-desktop-wallpaper show-background
images: media-album-cover image-stack
type: draw-text insert-text insert-text-frame preferences-desktop-font edittext font text font-face edit-select-text label-text editor font-select-symbolic
paintbrush: draw-brush paint preferences-desktop-plasma-theme preferences-desktop-theme-applications preferences-desktop-theme draw-calligraphic
palette: preferences-desktop-color preferences-desktop-theme-global color-management color-profile colormanagement preferences-color applications-graphics
pipette: color-picker color-picker-white color-picker-black
paint-bucket: color-fill fill-color format-fill-color
eraser: draw-eraser
ratio: zoom-original
delete: edit-clear
brush-cleaning: edit-clear-history
highlighter: draw-highlight
square: draw-rectangle shapes media-playback-stop media-playback-stopped
circle-dot: media-record
triangle: draw-triangle
bold: format-text-bold gtk-bold strong
italic: format-text-italic emph
underline: format-text-underline
strikethrough: format-text-strikethrough
subscript: format-text-subscript
superscript: format-text-superscript
align-left: format-justify-left
align-center: format-justify-center
align-right: format-justify-right
list: view-list-details format-list-unordered view-list-text itemize list view-process-all
list-ordered: format-list-ordered enumerate view-list-ordered
list-tree: view-list-tree view-sidetree
list-checks: view-calendar-tasks view-pim-tasks view-task preferences-smart-status korg-todo
indent-increase: format-indent-more
indent-decrease: format-indent-less
wrap-text: text-wrap newline
spell-check: tools-check-spelling autocorrection
sigma: formula applications-education-mathematics sqrt applications-science texcompiler
baseline: format-stroke-color
a-arrow-up: format-font-size-more
a-arrow-down: format-font-size-less
a-large-small: format-text-capitalize format-text-uppercase format-text-lowercase
code: code-context format-text-code applications-development code-block code-class code-function code-typedef code-variable class enum quickopen-class
bug: tools-report-bug debug-run debug-run-cursor
languages: languages language preferences-desktop-locale set-language applications-education-language fcitx translate
calendar: view-calendar view-pim-calendar office-calendar calendar
calendar-days: view-calendar-day view-calendar-week view-calendar-upcoming-days go-jump-today
rows-3: object-rows resizerow
columns-3: view-file-columns resizecol
table: table view-form-table
percent: percent format-number-percent

# windows and views
layout-grid: view-list-icons view-grid applications-all org.kde.plasma.kickerdash org.kde.plasma.kicker view-app-grid view-group
grid-3x3: show-grid pixelate
sliders-horizontal: configure settings-configure preferences-other gtk-preferences configure-toolbars preferences applications-system adjustlevels preferences-desktop
settings: systemsettings-symbolic preferences-system-symbolic gtk-execute applications-utilities tools applications-accessories
keyboard-music: configure-shortcuts preferences-desktop-keyboard-shortcut
wand-sparkles: tools-wizard preferences-desktop-effects preferences-desktop-animations preferences-system-windows-effect-* kdenlive-custom-effect
panel-left: sidebar-show view-sidetree-left view-left-new sidebar-expand-left
panel-right: view-right-new sidebar-expand-right
panel-bottom: kt-show-statusbar preferences-desktop-plasma containment
square-split-horizontal: view-split-left-right split view-dual
square-split-vertical: view-split-top-bottom
maximize: view-fullscreen window-maximize-full
minimize: view-restore-fullscreen
app-window: window preferences-system-windows preferences-system-windows-behavior preferences-system-windows-actions window-list preferences-desktop-theme-windowdecorations tab-new view-window window-restore-symbolic-app kwin
layers: virtual-desktops preferences-desktop-virtual layer-new preferences-system-tabbox preferences-tabs swap-panels window-shade activities preferences-desktop-activities layer
zoom-in: zoom-in zoom zoom-in-map magnifier
zoom-out: zoom-out zoom-out-map
scan-search: zoom-fit-best zoom-fit-page zoom-select-fit zoom-select view-zoom
move-horizontal: zoom-fit-width panel-fit-width resize-width
move-vertical: zoom-fit-height panel-fit-height resize-height
crop: transform-crop trim-margins
scaling: transform-scale
flip-horizontal-2: object-flip-horizontal
flip-vertical-2: object-flip-vertical osd-rotate-flip
funnel: view-filter filter preferences-desktop-filter
arrow-up-down: view-sort
arrow-down-a-z: view-sort-ascending sort-name
arrow-down-z-a: view-sort-descending
square-terminal: utilities-terminal-symbolic system-run dialog-scripts run-build scriptnew-symbolic
book-open: view-readermode view-pages-facing help-contents accessories-dictionary documentation-book
presentation: view-presentation
swatch-book: preferences-desktop-icons preferences-desktop-emoticons-theme
qr-code: view-barcode-qr view-barcode
puzzle: plugins preferences-plugin component subsystem widget-alternatives plasma org.kde.plasma.systemtray preferences-system-session-services services preferences-system-services
app-window-mac: preferences-system-splash
log-in: preferences-system-login
accessibility: preferences-desktop-accessibility
message-square-text: preferences-desktop-text-to-speech text-speak
megaphone: preferences-desktop-feedback
file-cog: preferences-desktop-filetype-association
scroll: preferences-scroll
smile: smiley face-smile preferences-desktop-emoticons-symbolic fcitx-emoji ime-emoji

# play and music
play: media-playback-start media-playback-playing chronometer-start debug-step-over start
pause: media-playback-pause media-playback-paused chronometer-pause
skip-forward: media-skip-forward
skip-back: media-skip-backward
fast-forward: media-seek-forward
rewind: media-seek-backward
repeat: media-playlist-repeat repeat
repeat-1: media-playlist-repeat-song
shuffle: media-playlist-shuffle shuffle randomize
list-music: media-playlist-append view-media-playlist
music: applications-multimedia preferences-desktop-multimedia emblem-music view-media-track
circle-play: mediacontrol media-media
arrow-up-from-line: media-eject
timer: chronometer player-time-left
film: folder-video-play
chart-line: office-chart-line
chart-pie: office-chart-pie
circle-stop: chronometer-reset

# people and messages
user: user-identity user im-user user-properties preferences-desktop-user system-user-prompt actor user-available user-online identity view-process-own
user-plus: list-add-user contact-new address-book-new
users: system-users preferences-system-users group system-user-list user-others view-process-users
user-x: user-busy user-away user-away-extended user-invisible
mail: mail-unread mail-unread-new mail-message-new mail-mark-unread internet-mail
mail-open: mail-read mail-mark-read
reply: mail-reply-sender mail-replied inline-reply
reply-all: mail-reply-all
forward: mail-forward
paperclip: mail-attachment
message-circle: message-new view-conversation-balloon edit-comment im-irc im-jabber im-matrix im-mastodon
phone: call-start
phone-off: call-stop
briefcase: applications-office folder-documents-business
package: package package-available package-installed-outdated newer outdated
layers-plus: tab-detach
git-branch: vcs-branch branch
git-commit-horizontal: vcs-commit
git-merge: vcs-merge merge
file-diff: vcs-diff vcs-locally-modified vcs-locally-modified-unstaged kdiff3 kompare
wallet: wallet-open wallet-closed preferences-desktop-wallet
file-lock: application-pgp-signature-line document-encrypted-lock
snowflake: weather-snow weather-snow-day weather-snow-scattered weather-snow-scattered-day weather-snow-scattered-night weather-snow-night weather-snow-storm-day weather-snow-storm-night weather-snow-storm
sun-medium: weather-clear weather-clear-wind
cloud-sun: weather-few-clouds weather-few-clouds-wind weather-clouds weather-clouds-wind
cloud-moon: weather-few-clouds-night weather-few-clouds-wind-night weather-clouds-night weather-clouds-wind-night weather-clear-wind-night
cloudy: weather-overcast weather-overcast-wind weather-many-clouds weather-many-clouds-wind
cloud-fog: weather-fog weather-mist
cloud-rain: weather-showers weather-showers-day weather-showers-night weather-freezing-rain weather-freezing-rain-day weather-freezing-rain-night
cloud-drizzle: weather-showers-scattered weather-showers-scattered-day weather-showers-scattered-night weather-freezing-scattered-rain weather-freezing-scattered-rain-day weather-freezing-scattered-rain-night
cloud-hail: weather-hail weather-snow-rain
cloud-lightning: weather-storm weather-storm-day weather-storm-night weather-showers-scattered-storm weather-showers-scattered-storm-day weather-showers-scattered-storm-night weather-freezing-storm weather-freezing-storm-day weather-freezing-storm-night weather-freezing-scattered-rain-storm weather-freezing-scattered-rain-storm-day weather-freezing-scattered-rain-storm-night

# the rest that the programs of the base ask for
minus: window-minimize
arrow-down-from-line: window-keep-below
layers-2: object group-objects
text-select: edit-select-all edit-select-invert edit-select-none selection selection-end region
circle-dashed: rating-unrated non-starred contrast
folder-sync: folder-sync dirsync view-refresh-folder
archive: archive-remove backup document-archive
file-archive: utilities-file-archiver
keyboard: dialog-input-devices input-combo-on
arrow-big-up-dash: input-caps-on keyboard-caps-enabled keyboard-caps-locked
arrow-big-up: keyboard-caps-disabled
hash: input-num-on draw-number
message-square: dialog-messages note output_win
star-off: unrequired
align-start-vertical: align-horizontal-left
align-center-vertical: align-horizontal-center
align-end-vertical: align-horizontal-right
align-start-horizontal: align-vertical-top
align-center-horizontal: align-vertical-center
align-end-horizontal: align-vertical-bottom
align-horizontal-distribute-center: distribute-horizontal distribute-horizontal-margin distribute-horizontal-x
align-vertical-distribute-center: distribute-vertical-y
anchor: anchor
rss: feed-subscribe akregator
timer: ktimer kteatime new-command-alarm
ruler: kruler measure guides show-guides
vault: plasmavault
type: kfontview preferences-desktop-font-installer font-enable
type-outline: font-disable
swatch-book: kcolorchooser gtkconfig kde-gtk-config
app-window: wayland xorg plasmashell plasmagik interface
sliders-vertical: kmix
square-pen: kmenuedit
user: kuser
bug: apport edit-bomb
git-fork: vcs-stash vcs-stash-pop fork junction
triangle-alert: vcs-conflicting
circle-check-big: emblem-mounted
circle-minus: emblem-unmounted
cog: emblem-system run-build-clean ksmserver
graduation-cap: applications-education
box: applications-other item artifact
image-off: image-missing
languages: character-set symbols accessories-character-map symboleditor
blend: gradient edit-opacity blur smooth
share-2: social
magnet: snap
files: view-pages-overview quickopen
file: view-pages-single
arrow-left-right: document-swap exchange-positions
circle-x: tab-close-other
scan-face: edit-image-face-detect
globe: preferences-web-browser-shortcuts plasma-browser-integration
battery-full: battery
folder: org.kde.plasma.folder system-file-manager-symbolic
wifi: network-wireless network-wireless-on network-wireless-available org.kde.plasma.networkmanagement preferences-system-network-wifi network-wireless-acquiring preferences-system-network
laugh: face-laughing face-smile-big
terminal: debug-step-into debug-step-out
clock-alert: appointment-missed-symbolic
text-cursor-input: auto-type tool-text
crosshair: crosshairs
database-zap: database-index-symbolic
between-horizontal-start: edit-table-insert-row-under
ungroup: gnumeric-ungroup
folder-up: go-parent-folder
contrast: image-invert-symbolic
activity: ksysguardd
square-user: tag-people
thermometer: temperature-normal
layout-list: view-choose

# what the Store calls by names of its own, and what Adwaita's icons have and Breeze's have not
star: star-outline-rounded
compass: explore
library: library
sliders-horizontal: sliders-horizontal
bookmark: bookmark-outline
bookmark-check: bookmark-filled
heart: heart-filled heart-outline-thick
badge-check: verified-checkmark
check: check-plain
circle-check-big: app-installed
shield-check: app-safety-ok
shield-question-mark: app-safety-unknown
shield-alert: app-safety-unsafe
triangle-alert: permissions-warning
circle-x: cross-large-circle-filled
info: info-outline
circle-question-mark: help-faq
wifi-off: connected-squares-x network-wireless-disabled
code: code
code-xml: auditable-code
lock: proprietary-code
users: community
user: person
contact: contacts
puzzle: puzzle-piece application-x-addon
archive: shoe-box
flask-conical: test
languages: translations
list: view-list-bullet
chart-line: graph2
thumbs-up: thumbs-up-outline
hand-heart: hand-openyay
ghost: ghost
monitor-x: sad-computer
monitor: device-support-desktop
monitor-smartphone: device-support-adaptive
monitor-check: device-supported
pointer: device-support-touch
earth: earth
map-pin: location-services-active
map-pin-off: location-services-disabled
camera-off: camera-disabled
app-window: permissions-legacy-windowing-system
box: permissions-sandboxed
screen-share: permissions-screen-contents
usb: permissions-system-devices
mic: permissions-microphone audio-chat
mic-off: audio-chat-none
message-circle: messaging
message-circle-off: messaging-none
message-square-warning: strong-language
message-square-off: strong-language-none
eye: nudity
eye-off: nudity-none
swords: violence
skull: human-remains
wine: alcohol-use
wine-off: alcohol-use-none
pill: drug-use
cigarette: smoking
cigarette-off: smoking-none
dices: gambling
megaphone: advertising
megaphone-off: advertising-none
banknote: money
banknote-x: money-none
at-sign: social-info
gamepad-2: gamepad
film: video-reel2
video: meeting
book-open: open-book
paintbrush: paintbrush
zoom-in: zoom-plus
zoom-out: zoom-minus
external-link: adw-external-link
pencil: adw-entry-edit
check: adw-entry-apply
send: adw-mail-send
"""

TYPES = """
image #0e8f9b file-image: image-* x-office-drawing application-x-krita application-illustrator application-x-wmf libreoffice-drawing* libreoffice-oasis-drawing* application-vnd.oasis.opendocument.graphics application-vnd.oasis.opendocument.draw* application-vnd.oasis.opendocument.image application-vnd.sun.xml.draw* application-vnd.stardivision.draw application-x-tgif application-x-blender application-vnd.visio application-dicom application-x-kontour
film #7c4fd0 file-video-camera: video-* application-vnd.rn-realmedia application-x-flash-video application-x-kdenlive* application-x-mplayer2 application-x-shockwave-flash
music #d3405a file-music: audio-* application-ogg application-x-cda application-x-audacity* application-x-cue audiobook podcast x-media-podcast uri-* text-xmcd text-vnd.abc text-x-lilypond
archive #96692f file-archive: application-zip application-gzip application-x-tar application-x-*tar application-x-7z* application-x-rar application-vnd.rar application-x-ar* application-x-ace application-x-bzip* application-x-compress* application-x-cpio application-x-gzip application-x-lha application-x-lzop application-x-tarz application-x-tzo application-x-xz* application-x-zoo application-mac-binhex40 application-x-macbinary application-x-ms-wim application-vnd.squashfs application-x-sif application-x-it87 application-x-mimearchive
package #a8742c file-box: package-x-generic application-x-rpm application-x-source-rpm application-x-deb application-vnd.debian* application-vnd.flatpak* application-vnd.snap application-vnd.appimage application-x-iso9660-appimage application-*android* android-* application-x-jar application-x-java-archive application-x-xpinstall application-vnd.openofficeorg.extension libreoffice-extension virtualbox-ova virtualbox-ovf virtualbox-vbox-extpack application-x-pak apple-* application-vnd.apple*
disc-3 #5d6a7e file-digit: application-x-cd-image application-x-iso application-vnd.efi.iso application-x-raw-disk-image application-x-qemu-disk application-x-vdi-disk application-x-apple-diskimage application-x-k3b virtualbox-*
table #1d8a55 file-spreadsheet: x-office-spreadsheet text-csv *spreadsheet* *excel* *.calc* application-x-gnumeric application-x-quattropro application-x-siag application-wps-office.xl* application-x-kmymoney application-x-skg*
presentation #d0661c file-chart-pie: x-office-presentation *presentation* *powerpoint* *impress* application-wps-office.p*
book-open #c03d32 file-text: application-pdf viewpdf application-epub+zip application-x-fictionbook+xml application-x-zip-compressed-fb2 application-x-chm application-postscript application-x-gzpostscript viewps viewdvi application-x-*dvi image-vnd.djvu
square-function #7247b8 file-digit: *formula* *math*
database #2a7fa8 file-digit: *database* *sql* application-vnd.ms-access application-x-kexi*
key-round #5058c4 file-key: application-pgp* application-certificate application-pk* application-x-pkcs* application-x-pem-key application-x-x509* application-vnd.kde.kleopatra.keygroup encrypted application-x-openvpn-profile application-x-cisco-vpn-settings
type #3f4957 file-type: font-* fonts-package application-x-font-*
globe #1f74c9 file-code: text-html application-xhtml+xml viewhtml *web-template application-x-mswinurl application-atom+xml application-rss+xml text-x-opml* application-vnd.google-earth.kml+xml application-x-marble text-vnd.wap.wml
calendar #cf3f3f file-clock: text-calendar text-vcalendar x-office-calendar application-x-kplato
contact #2a86a0 file-user: x-office-address-book x-office-contact text-x-vcard text-directory text-x-ldif
mail #2f7ddb file-text: message* x-mail-distribution-list application-msoutlook application-vnd.stardivision.mail viewbib
app-window #4a5568 file-cog: application-x-ms-dos-executable application-x-msdownload application-vnd.microsoft.portable-executable application-x-dosexec application-x-ms-shortcut application-x-desktop
gamepad-2 #57637a file-play: application-x-*-rom application-vnd.nintendo* application-x-godot*
square-terminal #333b47 file-terminal: application-x-shellscript text-x-shellscript text-x-script application-x-executable* application-x-awk text-x-generic.svapplication-x-awk application-x-perl application-x-m4
cog #5d6a7e file-cog: application-x-sharedlib application-x-object application-x-core application-x-plasma application-x-theme application-octet-stream application-x-rdata x-kde-nsplugin-generated application-x-designer
code #2a62b8 file-code: application-json application-*xml application-javascript application-x-javascript application-sql application-toml application-x-php application-x-python-bytecode application-x-ruby application-x-java* application-x-gdscript application-x-gettext-translation application-xsd application-x-xliff application-relaxng text-xml text-css text-javascript text-csharp text-rust text-fortran text-dockerfile text-sgml text-rdf* text-x-adasrc text-x-c* text-x-java* text-x-python* text-x-go text-x-haskell text-x-kotlin text-x-lua text-x-makefile text-x-nim text-x-obj* text-x-pascal text-x-patch text-x-po text-x-qml text-x-r text-x-rust text-x-s* text-x-tcl text-x-fortran text-x-dtd text-x-xslfo text-x-rpm-spec text-x-hex text-x-gettext-translation text-vnd.trolltech.linguist text-vnd.kde.kcrash-report
file-text #2b6cd4 file-text: x-office-document *opendocument.text* *wordprocessing* *msword* *ms-word* libreoffice-*text* libreoffice-*master-document application-wps-office.do* application-rtf text-rtf *.writer* application-x-abiword application-x-kword application-x-applix-word application-x-mswrite application-vnd.wordperfect application-x-lyx application-vnd.scribus application-vnd.ms-publisher vnd.ms-publisher application-vnd.ms-infopath application-msonenote odf application-sxw application-vnd.typst text-vnd.typst
text #6b7686 file-text: text-* application-x-srt* application-x-subrip application-x-sami application-x-troff-man none
file-question-mark #6b7686 file-question-mark: *
"""

# what says that something is wrong or well keeps its color, for KDE and for GTK
COLORS = {"triangle-alert": "ColorScheme-NeutralText warning", "circle-x": "ColorScheme-NegativeText error", "shield-alert": "ColorScheme-NegativeText error", "circle-check": "ColorScheme-PositiveText success"}
TEXT = "ColorScheme-Text"


def table(known=frozenset()) -> dict[str, list[str]]:
    """Drawing -> names."""
    out, seen = {}, set()
    for line in NAMES.strip().splitlines():
        if line and not line.startswith("#"):
            drawing, _, names = line.partition(":")
            for name in names.split():
                assert name not in seen, f"{name} stands for two drawings"
                seen.add(name)
                out.setdefault(drawing, []).append(name)
    return out


def types(known) -> list[tuple[str, str, str, list[str]]]:
    """Sign, color, small drawing, names."""
    left, out = set(known), []
    for line in TYPES.strip().splitlines():
        head, _, wanted = line.partition(": ")
        names = {n for n in left if any(fnmatchcase(n, w) for w in wanted.split())}
        left -= names
        out.append((*head.split(), sorted(names)))
    return out


class Outlines:
    """Lucide's strokes as outlines, and the few drawings that are put together from them."""

    def __init__(self, lucide: Path):
        import pathops                                  # only here: the image build runs without it
        self.lucide, self.ops = lucide, pathops

    def shapes(self, name, weight=WEIGHT):
        """Each shape of the drawing as an outline of its own."""
        for e in ET.parse(self.lucide / f"{name}.svg").getroot():
            tag, a = e.tag.split("}")[1], e.attrib
            n = lambda k, d=0.: float(a.get(k, d))      # noqa: E731
            if tag == "path":
                d = a["d"]
            elif tag == "line":
                d = f"M{n('x1')} {n('y1')}L{n('x2')} {n('y2')}"
            elif tag in ("polyline", "polygon"):
                d = "M" + a["points"] + ("Z" if tag == "polygon" else "")
            elif tag in ("circle", "ellipse"):
                rx, ry = n("rx", n("r")), n("ry", n("r"))
                d = f"M{n('cx') - rx} {n('cy')}a{rx} {ry} 0 1 0 {2 * rx} 0a{rx} {ry} 0 1 0 {-2 * rx} 0Z"
            elif tag == "rect":
                r = min(n("rx", n("ry")), n("width") / 2, n("height") / 2)
                w, h = n("width") - 2 * r, n("height") - 2 * r
                arc = lambda x, y: f"a{r} {r} 0 0 1 {x} {y}" if r else ""      # noqa: E731
                d = f"M{n('x') + r} {n('y')}h{w}{arc(r, r)}v{h}{arc(-r, r)}h{-w}{arc(-r, -r)}v{-h}{arc(r, -r)}Z"
            else:
                raise ValueError(f"{name}: {tag}")
            path = self.path(d)
            path.stroke(weight, self.ops.LineCap.ROUND_CAP, self.ops.LineJoin.ROUND_JOIN, 4)
            yield path

    def path(self, d):
        from picosvg.svg_pathops import skia_path
        from picosvg.svg_types import SVGPath
        return skia_path(SVGPath(d=d).as_cmd_seq(), "nonzero")

    def one(self, paths):
        """All of them as one shape without overlaps, as text."""
        return self.text(self.joined(paths))

    def joined(self, paths, how="union", other=()):
        paths = list(paths)
        for p in (*paths, *other):
            p.convertConicsToQuads(.04)
        whole = self.ops.Path()
        getattr(self.ops, how)(paths, *[list(other)] * bool(other), whole.getPen())
        return whole

    def text(self, path):
        from picosvg.svg_pathops import svg_commands
        out = []
        for cmd, args in svg_commands(path):
            out.append(cmd + " ".join(f"{x:.2f}".rstrip("0").rstrip(".").replace("-0.", "-.").removeprefix("0") or "0" if f"{x:.2f}" not in ("-0.00",) else "0" for x in args))
        return "".join(out)

    def without(self, path, hole):
        return self.joined([path], "difference", [hole])

    def drawing(self, name):
        return [[COLORS.get(name, TEXT), 1, self.one(self.shapes(name))]]

    def moved(self, path, scale, x, y):
        return path.transform(scale, 0, 0, scale, x, y)

    def badge(self, kind):
        """A small lock or a mark that something is missing, bottom right, and the room around it."""
        if kind == "locked":
            body = self.path("M15.600 18.200h6.800c.6 0 1 .4 1 1v3.300c0 .6-.4 1-1 1h-6.800c-.6 0-1-.4-1-1v-3.300c0-.6.4-1 1-1z")
            bow = self.path("M16.900 18.200v-1.300a2.100 2.100 0 0 1 4.200 0v1.300")
            bow.stroke(1.3, self.ops.LineCap.BUTT_CAP, self.ops.LineJoin.ROUND_JOIN, 4)
            parts = [body, bow]
        else:
            parts = [self.path("M19 15.200v4.200"), self.path("M19 22.700v.01")]
            for p in parts:
                p.stroke(2, self.ops.LineCap.ROUND_CAP, self.ops.LineJoin.ROUND_JOIN, 4)
        room = []
        for p in parts:
            wide = self.ops.Path(p)
            wide.stroke(2.6, self.ops.LineCap.ROUND_CAP, self.ops.LineJoin.ROUND_JOIN, 4)
            room += [p, wide]
        return parts, self.joined(room)

    def wifi(self, lit, badge=None):
        """LIT of its four parts, from the dot upward."""
        arcs = sorted(self.shapes("wifi"), key=lambda p: -p.bounds[1])
        parts, hole = self.badge(badge) if badge else ([], None)
        if hole:
            arcs = [self.without(a, hole) for a in arcs]
        out = [[TEXT, 1, self.one([*arcs[:lit], *parts])]] if lit or parts else []
        return out + ([[TEXT, DIM, self.one(arcs[lit:])]] if lit < 4 else [])

    def battery(self, percent, charging):
        shell = list(self.shapes("battery"))
        wide = 11.4 * percent / 100
        fill = [self.path(f"M4.900 8.200h{max(wide - 1.4, .1):.3f}a.7.7 0 0 1 .7.7v6.200a.7.7 0 0 1-.7.7h-{max(wide - 1.4, .1):.3f}a.7.7 0 0 1-.7-.7v-6.200a.7.7 0 0 1 .7-.7z")] if percent else []
        color = TEXT if charging or percent > 10 else COLORS["circle-x"]
        if not charging:
            return [[TEXT, 1, self.one(shell)]] + ([[color, 1, self.one(fill)]] if fill else [])
        bolt = self.path("M11.300 5.200 6.600 12.700H9.700L8.700 18.800 13.400 11.300H10.300z")
        room = self.ops.Path(bolt)
        room.stroke(2.8, self.ops.LineCap.ROUND_CAP, self.ops.LineJoin.ROUND_JOIN, 4)
        hole = self.joined([bolt, room])
        return [[TEXT, 1, self.one([*(self.without(p, hole) for p in (*shell, *fill)), bolt])]]

    def crossed(self, name):
        """The drawing with a line through it, as Lucide has it for others."""
        slash = self.path("M2 2 22 22")
        slash.stroke(WEIGHT, self.ops.LineCap.ROUND_CAP, self.ops.LineJoin.ROUND_JOIN, 4)
        room = self.path("M2 2 22 22")
        room.stroke(WEIGHT + 3, self.ops.LineCap.BUTT_CAP, self.ops.LineJoin.ROUND_JOIN, 4)
        return [[TEXT, 1, self.one([*(self.without(p, room) for p in self.shapes(name)), slash])]]

    def states(self, known):
        """Name of a drawing -> its layers, and the names it stands for."""
        # the buttons of a window, as build/frame/frame.cpp draws them: Lucide's square is half as large again as its cross
        for name, d, names_ in (("one-window", ("M8.25 5.25h7.5a3 3 0 0 1 3 3v7.5a3 3 0 0 1-3 3h-7.5a3 3 0 0 1-3-3v-7.5a3 3 0 0 1 3-3z",), ["window-maximize"]),
                                ("two-windows", ("M8.25 8.25h4.5a3 3 0 0 1 3 3v4.5a3 3 0 0 1-3 3h-4.5a3 3 0 0 1-3-3v-4.5a3 3 0 0 1 3-3z", "M9.750 5.250h6a3 3 0 0 1 3 3v6"),
                                 ["window-restore", "window-unmaximize"])):
            parts = [self.path(x) for x in d]
            for p in parts:
                p.stroke(WEIGHT, self.ops.LineCap.ROUND_CAP, self.ops.LineJoin.ROUND_JOIN, 4)
            yield name, [[TEXT, 1, self.one(parts)]], names_
        for name, meant in (("pill", "drug-use"), ("dices", "gambling"), ("swords", "violence")):
            yield f"{name}-off", self.crossed(name), [f"{meant}-none"]
        lit = {0: 0, 20: 1, 25: 1, 40: 2, 50: 2, 60: 3, 75: 3, 80: 4, 100: 4}
        words = {0: "none", 1: "weak", 2: "ok", 3: "good", 4: "excellent"}
        for n in range(5):
            at = [p for p, x in lit.items() if x == n]
            yield f"wifi-{n}", self.wifi(n), [f"network-wireless-{p}" for p in at if p not in (25, 50, 75)] + [f"network-wireless-connected-{p or '00'}" for p in at] + [f"network-wireless-signal-{words[n]}"]
            for badge in ("locked", "limited"):
                yield f"wifi-{n}-{badge}", self.wifi(n, badge), [f"network-wireless-{p}-{badge}" for p in at if p not in (25, 50, 75)]
        for badge in ("locked", "limited"):
            parts, hole = self.badge(badge)
            yield f"wired-{badge}", [[TEXT, 1, self.one([*(self.without(p, hole) for p in self.shapes("ethernet-port")), *parts])]], [f"network-wired-activated-{badge}"]
        bars = sorted(self.shapes("signal"), key=lambda p: p.bounds[0])
        for n, percent in enumerate(range(0, 101, 20)):
            layers = [[TEXT, 1, self.one(bars[:n])]] * bool(n) + [[TEXT, DIM, self.one(bars[n:])]] * (n < 5)
            yield f"signal-{n}", layers, sorted(x for x in known if re.fullmatch(f"network-mobile-{percent}(-.*)?", x)) + ["network-mobile-on"] * (n == 5) + ["network-mobile-off", "network-mobile-available"] * (n == 0)
        also = {0: ["empty"], 10: ["caution"], 20: ["low"], 60: ["good"], 100: ["full"]}
        for percent in range(0, 101, 10):
            for c in ("", "-charging"):
                name = f"battery-{percent:03}{c}"
                yield name, self.battery(percent, bool(c)), [name, *(f"{name}-profile-{p}" for p in ("balanced", "performance", "powersave")), *(f"battery-{w}{c}" for w in also.get(percent, []))] + ["battery-full-charged"] * (name == "battery-100-charging")


def main(lucide: Path, breeze: Path) -> None:
    import icons
    known = {re.sub(r"(-symbolic|-rtl)+$", "", p.stem) for p in breeze.rglob("*.svg")}
    o, names = Outlines(lucide), table()
    states = [(d, layers, names_) for d, layers, names_ in o.states(known)]
    kinds = types({re.sub(r"(-symbolic|-rtl)+$", "", p.stem) for p in breeze.glob("mimetypes/*/*.svg")} - {"inode-directory"})
    wanted = {*names, *icons.FOLDERS_LINE.values(), *(x for sign, _, small, _ in kinds for x in (sign, small))}
    drawings = {d: o.drawing(d) for d in sorted(wanted)} | {d: layers for d, layers, _ in states}
    assert all(d for layers in drawings.values() for *_, d in layers)
    names |= {d: n for d, _, n in states}
    every = [n for v in names.values() for n in v] + [n for *_, v in kinds for n in v]
    assert len(every) == len(set(every)), sorted({n for n in every if every.count(n) > 1})
    lines = ",\n".join(f"  {json.dumps(d)}: {json.dumps(v, separators=(',', ':'))}" for d, v in drawings.items())
    text = f'{{"names": {json.dumps(names)},\n"types": {json.dumps(kinds)},\n"drawings": {{\n{lines}\n}}}}\n'
    (Path(__file__).parent / "lines.json").write_text(text)
    print(len(drawings), "drawings for", len(every), "names;", len(known - set(every) - icons.own_names()), "names of Breeze stand for nothing here")


if __name__ == "__main__":
    main(Path(sys.argv[1]), Path(sys.argv[2]))
