#!/usr/bin/python3
"""Give the texts that people see in TGOS its own name instead of Bazzite's (KI-16, D-420, evidence/own-name).

Bazzite's name stays wherever leaving it out would make its work look like ours, and wherever a program goes by it. KEEP lists every such place with the reason, and `remaining`
names each place in the image that shows the name without being on that list, so that a new base's new texts are seen.

Three kinds of name are not touched here: names that programs and guides use (files, packages, units, `ujust` recipes, addresses), pictures and logos, and what is measured at the
start or shown in the boot menu (os-release, /usr/lib/fedora-release): see D-420.

This runs after every check of the build that reads the base's own files, because some of them compare a file with the one that was read. No protection depends on a text, so one
that a later base words otherwise is only named, and the build goes on."""
import argparse
import re
import sys
from pathlib import Path

PROJECT = "https://github.com/mattgrass2001-bit/tgos"
HELP = f"{PROJECT}/blob/main/docs/when-something-goes-wrong.md"
ISSUES = f"{PROJECT}/issues"
APP = "Setup Portal"                    # Bazzite's "Bazzite Portal". The word Portal stays, and so does "bazzite" in the entry's keywords: a guide for Bazzite still leads there
MENU = "usr/share/applications/io.github.ublue_os.yafti_gtk.desktop"
PORTAL, PORTAL_PROGRAM, AUTOSTART = "usr/share/yafti/yafti.yml", "usr/bin/yafti_gtk.py", "etc/skel/.config/autostart/bazzite-portal.desktop"
LOOKS_PORTAL = "usr/libexec/tgos/setup-portal"            # with the look (packaging/look), PORTAL_PROGRAM is a link to this program of our own, which has our name already
JUST, MOTD, NEWS, SHOP = "usr/share/ublue-os/just", "usr/share/ublue-os/motd", "usr/share/ublue-os/announcements", "usr/share/ublue-os/bazaar/main.yaml"
SEARCH, UPDATER = "usr/lib64/qt6/plugins/kf6/krunner/krunner-yafti.so", "usr/share/bazzite-updater"

CHAT = "- **\U000f066f** [Discord](https://discord.bazzite.gg/)\n- **\ue28e** [Bluesky](https://bluesky.bazzite.gg/)\n"          # the end of the greeting: where people talk about Bazzite
NVIDIA = "usr/libexec/ublue-nvidia-flatpak-runtime-notify"       # only the NVIDIA image has it
FCITX = f"{NEWS}/fcitx5-flatpak.msg.json"
NOTES = "https://api.github.com/repos/mattgrass2001-bit/tgos/releases"
NEWEST = (r'(input | map(select(.name // "" | test("withdrawn"; "i") | not)) | .[0] // empty | "# \(.name // .tag_name)\n\n\(.body // "")")? '
          f'// "GitHub did not send the notes. Try again later, or read them in a browser: {PROJECT}/releases"')
GONE = f"{NEWS}/sunshine-brew.msg.json"                          # a notice that Sunshine will soon leave the image: no version of TGOS ever had it
CHANGED = "usr/share/doc/tgos/changed-files.txt"
EACH = 0                                                         # in EDITS: as often as the text is there, at least once
NOTICE = ("The TGOS Authors changed texts in these files of Bazzite, Universal Blue and others, from 2026-12-24 on (image/build/own-name.py in\n"
          f"{PROJECT}). Each file keeps its own license.\n\n")


def action(name: str, title: str, about: str, script: str) -> str:
    return f'      - id: "{name}"\n        title: "{title}"\n        description: "{about}"\n        default: false\n        script: "{script}"\n'


# (file, the text as the base has it, what stands there instead). The text must be there exactly once, or at least once with EACH as a fourth entry.
EDITS = [
    # --- About this System: TGOS, and what it is built on
    ("etc/xdg/kcm-about-distrorc", "Name=Bazzite\n", "Name=TGOS\n"),
    ("etc/xdg/kcm-about-distrorc", "Website=https://bazzite.gg\n", f"Website={PROJECT}\n"),
    # KDE would write "TGOS 45": Fedora's number, which os-release keeps for other programs. TGOS's own number (@TGOS@, with "pre-release" for a developer build, D-425) stands there instead,
    # and what 45 is on the line below. The edition's name follows.
    ("etc/xdg/kcm-about-distrorc", "\nVariant=", "\nVersion=@TGOS@\nVariant=Built on Bazzite @VERSION_ID@ "),
    # --- the Portal: its entry in the menu, its window, its pages
    (MENU, "Name=Bazzite Portal\n", f"Name={APP}\n"),
    (MENU, "Name[cs]=Portál Bazzite\n", "Name[cs]=Portál nastavení\n"),
    (MENU, "Name[de]=Bazzite Portal\n", "Name[de]=Einrichtungsportal\n"),
    (MENU, "Name[el]=Πύλη Bazzite\n", "Name[el]=Πύλη ρυθμίσεων\n"),
    (MENU, "Name[es]=Portal Bazzite\n", "Name[es]=Portal de configuración\n"),
    (MENU, "Name[fr]=Portail Bazzite\n", "Name[fr]=Portail de configuration\n"),
    (MENU, "Name[it]=Portale Bazzite\n", "Name[it]=Portale di configurazione\n"),
    (MENU, "Name[ru]=Bazzite Портал\n", "Name[ru]=Портал настройки\n"),
    (MENU, "Comment=Helps you setup Bazzite\n", "Comment=Helps you set up TGOS\n"),
    (MENU, "Comment[cs]=Pomůže vám nastavit Bazzite\n", "Comment[cs]=Pomůže vám nastavit TGOS\n"),
    (MENU, "Comment[de]=Hilft bei der Einrichtung von Bazzite\n", "Comment[de]=Hilft bei der Einrichtung von TGOS\n"),
    (MENU, "Comment[el]=Σας βοηθά να ρυθμίσετε το Bazzite\n", "Comment[el]=Σας βοηθά να ρυθμίσετε το TGOS\n"),
    (MENU, "Comment[es]=Te ayuda a configurar Bazzite\n", "Comment[es]=Te ayuda a configurar TGOS\n"),
    (MENU, "Comment[fr]=Vous aide à configurer Bazzite\n", "Comment[fr]=Vous aide à configurer TGOS\n"),
    (MENU, "Comment[it]=Ti aiuta a configurare Bazzite\n", "Comment[it]=Ti aiuta a configurare TGOS\n"),
    (MENU, "Comment[ru]=Помогает вам настроить Bazzite\n", "Comment[ru]=Помогает вам настроить TGOS\n"),
    (MENU, "Keywords=bazzite;setup;configuration;\n", "Keywords=bazzite;portal;setup;configuration;\n"),
    (AUTOSTART, "Name=Bazzite Portal\nName[pl]=Bazzite Portal\nComment=Helps you setup Bazzite\nComment[pl]=Pomaga skonfigurować system Bazzite\n",
     f"Name={APP}\nName[pl]=Portal konfiguracji\nComment=Helps you set up TGOS\nComment[pl]=Pomaga skonfigurować system TGOS\n"),
    # Its license, the GPL, asks for this line in a changed file. The files that cannot hold one are named in CHANGED
    (PORTAL_PROGRAM, '#!/usr/bin/python3\n"""\nYafti GTK - ', '#!/usr/bin/python3\n# Changed by The TGOS Authors on 2026-12-24: the name that this program shows. The original: '
     'https://github.com/ublue-os/yafti-gtk, GPL-3.0-only.\n"""\nYafti GTK - '),
    (PORTAL_PROGRAM, "APP_TITLE = 'Bazzite Portal'\n", f"APP_TITLE = '{APP}'\n"),
    (PORTAL_PROGRAM, "\nName=Bazzite Portal\nComment=Helps you setup Bazzite\n", f"\nName={APP}\nComment=Helps you set up TGOS\n"),
    (PORTAL_PROGRAM, 'description="Bazzite Portal"', f'description="{APP}"'),
    (PORTAL, "title: Bazzite Portal\n", f"title: {APP}\n"),
    (PORTAL, 'description: "Get to know Bazzite"', 'description: "Get to know TGOS"'),
    (PORTAL, action("bazzite-documentation", "Read the Bazzite Docs", "New to Bazzite or Linux? Check out our helpful documentation. An offline version can be accessed by searching for "
                    "‘Documentation’ in your app menu.", "xdg-open https://docs.bazzite.gg/"),
     action("tgos-help", "Read the help page", "Short answers for when something doesn't work, and the way to the full guide.", f"xdg-open {HELP}")
     + action("bazzite-documentation", "Read the Bazzite handbook", "TGOS is built on Bazzite, so its handbook covers most of what this system can do. An offline version can be accessed by "
              "searching for ‘Documentation’ in your app menu.", "xdg-open https://docs.bazzite.gg/")),
    (PORTAL, "Your software store! Check out our curated selection for apps", "Your software store! Check out the curated selection for apps"),
    (PORTAL, action("bazzite-discord", "Get help through Discord", "Enter our official server for Bazzite user tech support. Bring your system logs!", "xdg-open https://discord.gg/JQq48bYzrc")
     + action("bazzite-discourse", "See our announcements in Discourse", "Our forum posts for the latest breaking news on Bazzite!",
              "xdg-open https://universal-blue.discourse.group/tags/c/bazzite/announcements/")
     + action("reddit", "Join the official community on Reddit", "Start a conversation, ask questions, or show off your Bazzite build!", "xdg-open https://www.reddit.com/r/Bazzite/"),
     action("tgos-issues", "Ask a question or report a problem", "Opens TGOS's page on GitHub. Say what you did and what happened.", f"xdg-open {ISSUES}")
     + action("tgos-releases", "See what's new", "What each version of TGOS brings.", f"xdg-open {PROJECT}/releases")),
    (PORTAL, 'title: "Bazzite CLI"\n', 'title: "Command line extras"\n'),
    (PORTAL, 'label: "Enable Bazzite CLI"\n', 'label: "Enable the command line extras"\n'),
    (PORTAL, 'label: "Disable Bazzite CLI"\n', 'label: "Disable the command line extras"\n'),
    (PORTAL, 'title: "Manage Bazzite"\n', 'title: "Manage your system"\n'),
    (PORTAL, 'description: "Update Bazzite, Flatpak apps, and more."', 'description: "Update TGOS, Flatpak apps, and more."'),
    (PORTAL, "You can launch Bazzite Updater anytime", "You can launch System Updater anytime"),
    (PORTAL, 'label: "Add Bazzite Updater to Steam Big Picture"', 'label: "Add System Updater to Steam Big Picture"'),
    (PORTAL, "This will add Bazzite Updater as a Non-Steam App", "This will add System Updater as a Non-Steam App"),
    # Three buttons that are about Bazzite's own images. On TGOS they never did more than explain that (image/files/usr/bin/bazzite-rollback-helper), or say that nothing is to be done.
    (PORTAL, action("rebase-bazzite-stable", "Move to the stable update track", "Rebase your system to the «stable» Bazzite image tag.", "brh rebase stable -y && reboot")
     + action("rebase-bazzite-testing", "Move to the testing update track", "Rebase your system to the «testing» Bazzite image tag.", "brh rebase testing -y && reboot"), ""),
    (PORTAL, action("verify-image", "Move to a ‘verified’ image", "Detect if you are on an ‘unverified’ image of Bazzite and then, if applicable, move you to a signed one.", "@").replace(
        '"@"', "'ujust verify-image; status=$?; echo; echo \"Press Enter to close...\"; read -r _; exit $status'"), ""),
    (PORTAL, 'description: "Use our built in tool to check your systems readiness to play EACv2 games on Bazzite."',
     'description: "Check with Bazzite\'s own tool whether this PC is ready for games with Easy Anti-Cheat for Linux (EACv2)."'),
    # This one only explains, too: Bazzite's rollback lasts until the next daily update. It says so before the click.
    (PORTAL, action("rollback-bazzite", "Rollback to the prior Bazzite deployment", "Revert the ‘current deployment’ back to the former one. May be useful if the booted image has an issue.",
                    "brh rollback -y && reboot"),
     action("rollback-bazzite", "How to go back to the previous version", "For when a new version causes trouble. Shows the command that goes back and keeps updates from loading that version again.",
            "brh rollback -y && reboot")),
    # KDE's search shows this name above what it finds in the Portal. It stands in a compiled file, where a text can only change to one of the same length.
    (SEARCH, "Bazzite Portal Actions", "Setup Portal's Actions"),
    (SEARCH, "Search for actions in Bazzite Portal", "Searches for actions in Setup Portal"),
    # --- the greeting and the tips in a new terminal
    (f"{MOTD}/template.md", "# Welcome to Bazzite ", "# Welcome to TGOS "),
    (f"{MOTD}/template.sv.md", "# Välkommen till Bazzite ", "# Välkommen till TGOS "),
    (f"{MOTD}/template.md", "[Report an issue](https://issues.bazzite.gg/)", f"[Report an issue]({ISSUES})"),
    (f"{MOTD}/template.sv.md", "[Rapportera ett problem](https://issues.bazzite.gg/)", f"[Rapportera ett problem]({ISSUES})"),
    (f"{MOTD}/template.md", f"[Documentation](https://docs.bazzite.gg/)\n{CHAT}", f"[Help]({HELP})\n- **\U000f0219** [Handbook of Bazzite, which TGOS is built on](https://docs.bazzite.gg/)\n"),
    (f"{MOTD}/template.sv.md", f"[Dokumentation](https://docs.bazzite.gg/)\n{CHAT}", f"[Hjälp]({HELP})\n- **\U000f0219** [Handboken för Bazzite, som TGOS bygger på](https://docs.bazzite.gg/)\n"),
    (f"{MOTD}/tips/10-ublue.md", "*This isn't a distro*, this is a custom image built on ", "*TGOS is built on Bazzite*, a custom image built on "),
    (f"{MOTD}/tips/10-ublue.md", "[View our mission](https://ublue.it/mission/)", "[Read Universal Blue's mission](https://ublue.it/mission/)"),
    (f"{MOTD}/tips/sv/10-ublue.md", "*Det här är inte en distribution*, utan en anpassad avbildning byggd på ", "*TGOS bygger på Bazzite*, en anpassad avbildning byggd på "),
    (f"{MOTD}/tips/sv/10-ublue.md", "[Läs om vårt uppdrag](https://ublue.it/mission/)", "[Läs om Universal Blues uppdrag](https://ublue.it/mission/)"),
    (f"{MOTD}/tips/20-bazzite.md", "functions with all Bazzite images", "works with TGOS"),
    (f"{MOTD}/tips/sv/20-bazzite.md", "fungerar med alla Bazzite-avbildningar", "fungerar med TGOS"),
    (f"{MOTD}/tips/20-bazzite.md", "[View our documentation](", "[View the documentation]("),
    (f"{MOTD}/tips/sv/20-bazzite.md", "[Visa vår dokumentation](", "[Visa dokumentationen]("),
    # Only the compression is on by itself here. The service that finds equal files (`ujust` calls it beesd) has to be switched on.
    (f"{MOTD}/tips/20-bazzite.md", "Bazzite uses ZSTD compression in BTRFS by default, and deduplicates files across your entire drive. ", "TGOS uses ZSTD compression in BTRFS by default. "),
    (f"{MOTD}/tips/sv/20-bazzite.md", "Bazzite använder ZSTD-komprimering i BTRFS som standard och deduplicerar filer över hela enheten. ", "TGOS använder ZSTD-komprimering i BTRFS som standard. "),
    (f"{MOTD}/tips/30-kde.md", "by following our guide](", "by following the guide]("),
    # --- `fastfetch` and `sysin`
    ("usr/libexec/bazzite-fetch-image", """$(jq -r '"\\(.["image-name"]):\\(.["image-branch"])"' < /usr/share/ublue-os/image-info.json)""", '"TGOS @TGOS@"'),
    ("usr/libexec/bazzite-sysin", 'printf "bazzite version : %s\\n"', 'printf "tgos version    : %s\\n"'),
    # --- notices and announcements
    ("usr/libexec/ntfs-exfat-monitor-script", '\nsender="Bazzite"\n', '\nsender="TGOS"\n'),
    # "Unsupported filesystem" is about games on a drive of Windows. exFAT on a USB drive or a card is what "Format…" makes, and how most of them are sold (D-593).
    # (lsblk's HOTPLUG is no help: it says 0 for a USB disk when the mainboard does not say what the port is for.)
    ("usr/libexec/ntfs-exfat-monitor-script", """    lsblk -o fstype,mountpoint | grep -Ec "^${1}.*\\S+"\n""",
     """    lsblk -Po FSTYPE,SUBSYSTEMS,MOUNTPOINT | grep -Ev '^FSTYPE="exfat" SUBSYSTEMS="[^"]*:(usb|mmc)[:"]' | grep -c "^FSTYPE=\\"${1}\\".* MOUNTPOINT=\\"/"\n"""),
    (f"{JUST}/88-bazzite-webapps.just", "notify-send --app-name=Bazzite ", "notify-send --app-name=TGOS "),
    ("etc/xdg/autostart/bazzite-announcement.desktop", "Name=Bazzite Announcements\nName[sv]=Bazzite-meddelanden\nName[uk]=Оголошення Bazzite\n",
     "Name=TGOS Announcements\nName[sv]=TGOS-meddelanden\nName[uk]=Оголошення TGOS\n"),
    # Bazzite took Fcitx5 out of its image. No version of TGOS ever had it.
    (FCITX, "Changes to Fcitx5 on Bazzite", "Fcitx5 on TGOS"),
    (FCITX, "Fcitx5 has been removed from the Bazzite image due to packaging issues upstream.", "Fcitx5 is not part of TGOS."),
    (FCITX, "Bazzite 上的 Fcitx5 变更", "TGOS 上的 Fcitx5"),
    (FCITX, "由于上游打包问题，Fcitx5 已从 Bazzite 系统镜像中移除。", "TGOS 不包含 Fcitx5。"),
    (FCITX, "Bazzite の Fcitx5 に関する変更", "TGOS での Fcitx5"),
    (FCITX, "上流のパッケージングの問題により、Fcitx5 は Bazzite のシステムイメージから削除されました。", "TGOS に Fcitx5 は含まれていません。"),
    (FCITX, "Bazzite의 Fcitx5 변경 사항", "TGOS의 Fcitx5"),
    (FCITX, "업스트림 패키징 문제로 인해 Bazzite 시스템 이미지에서 Fcitx5가 제거되었습니다.", "TGOS에는 Fcitx5가 포함되어 있지 않습니다."),
    ("usr/bin/switcherooctl", "Switcherooctl is deprecated on Bazzite and has been replaced by cardwire.", "Switcherooctl is deprecated on TGOS and has been replaced by cardwire."),
    (NVIDIA, "Bazzite noticed that there is an Nvidia", "TGOS noticed that there is an Nvidia"),
    (NVIDIA, "Bazzite Nvidia Runtime Checker", "Nvidia Runtime Checker"),
    # --- the names of two services of Bazzite's, which the start shows and the log keeps
    ("usr/lib/systemd/system/bazzite-hardware-setup.service", "Description=Configure Bazzite for current hardware\n", "Description=Configure the system for current hardware\n"),
    ("usr/lib/systemd/user/bazzite-user-setup.service", "Description=Configure Bazzite for current user\n", "Description=Configure the system for current user\n"),
    ("usr/libexec/bazzite-user-setup", 'echo "Bazzite user setup ran', 'echo "User setup ran'),
    # The PC's own name, when it was longer than 20 characters
    ("usr/libexec/bazzite-hardware-setup", "\n  hostnamectl set-hostname bazzite\n", "\n  hostnamectl set-hostname tgos\n"),
    # --- System Updater: its news, and its page about the system (the makers of Bazzite stay on it)
    (f"{UPDATER}/config.ini", "rssFeedType=rss2\nrssFeed=https://universal-blue.discourse.group/tag/bazzite-news/11.rss\n", f"rssFeedType=atom\nrssFeed={PROJECT}/releases.atom\n"),
    (f"{UPDATER}/KAboutData_OS.json", '"version": "%OsRelease.VERSION"', '"version": "@TGOS@"'),
    (f"{UPDATER}/KAboutData_OS.json", '"copyrightStatement": "© 2023-%CurrentYear"', '"copyrightStatement": "© 2026 The TGOS Authors. Bazzite: © 2023-%CurrentYear"'),
    (f"{UPDATER}/KAboutData_OS.json", '"task": "Maintainer"', '"task": "Maintainer of Bazzite"', EACH),
    (f"{UPDATER}/KAboutData_OS.json", '"homepage": "%OsRelease.HOME_URL"', f'"homepage": "{PROJECT}"'),
    (f"{UPDATER}/KAboutData_OS.json", '"bugAddress": "%OsRelease.BUG_REPORT_URL"', f'"bugAddress": "{ISSUES}"'),
    (f"{UPDATER}/KAboutData_OS.json", '"shortDescription": "The operating system for the next generation of gamers"', '"shortDescription": "A gaming system built on Bazzite"'),
    (f"{UPDATER}/KAboutData_OS.json", '"otherText": "Bazzite makes gaming', '"otherText": "TGOS is built on Bazzite, and the people named here make Bazzite. Bazzite makes gaming'),
    # --- commands
    (f"{JUST}/10-update.just", "# Show the stable changelog\n", "# Show what the newest version of TGOS brings\n"),
    # Not `releases/latest`: GitHub leaves out versions that are marked as a pre-release there, and TGOS's are. A version that was taken back has "withdrawn" in the name of its release (D-396).
    (f"{JUST}/10-update.just", "https://api.github.com/repos/ublue-os/bazzite/releases/latest | jq -r '.body'", f"""'{NOTES}?per_page=20' | jq -rn '{NEWEST}'"""),
    (f"{JUST}/10-update.just", "# Show the testing (pre-release) changelog\n", "# Show what Bazzite, which TGOS is built on, is testing for its next version\n"),
    (f"{JUST}/93-bazzite-update.just", "# Add Bazzite Updater to Steam Big Picture", "# Add System Updater to Steam Big Picture"),
    (f"{JUST}/80-bazzite.just", "Use 'enable' to enable Bazzite CLI shell enhancements", "Use 'enable' to enable the shell enhancements"),
    (f"{JUST}/80-bazzite.just", "Use 'disable' to disable Bazzite CLI shell enhancements", "Use 'disable' to disable the shell enhancements"),
    (f"{JUST}/80-bazzite.just", "system information and logs for Bazzite Support...", "system information and logs..."),
    (f"{JUST}/80-bazzite.just", "Please provide them to Bazzite Support for further help.", "Please give them to whoever is helping you."),
    (f"{JUST}/83-bazzite-audio.just", "Reboot your system or restart PipeWire for changes to take effect. ${bold}TIP:${normal} Use Bazzite Portal >",
     f"Reboot your system or restart PipeWire for changes to take effect. ${{bold}}TIP:${{normal}} Use {APP} >"),
    (f"{JUST}/83-bazzite-audio.just", "please reboot or restart PipeWire for changes to take effect. ${bold}TIP:${normal} Use Bazzite Portal >",
     f"please reboot or restart PipeWire for changes to take effect. ${{bold}}TIP:${{normal}} Use {APP} >"),
    (f"{JUST}/83-bazzite-audio.just", "Update Bazzite with 'ujust update' or the Bazzite Updater, then try again.", "Update TGOS with 'ujust update' or System Updater, then try again."),
    (f"{JUST}/83-bazzite-audio.just", "It ships in newer Bazzite images; update, or set", "It ships in newer versions of TGOS; update, or set"),
    (f"{JUST}/83-bazzite-audio.just", "It ships in newer Bazzite images; update Bazzite and try again.", "It ships in newer versions of TGOS; update and try again."),
    (f"{JUST}/83-bazzite-audio.just", "Please report this at https://github.com/ublue-os/bazzite/issues", f"Please report this at {ISSUES}"),
    (f"{JUST}/98-bazzite-htpc-auto-hdr.just", '"   Bazzite HTPC Automatic HDR Switching"', '"       HTPC Automatic HDR Switching"'),
    (f"{JUST}/99-bazzite-fsr4.just", "Bazzite will extract only", "This program will extract only"),
    ("usr/bin/custom-resolution-helper", "https://discord.bazzite.gg\n", f"{ISSUES}\n"),
    ("usr/bin/custom-resolution-helper", "${bold}Bazzite Portal${normal}", f"${{bold}}{APP}${{normal}}"),
    ("usr/bin/dnf", "\\aread our documentation\\e", "\\aread the documentation\\e"),
    # --- a link in the menu to Bazzite's forum, which answers questions about Bazzite
    ("usr/share/applications/discourse.desktop", "NoDisplay=false\n", "NoDisplay=true\n"),
    # --- the store's button that would lead to another system, Bazzite DX, in place of TGOS
    (SHOP, """          - id: learn-dx
            string:
              en: "Learn about Bazzite DX"
              ru: "Узнать о Bazzite DX"
              fr: "En savoir plus sur Bazzite DX"
              el: "Μάθετε για το Bazzite DX"
              de: "Mehr über Bazzite DX erfahren"
              es: "Saber Más Sobre Bazzite DX"
              it: "Scopri di più su Bazzite DX"
              pt_BR: "Saiba mais sobre o Bazzite DX"
""", ""),
]
# The store's warnings before three programs are installed, each in nine languages: every "Bazzite" of the file is TGOS in the end
SHOP_NAMES = 27
DX = re.compile(r"\n *\n((?: {12}.*\n)+)")                       # the last paragraph of a language's text in the store: it offers a change of the system to Bazzite DX

# Where people see a text of the base: programs and scripts that print something, menus, notices, settings.
SEEN = ("etc/profile.d", "etc/skel", "etc/xdg", "usr/bin", "usr/lib/systemd", "usr/lib/tuned", "usr/libexec", "usr/share/applications", "usr/share/bazzite-updater",
        "usr/share/fish/vendor_conf.d", "usr/share/polkit-1", "usr/share/ublue-os", "usr/share/yafti", SEARCH)
NAME = re.compile(r"(?<![A-Za-z])Bazzite(?![A-Za-z])")           # with a capital: small letters are names that programs use
# (file, the only words around the name that may be there; None: any, why)
KEEP = (
    ("etc/xdg/kcm-about-distrorc", "Built on Bazzite", "the credit on the page About this System"),
    ("usr/share/bazzite-updater/KAboutData_OS.json", "", "the credit on the updater's page about the system, with the names of Bazzite's makers"),
    ("usr/share/ublue-os/docs/", None, "Bazzite's handbook, which the menu entry Documentation opens"),
    ("usr/share/applications/bazzite-documentation.desktop", None, "it opens Bazzite's handbook"),
    (f"{MOTD}/template", "which TGOS is built on|som TGOS bygger på", "the credit in the greeting, on the link to Bazzite's handbook"),
    (f"{MOTD}/tips/", "TGOS is built on Bazzite|TGOS bygger på Bazzite", "the credit"),
    (PORTAL, r"handbook|Bazzite Buddy|viewing Bazzite version changes|Bazzite's own tool|^ *- id: ", "Bazzite's handbook and its check, a plugin with this name that shows Bazzite's "
     "versions, and a button's name for programs"),
    ("usr/share/yafti/locale/", None, "no program of this base reads the Portal's translation"),
    (f"{JUST}/10-update.just", "what Bazzite, which TGOS is built on", "the recipe shows Bazzite's own notes"),
    (f"{JUST}/90-bazzite-de.just", "Bazzite Breeze", "the name of Bazzite's theme"),
    (f"{JUST}/91-bazzite-decky.just", "Bazzite.Buddy", "the name of a plugin"),
    (f"{JUST}/81-bazzite-fixes.just", "'# Bazzite CEC Native mode defaults", "a remark in a settings file that the recipe writes"),
    (f"{JUST}/96-bazzite-anticheat.just", "Bazzite's (key|drivers)", "whose key signs the drivers"),
    (f"{JUST}/60-custom.just", "Bazzite's own readiness check|Epic's guide for Bazzite", "whose check it is, and the title of Epic's guide"),
    ("usr/share/polkit-1/actions/org.bazzite.", "<vendor>Bazzite</vendor>", "who made the program that asks"),
    ("usr/lib/tuned/profiles/", "with added Bazzite tweaks", "whose settings the profile holds"),
    ("usr/lib/tuned/profiles/tgos-sound-awake/script.sh", None, "a remark in TGOS's own program"),
    ("usr/libexec/luks-enable-tpm2-autounlock", None, "remarks in TGOS's own program"),
    ("usr/libexec/tgos/", None, "remarks in TGOS's own programs; tests/test_own_name.py reads what they show"),
    (f"{NEWS}/README.md", None, "a note for Bazzite's developers"),
    (f"{NEWS}/example.msg.json", None, "never shown"),
)


def edit(root: Path) -> tuple[int, list[str]]:
    """Makes the edits below `root`. Returns how many, and a line for each text that the base has in another way."""
    made, gone, changed = 0, [], set()
    release = (root / "usr/lib/os-release").read_text()
    system = dict(re.findall(r'^(TGOS_VERSION|VERSION_ID)="?([0-9.]+)"?$', release, re.M))
    system["TGOS"] = system["TGOS_VERSION"] + (" pre-release" if re.search(r'^PRETTY_NAME="TGOS [0-9.]+ pre-release ', release, re.M) else "")
    for name, old, new, *times in EDITS:
        path, old, new = root / name, old.encode(), re.sub("@([A-Z_]+)@", lambda m: system[m[1]], new).encode()
        # the look puts a program of its own in the Portal's place and takes the Portal's autostart file away: its welcome opens instead (packaging/look/install.sh)
        if name in (NVIDIA, AUTOSTART) and not path.exists() or name == PORTAL_PROGRAM and path.resolve() == (root / LOOKS_PORTAL).resolve():
            continue
        data = path.read_bytes() if path.is_file() and not path.is_symlink() else b""
        if data.count(old) != 1 and not (times == [EACH] and old in data):
            gone.append(f"/{name} has {old.decode().strip()[:80]!r} {data.count(old)} times, not {'at least ' if times else ''}once")
            continue
        if data.startswith(b"\x7fELF"):
            assert len(old) == len(new), (name, old, new)
        path.write_bytes(data.replace(old, new))
        changed.add(name)
        made += 1
    shop = root / SHOP
    text = shop.read_text() if shop.is_file() and not shop.is_symlink() else ""
    text = DX.sub(lambda m: "\n" if re.search(r"Bazzite:? DX", m[1]) else m[0], text)
    if len(NAME.findall(text)) != SHOP_NAMES or "Bazzite DX" in text:
        gone.append(f"/{SHOP} names Bazzite {len(NAME.findall(text))} times, not {SHOP_NAMES}")
    else:
        shop.write_text(NAME.sub("TGOS", text))
        changed.add(SHOP)
        made += 1
    (root / GONE).unlink(missing_ok=True)
    (root / CHANGED).parent.mkdir(parents=True, exist_ok=True)
    (root / CHANGED).write_text(NOTICE + "".join(f"/{name}\n" for name in sorted(changed)))
    return made, gone


def shown(line: str) -> bool:
    """Whether a line can reach a person: not a comment. A recipe's comment stands in the list of `ujust`, so recipes are read whole."""
    return not re.match(r"\s*(#|//|;|<!--)", line)


def remaining(root: Path) -> list[str]:
    """Every line below SEEN that shows Bazzite's name and that KEEP doesn't explain."""
    found = []
    for place in SEEN:
        for path in sorted((root / place).rglob("*")) if (root / place).is_dir() else [root / place]:
            if path.is_symlink() or not path.is_file():
                continue
            data, name = path.read_bytes(), str(path.relative_to(root))
            if b"Bazzite" not in data or name.endswith(".pyc"):
                continue
            reasons = [words for start, words, _ in KEEP if name.startswith(start)]
            if None in reasons:
                continue
            if b"\0" in data[:4096]:
                found.append(f"/{name}: a compiled file with the name in it")
                continue
            lines = data.decode(errors="replace").splitlines()
            for n, line in enumerate(lines, 1):
                # `ujust` lists a recipe with the remark right above it, and `ujust pick` with the last one, also across empty lines
                recipe = name.startswith(JUST) and line.startswith("#") and re.match(r"(\[|[a-z][\w-]*.*:(?!=))", next(filter(str.strip, lines[n:]), ""))
                if NAME.search(line) and (shown(line) or recipe) and not any(re.search(w, line) for w in reasons):
                    found.append(f"/{name}:{n}: {line.strip()[:160]}")
    return found


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", default="/", type=Path)
    root = ap.parse_args().root
    made, gone = edit(root)
    for line in gone:
        print("own-name: NOTE:", line + ": read it again, this text was not changed", file=sys.stderr)
    left = remaining(root)
    for line in left:
        print("own-name: NOTE: Bazzite's name is left in", line + ": change it, or add it to KEEP with the reason", file=sys.stderr)
    print(f"own-name: {made} texts changed, {len(gone)} not found, {len(left)} place(s) left without a reason")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
