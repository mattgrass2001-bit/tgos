#!/usr/bin/python3
"""Draws the icon themes TGOS and TGOS-Dark: python3 icons.py OUT_DIR   (OUT_DIR is .../usr/share/icons; only Python's own library)

Programs that belong to the system get one tile: the same corner, the same light from above, one white sign on a 48 grid. Signs share four sizes:
round 26, square 24, wide 28x20, tall 22x28. Folders are one shape and files are one sheet, each with a sign on it. What is small is a line drawing in the
color of the text (lines.py). Every other icon comes from Breeze, and programs of other makers keep their own. The image build runs this program; the
two themes differ in what they inherit and in the color of a line where a program doesn't put in its own.
"""
import json
import math
import sys
from pathlib import Path

W = 'fill="none" stroke="#fff" stroke-linecap="round" stroke-linejoin="round"'

# name: color above, color below, sign
TILES = {
    "files": ("#6aa9f0", "#2766c4", '<path d="M10.500 16.300c0-1.700 1.200-2.900 2.900-2.900h6c.9 0 1.600.3 2.200 1l1.700 1.900h11.300c1.700 0 2.900 1.200 2.900 2.900v1.400h-27z" fill="#fff" fill-opacity=".62"/><path d="M10.500 21.600h27v10.200c0 1.700-1.200 2.900-2.900 2.900H13.400c-1.700 0-2.900-1.200-2.900-2.900z" fill="#fff"/>'),
    "browser": ("#4fb4ea", "#1767b0", f'<g {W} stroke-width="2.100"><circle cx="24" cy="24" r="12"/><ellipse cx="24" cy="24" rx="5.200" ry="12"/><path d="M12 24h24M13.800 18h20.400M13.800 30h20.400" stroke-width="1.800"/></g>'),
    "games": ("#7c8798", "#434c5a", '<path d="M17 15.500h14c4.200 0 6.500 2.700 7.200 6.900l1 6c.4 2.700-1.100 4.500-3.200 4.500-1.600 0-2.700-.9-3.600-2.200l-1.500-2.300H17.100l-1.500 2.300c-.9 1.300-2 2.200-3.600 2.200-2.100 0-3.600-1.800-3.200-4.500l1-6c.7-4.200 3-6.900 7.200-6.900z" fill="#fff"/><path d="M17.200 19v5.400M14.500 21.700h5.400" stroke="#4a5362" stroke-width="1.900" stroke-linecap="round"/><circle cx="29.600" cy="23.200" r="1.450" fill="#4a5362"/><circle cx="33" cy="20.200" r="1.450" fill="#4a5362"/>'),
    "store": ("#35a9bb", "#136680", f'<path d="M15.200 18.500h17.600c1.200 0 2.100.9 2.200 2.100l.9 11.900c.1 1.700-1.100 3-2.800 3H14.900c-1.700 0-2.900-1.300-2.800-3l.9-11.900c.1-1.200 1-2.100 2.200-2.100z" fill="#fff"/><path d="M18.800 18v-1.300a5.200 5.200 0 0 1 10.400 0V18" {W} stroke-width="2.300"/><path d="M18.800 23.200a5.200 5.200 0 0 0 10.400 0" fill="none" stroke="#1b7a92" stroke-width="2.300" stroke-linecap="round"/>'),
    "settings": ("#8f99a9", "#555e6d", f'<g {W} stroke-width="2.300"><path d="M12 16.500h13.700M33 16.500h3M12 24h3M22.300 24H36M12 31.500h11.700M31 31.500h5"/><circle cx="29.300" cy="16.500" r="3.500"/><circle cx="18.600" cy="24" r="3.500"/><circle cx="27.300" cy="31.500" r="3.500"/></g>'),
    "terminal": ("#3d434d", "#15181d", f'<path d="M13.500 17l6.200 6-6.200 6M23.500 31h11" {W} stroke-width="2.700"/>'),
    "monitor": ("#3d434d", "#15181d", '<path d="M10 25h5.800l3.500-9 6 17 3.900-10.500 1.900 2.500H38" fill="none" stroke="#4cc38a" stroke-width="2.500" stroke-linecap="round" stroke-linejoin="round"/>'),
    "music": ("#f26d64", "#c42c3a", f'<path d="M19.500 31.200V16.600l13-2.800v14.400" {W} stroke-width="2.500"/><path d="M19.500 20.200l13-2.800" {W} stroke-width="2.500"/><ellipse cx="16.400" cy="31.500" rx="3.700" ry="3" fill="#fff"/><ellipse cx="29.400" cy="28.500" rx="3.700" ry="3" fill="#fff"/>'),
    "video": ("#a06be0", "#6233b0", '<path d="M18.500 15.200c0-1.500 1.600-2.400 2.900-1.600l13 8.500c1.200.8 1.200 2.500 0 3.300l-13 8.500c-1.300.9-2.900 0-2.900-1.500z" fill="#fff"/>'),
    "photos": ("#f7b347", "#db731c", '<path d="M10.800 34.500c-1 0-1.500-1.100-.9-1.900l8.300-10.800c.6-.8 1.800-.8 2.400 0l4.900 6.600 2.500-3.200c.6-.8 1.800-.8 2.400 0l7.300 7.500c.7.700.2 1.800-.8 1.800z" fill="#fff"/><circle cx="31" cy="17.300" r="3.400" fill="#fff"/>'),
    "document": ("#ee7566", "#bf3b32", '<path d="M16.500 10.500h10.300L35 18.700v15.800c0 1.700-1.300 3-3 3H16.500c-1.700 0-3-1.300-3-3v-21c0-1.700 1.300-3 3-3z" fill="#fff"/><path d="M26.800 10.500L35 18.700h-6.200c-1.100 0-2-.9-2-2z" fill="#e9b0a9"/><path d="M18.500 24h11M18.500 29.500h11" stroke="#cf5248" stroke-width="2" stroke-linecap="round"/>'),
    "notes": ("#3fbda0", "#15795f", f'<path d="M13 16.500h22M13 24h22M13 31.500h13.500" {W} stroke-width="2.700"/>'),
    "code": ("#3d7fd0", "#1c3f86", f'<path d="M19 15.500l-8 8.500 8 8.500M29 15.500l8 8.500-8 8.500" {W} stroke-width="2.700"/>'),
    "capture": ("#66738a", "#363f4e", f'<path d="M12 18.500V15a3 3 0 0 1 3-3h3.500M29.500 12H33a3 3 0 0 1 3 3v3.500M36 29.500V33a3 3 0 0 1-3 3h-3.500M18.500 36H15a3 3 0 0 1-3-3v-3.500" {W} stroke-width="2.500"/><circle cx="24" cy="24" r="5.200" fill="#fff"/>'),
    "calculator": ("#f19a4b", "#cf5a18", f'<path d="M12.500 18h8M16.500 14v8M27.500 18h8M13.500 28.700l6 6M19.500 28.700l-6 6M27.500 29.700h8M27.500 33.900h8" {W} stroke-width="2.600"/>'),
    "archive": ("#c79a63", "#855a2b", '<path d="M12 15.500c0-1.700 1.300-3 3-3h18c1.700 0 3 1.300 3 3V20H12z" fill="#fff" fill-opacity=".66"/><path d="M12 21.500h24v11c0 1.700-1.300 3-3 3H15c-1.700 0-3-1.300-3-3z" fill="#fff"/><path d="M20.500 26.500h7" stroke="#9a6c39" stroke-width="2.500" stroke-linecap="round"/>'),
    "usage": ("#8d7be8", "#4c3bb0", f'<path d="M22.500 13.500a11.500 11.500 0 1 0 12 12h-9c-1.700 0-3-1.300-3-3z" fill="#fff"/><path d="M27 11.800a11.500 11.500 0 0 1 9.200 9.200H29c-1.100 0-2-.9-2-2z" fill="#fff" fill-opacity=".66"/>'),
    "drive": ("#8f99a9", "#555e6d", '<path d="M11 18.500c0-1.700 1.300-3 3-3h20c1.700 0 3 1.300 3 3v11c0 1.700-1.300 3-3 3H14c-1.700 0-3-1.300-3-3z" fill="#fff"/><path d="M15.500 28h9" stroke="#667081" stroke-width="2.200" stroke-linecap="round"/><circle cx="32" cy="28" r="1.700" fill="#2f9e63"/>'),
    "usb-stick": ("#8f99a9", "#555e6d", '<path d="M20 11h8c.8 0 1.500.7 1.500 1.500V19h-11v-6.500c0-.8.7-1.500 1.500-1.500z" fill="#fff" fill-opacity=".62"/><path d="M21.700 14v2.500M26.300 14v2.500" stroke="#5a657a" stroke-width="2" stroke-linecap="round"/><path d="M16 21.500c0-1.100.9-2 2-2h12c1.100 0 2 .9 2 2V34c0 1.900-1.600 3.500-3.500 3.500h-9c-1.900 0-3.500-1.600-3.500-3.500z" fill="#fff"/><circle cx="24" cy="32" r="1.900" fill="#2f9e63"/>'),
    "memory-card": ("#8f99a9", "#555e6d", '<path d="M15 14c0-1.700 1.300-3 3-3h8.800c.8 0 1.500.3 2.100.9l3.200 3.200c.6.600.9 1.300.9 2.100V34c0 1.700-1.300 3-3 3H18c-1.700 0-3-1.300-3-3z" fill="#fff"/><path d="M19.500 15v4.500M23.500 15v4.500M27.500 15.700v3.800" stroke="#667081" stroke-width="2.200" stroke-linecap="round"/><path d="M19.500 31h9" stroke="#667081" stroke-width="2.200" stroke-linecap="round"/>'),
    "help": ("#58b0f0", "#1f63bd", f'<path d="M19 19.200c0-3 2.100-5.200 5.100-5.200s5.100 2 5.100 4.700c0 4-5.100 4.300-5.100 8.300" {W} stroke-width="2.800"/><circle cx="24" cy="33" r="1.900" fill="#fff"/>'),
    "about": ("#7f8ba0", "#465064", '<rect x="11" y="13" width="26" height="17.500" rx="3" fill="#fff"/><path d="M19.500 35.500h9" stroke="#fff" stroke-width="2.600" stroke-linecap="round"/><path d="M24 20.900v5" stroke="#5a657a" stroke-width="2.200" stroke-linecap="round"/><circle cx="24" cy="17.600" r="1.350" fill="#5a657a"/>'),
    "setup": ("#46b584", "#176b43", f'<path d="M12 16.500l2.300 2.300 4-4.400M12 29.500l2.300 2.300 4-4.400M24 17h12M24 30h12" {W} stroke-width="2.600"/>'),
    "update": ("#5aa2ee", "#2460bd", f'<path d="M35 20.500A11.700 11.700 0 0 0 13.400 19M13 27.500A11.700 11.700 0 0 0 34.600 29" {W} stroke-width="2.700"/><path d="M36 13.800v7h-7M12 34.200v-7h7" {W} stroke-width="2.700"/>'),
    "network-guard": ("#ef8a5c", "#c04a24", '<g fill="#fff"><rect x="11" y="13.500" width="11.500" height="6" rx="1.500"/><rect x="25" y="13.500" width="12" height="6" rx="1.500"/><rect x="11" y="21.500" width="6" height="6" rx="1.500"/><rect x="19.300" y="21.500" width="9.400" height="6" rx="1.500"/><rect x="31" y="21.500" width="6" height="6" rx="1.500"/><rect x="11" y="29.500" width="11.500" height="6" rx="1.500"/><rect x="25" y="29.500" width="12" height="6" rx="1.500"/></g>'),
    "passwords": ("#6d7ff0", "#3a43b5", f'<circle cx="18.500" cy="24" r="6" {W} stroke-width="2.700"/><path d="M24.500 24H37M32.500 24v4.500" {W} stroke-width="2.700"/>'),
    "search": ("#5a96d8", "#2a5796", f'<circle cx="22" cy="22" r="8.300" {W} stroke-width="2.800"/><path d="M28.200 28.200l7 7" {W} stroke-width="3"/>'),
    "emoji": ("#f7bf45", "#dd8416", f'<circle cx="24" cy="24" r="12.200" fill="#fff"/><path d="M18.300 27.300c1.300 2 3.300 3 5.700 3s4.400-1 5.700-3" fill="none" stroke="#c97412" stroke-width="2.200" stroke-linecap="round"/><circle cx="19.700" cy="21" r="1.700" fill="#c97412"/><circle cx="28.300" cy="21" r="1.700" fill="#c97412"/>'),
    "remote": ("#4db0a8", "#1c6c74", f'<rect x="10.500" y="13.500" width="27" height="17.500" rx="3" {W} stroke-width="2.500"/><path d="M19 36h10" {W} stroke-width="2.600"/><path d="M20.500 18.300l8.300 3.600-3.500 1.400-1.300 3.500z" fill="#fff"/>'),
    "share-screen": ("#4db0a8", "#1c6c74", f'<path d="M22.500 13.500H13.500a3 3 0 0 0-3 3V28a3 3 0 0 0 3 3h21a3 3 0 0 0 3-3v-4.500" {W} stroke-width="2.500"/><path d="M19 36h10M27.500 21.500l9.500-9M30 12h7.200v7.200" {W} stroke-width="2.600"/>'),
    "layers": ("#8f99a9", "#555e6d", f'<path d="M24 11.500l12.500 6.200L24 24l-12.500-6.300z" fill="#fff" stroke="#fff" stroke-width="1.600" stroke-linejoin="round"/><path d="M11.500 24.200L24 30.400l12.500-6.200M11.500 30.400L24 36.600l12.500-6.200" {W} stroke-width="2.500"/>'),
    "controller-setup": ("#7c8798", "#434c5a", f'<rect x="10.500" y="15.500" width="27" height="17" rx="3" {W} stroke-width="2.500"/><path d="M15.500 21h.1M20.500 21h.1M25.500 21h.1M31.500 21h.1M18 27h12" {W} stroke-width="2.700"/>'),
    "graphics-card": ("#7c8798", "#434c5a", f'<rect x="11" y="15" width="26.500" height="15.500" rx="3" {W} stroke-width="2.500"/><circle cx="24.300" cy="22.750" r="3.600" {W} stroke-width="2.300"/><path d="M16 31v4M22 31v4" {W} stroke-width="2.500"/>'),
    "web-app": ("#5b8def", "#2b4fb0", f'<rect x="10.500" y="13" width="27" height="22" rx="3.500" {W} stroke-width="2.500"/><path d="M10.500 19.700h27" {W} stroke-width="2.200"/><circle cx="24" cy="27.300" r="2.700" fill="#fff"/>'),
    "welcome": ("#ee86b5", "#bf3f80", '<path d="M21.500 13.500c1.200 7.200 3.800 9.800 11 11-7.200 1.200-9.800 3.800-11 11-1.200-7.200-3.800-9.800-11-11 7.200-1.200 9.800-3.800 11-11z" fill="#fff"/><path d="M33.500 10.500c.6 3.300 1.700 4.400 5 5-3.300.6-4.400 1.700-5 5-.6-3.300-1.700-4.400-5-5 3.300-.6 4.400-1.700 5-5z" fill="#fff" fill-opacity=".8"/>'),
    "bluetooth": ("#5b9cf0", "#2159c0", f'<path d="M16.500 18l14.500 12.500-7 6V11.500l7 6L16.500 30" {W} stroke-width="2.700"/>'),
    "permission": ("#6d7ff0", "#3a43b5", f'<path d="M18.500 22v-4a5.500 5.500 0 0 1 11 0v4" {W} stroke-width="2.700"/><rect x="14" y="21.500" width="20" height="14" rx="3.500" fill="#fff"/><path d="M24 26.700v3.600" stroke="#4a55c8" stroke-width="2.500" stroke-linecap="round"/>'),
    "message": ("#5a96d8", "#2a5796", '<path d="M14.500 12.500h19c2 0 3.500 1.500 3.500 3.500v11.500c0 2-1.500 3.500-3.500 3.500H23l-5.600 4.900c-.8.7-1.900.1-1.900-.9v-4h-1c-2 0-3.500-1.500-3.500-3.500V16c0-2 1.500-3.500 3.500-3.500z" fill="#fff"/><path d="M17.500 19h13M17.500 24.500h8" stroke="#3b6aa9" stroke-width="2.300" stroke-linecap="round"/>'),
    "phone": ("#5dbd72", "#22793a", f'<rect x="15.500" y="10.500" width="17" height="27" rx="3.500" {W} stroke-width="2.600"/><path d="M22 32.300h4" {W} stroke-width="2.400"/>'),
    "tgos": ("#4a93ec", "#1a5fb4", '<path d="M24 9.500l11.700 4.400v9.800c0 7.600-5 13-11.700 15.800-6.700-2.800-11.700-8.200-11.700-15.800v-9.800z" fill="#fff"/><path d="M24 12.500l9 3.300v7.900c0 5.900-3.700 10.200-9 12.600-5.300-2.400-9-6.700-9-12.600v-7.900z" fill="#26a269"/><path d="M19.600 24.300l3.200 3.200 6.100-6.700" fill="none" stroke="#fff" stroke-width="2.500" stroke-linecap="round" stroke-linejoin="round"/>'),
}

# the icon names that get a tile
APPS = {
    "files": "org.kde.dolphin system-file-manager file-manager org.gnome.Nautilus",
    "browser": "internet-web-browser web-browser applications-internet org.tgos.browser",
    "games": "applications-games input-gamepad-app",
    "store": "io.github.kolunmi.Bazaar plasmadiscover org.kde.discover system-software-install",
    "settings": "preferences-system systemsettings org.kde.systemsettings",
    "terminal": "utilities-terminal org.kde.konsole konsole terminal org.gnome.Ptyxis",
    "monitor": "utilities-system-monitor org.kde.plasma-systemmonitor org.gnome.SystemMonitor",
    "music": "multimedia-audio-player org.kde.elisa elisa",
    "video": "multimedia-video-player multimedia-player org.kde.haruna haruna",
    "photos": "multimedia-photo-viewer org.kde.koko koko org.kde.gwenview gwenview",
    "document": "graphics-viewer-document org.kde.okular okular",
    "notes": "accessories-text-editor kwrite org.kde.kwrite",
    "code": "kate org.kde.kate",
    "capture": "spectacle org.kde.spectacle applets-screenshooter",
    "calculator": "accessories-calculator org.kde.kalk kcalc org.kde.kcalc",
    "archive": "ark org.kde.ark",
    "usage": "filelight org.kde.filelight",
    "drive": "org.gnome.DiskUtility partitionmanager org.kde.partitionmanager tgos-drive",
    "usb-stick": "tgos-drive-usb",
    "memory-card": "tgos-drive-card",
    "layers": "btrfs-assistant",
    "help": "help-browser system-help",
    "about": "org.kde.kinfocenter",                               # hwinfo is a line in its own list
    "setup": "io.github.ublue_os.yafti_gtk",
    "update": "io.github.rfrench3.bazzite-updater system-software-update",
    "network-guard": "firewall-config",
    "passwords": "kwalletmanager org.kde.kwalletmanager5",
    "search": "kfind org.kde.kfind",
    "emoji": "preferences-desktop-emoticons",
    "remote": "krdc org.kde.krdc",
    "share-screen": "krfb org.kde.krfb",
    "controller-setup": "input-remapper",
    "graphics-card": "video-card-chooser",                       # with Breeze's icons, KDE takes the name up to the last line: video-card
    "web-app": "webapp-manager",
    "welcome": "org.tgos.Welcome",
    "bluetooth": "tgos-bluetooth",                               # preferences-system-bluetooth is a line in the list of Settings
    "permission": "tgos-permission",
    "message": "tgos-message",
    "phone": "kdeconnect",                                       # kdeconnect-tray is a line in the bar
    "tgos": "org.tgos.Dashboard",
}

# names of folders and the sign they carry, one of the line drawings (lines.py); "" is the plain folder
FOLDERS = {
    "": "folder inode-directory folder-open stock_folder folder-activities folder-blue folder-build folder-mac folder-root folder-snap folder-windows folder-sign",
    "house": "user-home", "monitor": "user-desktop folder-desktop desktop", "file-text": "folder-documents folder-text folder-txt folder-notes folder-log",
    "download": "folder-download folder-downloads", "gamepad-2": "folder-games folder-godot", "image": "folder-image folder-images folder-picture folder-pictures", "palette": "folder-drawing folder-paint folder-design",
    "film": "folder-video folder-videos", "music": "folder-music folder-sound library-music", "users": "folder-public folder-publicshare folder-image-people", "layout-template": "folder-templates",
    "globe": "folder-network folder-remote network-workgroup folder-html folder_html", "clock": "folder-recent folder-temp", "code": "folder-development folder-script folder-java", "git-branch": "folder-git",
    "cloud": "folder-cloud folder-gdrive folder-onedrive folder-dropbox folder-owncloud", "star": "folder-favorites folder-important", "bookmark": "folder-bookmark", "lock": "folder-locked folder-encrypted", "lock-open": "folder-unlocked folder-decrypted",
    "mail": "folder-mail", "printer": "folder-print", "book-open": "folder-book folder-library folder-comic", "presentation": "folder-presentation", "table": "folder-table folder-calculate", "chart-line": "folder-chart",
    "database": "folder-database", "package": "folder-flatpak folder-rpm folder-deb folder-appimage folder-tar folder-docker", "puzzle": "folder-extension", "languages": "folder-language", "bug": "folder-crash",
    "podcast": "folder-podcast", "smartphone": "folder-android", "box": "folder-blender", "trash-2": "folder-trash",
}
FOLDERS_LINE = {sign: sign or "folder" for sign in FOLDERS} | {"empty bin": "trash", "full bin": "trash-2"}
# the folder colors a person can choose: above, below, flap, sign
TINTS = {"": ("#7db4f3", "#4a8add", "#3a75c6", "#173f7d"), "red": ("#f08d86", "#d65a55", "#b9433f", "#6d1a18"), "orange": ("#f5b06a", "#e08433", "#c56d1f", "#6f380a"),
         "yellow": ("#f3d06b", "#dcae2f", "#bf9220", "#64490a"), "green": ("#83cf9f", "#4aa86f", "#388e5a", "#124a2a"), "cyan": ("#7fd0dc", "#41a3b3", "#2f8a99", "#0f4a54"),
         "violet": ("#b79cf0", "#8764d6", "#6e4cbb", "#371f6e"), "magenta": ("#ee94c4", "#d05c98", "#b1447e", "#641c43"), "brown": ("#cba98a", "#a37b58", "#896443", "#472e19"),
         "grey": ("#b9c1cd", "#8b95a5", "#737d8d", "#343c49"), "black": ("#6b7484", "#3f4653", "#2f3541", "#c4cbd6")}

# the start button and what stands for it in the parts we inherit
START = "tgos-start start-here start-here-symbolic start-here-kde start-here-kde-symbolic start-here-kde-plasma start-here-kde-plasma-symbolic distributor-logo-steamdeck"

# a program that takes the colors of the desktop puts them in place of these; one that doesn't still gets an icon that can be seen
SHADES = {"TGOS": {"Text": "#232629", "NeutralText": "#a65300", "NegativeText": "#c8323c", "PositiveText": "#1c8048"},
          "TGOS-Dark": {"Text": "#eef0f3", "NeutralText": "#f0b04f", "NegativeText": "#ff7b82", "PositiveText": "#5fd08d"}}
# left is right where people read from right to left. GTK asks for the name with "-rtl" first
MIRRORED = ("arrow-left", "arrow-right"), ("chevron-left", "chevron-right"), ("chevrons-left", "chevrons-right"), ("undo-2", "redo-2"), ("reply", "forward"), ("panel-left", "panel-right")
# drawings without a counterpart that are turned around themselves
FLIPPED = ("external-link",)
DRAWN = json.loads((Path(__file__).parent / "lines.json").read_text())


def classes(shades):
    return '<defs><style type="text/css" id="current-color-scheme">' + "".join(f".ColorScheme-{name}{{color:{color}}}" for name, color in shades.items()) + "</style></defs>"


def tile(above, below, sign):
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 48 48"><defs><linearGradient id="a" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="{above}"/>'
            f'<stop offset="1" stop-color="{below}"/></linearGradient><linearGradient id="b" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#fff" stop-opacity=".42"/>'
            f'<stop offset="1" stop-color="#fff" stop-opacity=".10"/></linearGradient></defs><rect x="1.500" y="1.500" width="45" height="45" rx="10.800" fill="url(#a)"/>'
            f'<rect x="2" y="2" width="44" height="44" rx="10.300" fill="none" stroke="url(#b)"/>{sign}</svg>\n')


def sign_on(sign, x, y, scale, color):
    return f'<path transform="translate({x} {y}) scale({scale})" fill="{color}" d="{DRAWN["drawings"][sign][0][2]}"/>'


def folder(tint, sign):
    above, below, flap, mark = TINTS[tint]
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 64 64"><defs><linearGradient id="a" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="{above}"/>'
            f'<stop offset="1" stop-color="{below}"/></linearGradient></defs><path d="M4 15.500c0-3 2-5 5-5h13.500c1.600 0 3 .6 4 1.800l3 3.400H55c3 0 5 2 5 5V30H4z" fill="{flap}"/>'
            f'<path d="M4 24.500c0-2.500 1.700-4.300 4.300-4.300h47.400c2.600 0 4.300 1.800 4.300 4.300V49c0 3-2 5-5 5H9c-3 0-5-2-5-5z" fill="url(#a)"/>'
            f'<path d="M4.500 24.500c0-2.200 1.500-3.800 3.800-3.800h47.400c2.300 0 3.800 1.600 3.800 3.800" fill="none" stroke="#fff" stroke-opacity=".45"/>{sign_on(sign, 20.6, 25.7, .95, mark) if sign else ""}</svg>\n')


def page(sign, color):
    """A file: a sheet with a folded corner and the sign of its kind."""
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 64 64"><defs><linearGradient id="a" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#fff"/>'
            f'<stop offset="1" stop-color="#e9edf2"/></linearGradient></defs><path d="M17 4.500h20.500L52 19v35.500c0 2.800-2.200 5-5 5H17c-2.800 0-5-2.200-5-5v-45c0-2.800 2.200-5 5-5z" fill="url(#a)" stroke="#8a94a3" stroke-opacity=".55"/>'
            f'<path d="M37.500 4.500 52 19H41.500c-2.200 0-4-1.800-4-4z" fill="#cbd2dc"/>{sign_on(sign, 18.200, 25.500, 1.150, color)}</svg>\n')


def bin_(full):
    paper = '<path d="M17 20l4.500-10.500 8.500 3 7.500-6L46 20z" fill="#fff"/><path d="M21.500 9.500l8.500 3L27 20H17z" fill="#dfe4ea"/>' if full else ""
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 64 64"><defs><linearGradient id="a" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#c9d0da"/>'
            f'<stop offset="1" stop-color="#8f99a8"/></linearGradient></defs>{paper}<path d="M13 21h38l-3.200 32c-.3 2.900-2.300 5-5.200 5H21.400c-2.900 0-4.900-2.100-5.200-5z" fill="url(#a)"/>'
            f'<rect x="10" y="16" width="44" height="6.500" rx="3.200" fill="#737d8d"/><path d="M25.500 30l1 19M38.500 30l-1 19" stroke="#5d6674" stroke-width="2.600" stroke-linecap="round"/></svg>\n')


def line(drawing, shades, mirrored=False):
    """A line drawing in the color of the text around it."""
    paths = "".join(f'<path class="{class_}" fill="currentColor"' + (f' opacity="{opacity}"' if opacity != 1 else "") + f' d="{d}"/>' for class_, opacity, d in DRAWN["drawings"][drawing])
    used = {name: color for name, color in shades.items() if f"ColorScheme-{name}" in paths}
    return f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24">{classes(used)}' + (f'<g transform="matrix(-1 0 0 1 24 0)">{paths}</g>' if mirrored else paths) + "</svg>\n"


def tick(points, width):
    """The outline of the check mark with round ends, as one closed path: a hole in the shield needs a shape, not a line."""
    (ax, ay), (bx, by), (cx, cy) = points
    r = width / 2

    def side(x0, y0, x1, y1):
        n = math.hypot(x1 - x0, y1 - y0)
        return (y1 - y0) / n * r, -(x1 - x0) / n * r         # to the left of the way, on a grid whose y goes down

    (px, py), (qx, qy) = side(ax, ay, bx, by), side(bx, by, cx, cy)
    # the inner corner: where the two inner edges meet
    d1, d2 = (bx - ax, by - ay), (cx - bx, cy - by)
    det = d1[0] * d2[1] - d1[1] * d2[0]
    ox, oy = (bx + qx) - (ax + px), (by + qy) - (ay + py)
    t = (ox * d2[1] - oy * d2[0]) / det
    inner = (ax + px + d1[0] * t, ay + py + d1[1] * t)
    f = "{:.3f} {:.3f}".format
    arc = f"A{r:g} {r:g} 0 0 "
    return (f"M{f(ax + px, ay + py)}L{f(*inner)}L{f(cx + qx, cy + qy)}{arc}1 {f(cx - qx, cy - qy)}L{f(bx - qx, by - qy)}{arc}1 {f(bx - px, by - py)}"
            f"L{f(ax - px, ay - py)}{arc}1 {f(ax + px, ay + py)}Z")


def start(shades):
    """The logo's silhouette with the check mark cut out."""
    shield = "M12 1.600 20.400 4.700V11.600c0 5.300-3.400 9-8.400 11-5-2-8.400-5.700-8.400-11V4.700z"
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="-1.500 -1.400 27 27">{classes({"Text": shades["Text"]})}<g class="ColorScheme-Text" style="color:#232629"><path fill="currentColor" fill-rule="evenodd" '
            f'd="{shield}{tick(((8, 11.9), (10.9, 14.8), (16.1, 9.1)), 2.3)}"/><path d="{shield}" fill="none" stroke="currentColor" stroke-width="1.200" stroke-linejoin="round"/></g></svg>\n').replace(' style="color:#232629"', "")


INDEX = """[Icon Theme]
Name={name}
Comment=The icons of TGOS. What is not drawn here comes from Breeze
Inherits={inherits}
Example=folder
FollowsColorScheme=true
DesktopDefault=48
DesktopSizes=16,22,32,48,64,128,256
ToolbarDefault=16
ToolbarSizes=16,22,32,48
MainToolbarDefault=16
MainToolbarSizes=16,22,32,48
SmallDefault=16
SmallSizes=16,22,32,48
PanelDefault=48
PanelSizes=16,22,32,48,64,128,256
DialogDefault=32
DialogSizes=16,22,32,48,64,128,256
KDE-Extensions=.svg
Directories=apps/scalable,places/scalable,places/22,types/scalable,types/22,lines/22
"""
# folder: context, size, from, to
SIZES = {"apps/scalable": ("Applications", 48, 16, 512), "places/scalable": ("Places", 64, 28, 512), "places/22": ("Places", 22, 8, 27),
         "types/scalable": ("MimeTypes", 64, 28, 512), "types/22": ("MimeTypes", 22, 8, 27), "lines/22": ("Actions", 22, 8, 512)}


def write(folder_, names, text, symbolic=True):
    """The first name is the file, the others are links to it. SYMBOLIC: also under the names of drawings in one color."""
    folder_.mkdir(parents=True, exist_ok=True)
    first, *rest = [*names, *(f"{n}-symbolic" for n in names if symbolic and not n.endswith("-symbolic"))]
    (folder_ / f"{first}.svg").write_text(text)
    for name in rest:
        (folder_ / f"{name}.svg").symlink_to(f"{first}.svg")


def own_names():
    """What has more than a line drawing."""
    return {n for names in (*APPS.values(), *FOLDERS.values(), START) for n in names.split()} | {"user-trash", "user-trash-full"} | {f"folder-{tint}" for tint in TINTS if tint}


def theme(at: Path, name, inherits, shades):
    at.mkdir(parents=True)
    (at / "index.theme").write_text(INDEX.format(name=name, inherits=inherits) + "".join(
        f"\n[{part}]\nSize={size}\nMinSize={least}\nMaxSize={most}\nContext={context}\nType=Scalable\n" for part, (context, size, least, most) in SIZES.items()))
    for tile_, names in APPS.items():
        write(at / "apps/scalable", names.split(), tile(*TILES[tile_]), False)
    big, small = at / "places/scalable", at / "places/22"
    for sign, names in FOLDERS.items():
        write(big, names.split(), folder("", sign), False)
        write(small, names.split(), line(FOLDERS_LINE[sign], shades))
    for tint in list(TINTS)[1:]:
        write(big, [f"folder-{tint}"], folder(tint, ""), False)
    for place in (big, small):
        write(place, START.split(), start(shades), False)
    for name_, full in (("user-trash", False), ("user-trash-full", True)):
        write(big, [name_], bin_(full), False)
        write(small, [name_], line(FOLDERS_LINE["full bin" if full else "empty bin"], shades))
    for sign, color, drawing, names in DRAWN["types"]:
        write(at / "types/scalable", names, page(sign, color), False)
        write(at / "types/22", names, line(drawing, shades))
    for drawing, names in DRAWN["names"].items():
        write(at / "lines/22", names, line(drawing, shades))
    for one, other in (*MIRRORED, *(pair[::-1] for pair in MIRRORED), *((same, same) for same in FLIPPED)):
        write(at / "lines/22", [f"{n}{s}" for n in DRAWN["names"][one] for s in ("-rtl", "-symbolic-rtl", "-rtl-symbolic")], line(other, shades, one == other), False)


def main(out: Path):
    theme(out / "TGOS", "TGOS", "breeze,hicolor", SHADES["TGOS"])
    theme(out / "TGOS-Dark", "TGOS dark", "breeze-dark,hicolor", SHADES["TGOS-Dark"])
    # whoever chooses other icons keeps the start button and the tiles that only we name: every icon theme ends at hicolor
    write(out / "hicolor/scalable/places", START.split()[:1], start(SHADES["TGOS"]), False)
    for sign in "welcome", "bluetooth", "permission", "message", "about":
        write(out / "hicolor/scalable/apps", APPS[sign].split(), tile(*TILES[sign]), False)


if __name__ == "__main__":
    main(Path(sys.argv[1]))
