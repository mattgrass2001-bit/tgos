"""The everyday programs (packaging/apps): what is loaded, what opens which file, what an account from before keeps, how a browser comes, and what is out of sight (D-530 to D-534)."""
import hashlib
import importlib.util
import json
import os
import re
import shutil
import struct
import subprocess
import sys
import threading
from importlib.machinery import SourceFileLoader
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest

REPO = Path(__file__).resolve().parent.parent
APPS = REPO / "packaging/apps"
FILES = APPS / "files"
LIBEXEC = FILES / "usr/libexec/tgos"


def program(path):
    sys.dont_write_bytecode = True
    loader = SourceFileLoader(re.sub(r"\W", "_", path.stem), str(path))
    module = importlib.util.module_from_spec(importlib.util.spec_from_loader(loader.name, loader))
    loader.exec_module(module)
    return module


account, browser, installer, tidy = (program(x) for x in (LIBEXEC / "apps-for-this-account", LIBEXEC / "web-browser", LIBEXEC / "open-installer", APPS / "tidy.py"))


def put(root, name, text=""):
    file = root / name
    file.parent.mkdir(parents=True, exist_ok=True)
    file.write_text(text)
    return file


def app(root, name, kinds="", more=""):
    return put(root, f"applications/{name}.desktop", f"[Desktop Entry]\nType=Application\nName={name}\nExec={name} %U\n" + (f"MimeType={kinds}\n" if kinds else "") + more)


# --- the packages
def packages():
    return [line.split("  ") for line in (APPS / "rpms.txt").read_text().splitlines() if re.match(r"[0-9a-f]{64}  ", line)]


def test_the_list_of_packages_is_whole():
    listed = packages()
    names = [place.rsplit("/", 1)[1] for _, place, _ in listed]
    assert len(listed) >= 5 and len(set(names)) == len(names) and names == sorted(names)
    assert all(re.fullmatch(r"(releases|updates)/\d+/Everything/x86_64/(os/)?Packages/\w/[\w.+~^-]+\.(x86_64|noarch)\.rpm", place) for _, place, _ in listed)
    assert all(re.fullmatch(r"[\w.+-]+/[\w.+~^]+/[\w.+~^]+\.fc\d+", build) for _, _, build in listed), "the build server's place, for the day when the mirror has a newer package"
    chosen = re.search(r"PROGRAMS=\(([^)]*)\)", (APPS / "choose.sh").read_text())[1].split()
    assert [x for x in chosen if not any(re.match(re.escape(x) + r"-\d", n) for n in names)] == []


def test_the_list_was_made_for_the_base_of_today():
    base = re.search(r"Bazzite (\S+), kernel", (REPO / "lab/bases.sh").read_text())[1]
    assert re.search(r"(?m)^base (\S+) key [0-9a-f]{8}$", (APPS / "rpms.txt").read_text())[1] == base, "a new base: run packaging/apps/choose.sh in a container of it"


def test_a_changed_package_is_not_installed(tmp_path):
    for name in "packages.sh", "rpms.txt":
        shutil.copy(APPS / name, tmp_path)
    run = subprocess.run(["bash", tmp_path / "packages.sh"], capture_output=True, text=True)
    assert run.returncode == 1 and "fetch.sh brings them" in run.stderr
    for _, place, _ in packages():
        put(tmp_path, "rpms/" + place.rsplit("/", 1)[1], "not Fedora's")
    run = subprocess.run(["bash", tmp_path / "packages.sh"], capture_output=True, text=True)
    assert run.returncode == 1 and "not the packages of rpms.txt" in run.stderr


def an_rpm(signature: bytes) -> bytes:
    """As rpm writes one: 96 bytes in front, the signature's part up to the next 8 bytes, and the package itself."""
    part = b"\x8e\xad\xe8\x01\0\0\0\0" + struct.pack(">II", 1, len(signature)) + b"i" * 16 + signature
    return b"L" * 96 + part + b"\0" * (-len(part) % 8) + b"the package"


@pytest.mark.parametrize("mirror, server, says", [
    ("has it", "", ""), ("", "has it", ""), ("another", "has it", ""), ("", "", "Fedora no longer has koko-1-2.fc45.x86_64.rpm. Write the list anew"), ("", "another", "has another koko-1-2.fc45.x86_64.rpm than rpms.txt says"),
    ("no answer", "", "linux/updates/45/Everything/x86_64/Packages/k/koko-1-2.fc45.x86_64.rpm can't be reached"), ("no answer", "no answer", "can't be reached (HTTP 000)")])
def test_a_package_comes_from_the_mirror_or_from_the_build_that_made_it(mirror, server, says, tmp_path):
    """The mirror drops a package on the day of its next update. The build server has it without a signature, and the signature beside it."""
    whole = an_rpm(b"Fedora's signature")
    place, build, name = "updates/45/Everything/x86_64/Packages/k/koko-1-2.fc45.x86_64.rpm", "photos/1/2.fc45", "koko-1-2.fc45.x86_64.rpm"
    shutil.copy(APPS / "fetch.sh", tmp_path)
    put(tmp_path, "rpms.txt", f"# a list\nbase 45.1 key 0123abcd\n{hashlib.sha256(whole).hexdigest()}  {place}  {build}\n")
    put(tmp_path, "rpms/of-an-older-list.rpm", "x")
    server_has = {"has it": an_rpm(b""), "another": an_rpm(b"") + b"!"}
    for address, state, data in ((place, mirror, {"has it": whole, "another": b"x"}), (f"{build}/x86_64/{name}", server, server_has), (f"{build}/data/sigcache/0123abcd/x86_64/{name}.sig", server, dict.fromkeys(server_has, whole[96:-11]))):
        if state:
            put(tmp_path, f"net/{address}").write_bytes(data.get(state, b"000"))
    put(tmp_path, "bin/curl", f"""#!/bin/sh
while [ $# -gt 1 ]; do [ "$1" = --output ] && out=$2; shift; done
f={tmp_path}/net/${{1#https://*/linux/}}; f=${{f#*https://kojipkgs.fedoraproject.org/packages/}}; case $f in /*) ;; *) f={tmp_path}/net/$f;; esac
[ -e "$f" ] || {{ printf 404; exit 22; }}
[ "$(head -c 4 "$f")" != 000 ] || {{ printf 000; exit 7; }}
cp "$f" "$out"; printf 200
""").chmod(0o755)
    run = subprocess.run(["bash", tmp_path / "fetch.sh"], capture_output=True, text=True, env={**os.environ, "PATH": f"{tmp_path}/bin:{os.environ['PATH']}"})
    assert (run.returncode, run.stderr.count("\n")) == ((1, 1) if says else (0, 0)) and says in run.stderr, run.stderr
    assert [(x.name, x.read_bytes()) for x in (tmp_path / "rpms").iterdir() if says == "" or x.name == name] == ([] if says else [(name, whole)]), "nothing half, and nothing of an older list"


# --- which program opens what
def defaults():
    return account.group((FILES / "etc/xdg/kde-mimeapps.list").read_text(), "Default Applications")


def test_every_everyday_file_has_its_program():
    said = defaults()
    for kind, program_ in {"image/jpeg": "org.kde.koko", "image/png": "org.kde.koko", "image/webp": "org.kde.koko", "video/mp4": "org.kde.haruna", "video/matroska": "org.kde.haruna", "audio/mpeg": "org.kde.elisa",
                           "audio/flac": "org.kde.elisa", "application/pdf": "org.kde.okular", "text/plain": "org.kde.kwrite", "application/x-rpm": "zz.tgos.Installer"}.items():
        assert said[kind] == [program_ + ".desktop"], kind
    lines = [x for x in (FILES / "etc/xdg/kde-mimeapps.list").read_text().splitlines() if "=" in x and not x.startswith("#")]
    assert len(lines) == len(said), "a kind of file stands there twice, and only one line counts"
    assert not [k for k in said if "scheme-handler" in k or k == "text/html"], "a browser that somebody installs has to become the default by itself"


def test_what_is_pinned_is_there_and_in_sight():
    """The start menu's pinned programs and the bar. Kate is out of sight, KWrite is Text Editor, and the browser's place shows whichever browser there is."""
    look = REPO / "packaging/look"
    menu = re.search(r"<default>(preferred:[^<]*)<", (look / "files/usr/share/plasma/plasmoids/org.kde.plasma.kickoff/contents/config/main.xml").read_text())[1].split(",")
    bar = re.findall(r'"((?:preferred|applications):[^"]+)"', (look / "files/usr/share/plasma/layout-templates/org.tgos.bar/contents/layout.js").read_text())
    names = [x.removeprefix("applications:").removesuffix(".desktop") for x in menu + bar]
    assert not set(names) & {*program(look / "names.py").HIDDEN, *tidy.PROGRAMS, "org.kde.kate"}, "a pinned program that All apps does not show"
    assert {"org.kde.koko", "org.kde.haruna", "org.kde.elisa", "org.kde.kalk"} <= set(names)
    assert [x for x in names if "irefox" in x or "tgos.Browser" in x] == [], "a second place for the browser"


def test_pdf_viewer_has_a_gray_page_around_the_paper_in_every_new_account():
    """Okular reads this file from the home alone, so /etc/xdg would do nothing."""
    text = (FILES / "etc/skel/.config/okularpartrc").read_text()
    assert "UseCustomBackgroundColor=true" in text and re.search(r"(?m)^BackgroundColor=\d+,\d+,\d+$", text) and not list(FILES.glob("etc/xdg/okularpartrc"))


def test_our_stand_ins_come_after_every_other_program():
    """KDE goes by the alphabet where nothing else decides, so a browser or Bottles, once installed, is asked first."""
    ours = sorted(x.name for x in (FILES / "usr/share/applications").glob("*.desktop"))
    assert ours == ["zz.tgos.Browser.desktop", "zz.tgos.Installer.desktop"]
    for name in ours:
        text = (FILES / "usr/share/applications" / name).read_text()
        assert re.search(r"(?m)^NoDisplay=true$", text)
        assert re.search(r"(?m)^Exec=(\S+)", text)[1].removeprefix("/usr/libexec/tgos/") in {x.name for x in LIBEXEC.iterdir()}
    assert "portable-executable" not in re.search(r"(?m)^MimeType=.*", text)[0], "KDE takes the narrower kind first, and Bottles names the wider one"


# --- an account from before
@pytest.fixture
def pc(tmp_path, monkeypatch):
    """A PC with TGOS's programs in /usr, and an account."""
    share, home = tmp_path / "usr/share", tmp_path / "home"
    app(share, "org.kde.koko", "image/jpeg;image/png;")
    app(share, "org.kde.haruna", "video/mp4;")
    app(share, "org.kde.elisa", "audio/flac;")
    app(share, "org.kde.okular", "")
    put(share, "mime/aliases", "audio/x-flac audio/flac\n")
    (home / ".config").mkdir(parents=True)
    monkeypatch.setenv("XDG_CONFIG_DIRS", str(tmp_path / "etc/xdg"))
    monkeypatch.setattr(account, "LIST", put(tmp_path, "etc/xdg/kde-mimeapps.list", "[Default Applications]\nimage/jpeg=org.kde.koko.desktop\nvideo/mp4=org.kde.haruna.desktop\naudio/flac=org.kde.elisa.desktop\n"))
    monkeypatch.setattr(account, "first_administrator", lambda: True)
    ran = []
    monkeypatch.setattr(account.subprocess, "run", lambda words, **_: ran.append([str(w) for w in words]))

    class PC:
        flatpak, config, calls = tmp_path / "flatpak/share", home / ".config", ran

        def signs_in(self, old):
            if old:
                put(self.config, "plasma-org.kde.plasma.desktop-appletsrc")
            return account.main(self.config, [home / ".local/share", self.flatpak, share])
    return PC()


def test_an_account_from_before_keeps_the_programs_that_opened_its_files(pc):
    app(pc.flatpak, "org.videolan.VLC", "video/mp4;audio/x-flac;")
    app(pc.flatpak, "org.gnome.Loupe", "image/jpeg;")
    own = put(pc.config, "mimeapps.list", "[Added Associations]\nimage/jpeg=org.gimp.GIMP.desktop;\n\n[Default Applications]\ntext/plain=org.kde.kate.desktop\n")
    assert "2 kinds" in pc.signs_in(old=True)
    said = account.group(own.read_text(), "Default Applications")
    assert said == {"video/mp4": ["org.videolan.VLC.desktop"], "audio/flac": ["org.videolan.VLC.desktop"], "text/plain": ["org.kde.kate.desktop"]}, "the choice for JPEG is somebody's own"
    assert "image/jpeg=org.gimp.GIMP.desktop;" in own.read_text()
    before = own.read_text()
    assert "nothing to keep" in pc.signs_in(old=True) and own.read_text() == before


def test_who_has_used_kate_keeps_it(pc, tmp_path):
    """The same editor with fewer buttons takes the text files. Who never opened Kate sees no difference, and its file with NoDisplay would leave the others without a way to it."""
    share = tmp_path / "usr/share"
    account.LIST.write_text(account.LIST.read_text() + "text/plain=org.kde.kwrite.desktop\ntext/markdown=org.kde.kwrite.desktop\n")
    put(share, "applications/kde-mimeapps.list", "[Default Applications]\ntext/plain=org.kde.kate.desktop;org.kde.kwrite.desktop\n")
    app(share, "org.kde.kate", "text/plain;text/markdown;", "NoDisplay=true\n")
    app(share, "org.kde.kwrite", "text/plain;text/markdown;")
    copy, own = tmp_path / "home/.local/share/applications/org.kde.kate.desktop", pc.config / "mimeapps.list"
    pc.signs_in(old=True)
    assert not copy.exists() and "text/" not in (own.read_text() if own.exists() else "")
    put(pc.config, "katerc", "[General]\n")
    pc.signs_in(old=True)
    assert "text/plain=org.kde.kate.desktop;" in own.read_text() and "text/markdown=org.kde.kate.desktop;" in own.read_text()
    assert copy.read_text() == (share / "applications/org.kde.kate.desktop").read_text().replace("NoDisplay=true\n", "")
    own.unlink()
    app(share, "com.visualstudio.code", "text/plain;")
    put(pc.config, "mimeapps.list", "[Default Applications]\ntext/plain=com.visualstudio.code.desktop\n")
    pc.signs_in(old=True)
    assert "text/plain=org.kde.kate" not in own.read_text(), "what somebody chose stays"


def test_an_account_from_before_without_such_programs_gets_ours_and_no_browser(pc):
    assert "nothing to keep" in pc.signs_in(old=True)
    assert not (pc.config / "mimeapps.list").exists() and not (pc.config / "tgos/browser-wanted").exists() and pc.calls == []


def test_an_account_with_two_activities_keeps_their_settings_page(pc):
    put(pc.config, "kactivitymanagerdrc", "[activities]\n0a=Default\n[activities-icons]\n0a=x\n0b=y\n")
    pc.signs_in(old=True)
    assert pc.calls == []
    put(pc.config, "kactivitymanagerdrc", "[activities]\n0a=Default\n0b=Work\n")
    pc.signs_in(old=True)
    assert [x[-2:] for x in pc.calls] == [["kcm_activities", "true"]]


def test_an_account_that_uses_a_hidden_look_or_its_colors_gets_them_as_its_own(pc, tmp_path):
    """KDE applies only what it lists. With Vapor for the night and its colors out of sight, the panel turned dark and the windows stayed light (the review of 2026-12-24)."""
    share, own = tmp_path / "usr/share", pc.config.parent / ".local/share"
    for look, colors in ("com.valve.vapor.desktop", "Vapor"), ("org.kde.oxygen", "Oxygen"), ("org.kde.air", "Air"):
        put(share, f"plasma/look-and-feel/{look}/metadata.json", "{}")
        put(share, f"plasma/look-and-feel/{look}/contents/defaults", f"[kdeglobals][General]\nColorScheme={colors}\n")
        put(share, f"color-schemes/{colors}.colors", colors)
    put(share, "color-schemes/VGUI.colors", "VGUI")
    tidy.looks(tmp_path)
    assert not (share / "color-schemes/Vapor.colors").exists()
    put(pc.config, "kdeglobals", "[General]\nColorScheme=VGUI\n\n[KDE]\nAutomaticLookAndFeel=true\nDefaultDarkLookAndFeel=com.valve.vapor.desktop\nDefaultLightLookAndFeel=org.kde.breeze.desktop\nLookAndFeelPackage=../../x\n")
    assert "it keeps com.valve.vapor.desktop, VGUI, Vapor" in pc.signs_in(old=True)
    assert {str(x.relative_to(own)) for x in own.rglob("*") if x.is_file()} == {
        "plasma/look-and-feel/com.valve.vapor.desktop/metadata.json", "plasma/look-and-feel/com.valve.vapor.desktop/contents/defaults", "color-schemes/Vapor.colors", "color-schemes/VGUI.colors"}
    assert "nothing to keep" in pc.signs_in(old=True)


@pytest.mark.parametrize("first, there, wants", [(True, "", True), (False, "", False), (True, "org.mozilla.firefox", False)])
def test_only_the_first_account_of_a_new_pc_asks_for_a_browser(pc, monkeypatch, first, there, wants):
    monkeypatch.setattr(account, "first_administrator", lambda: first)
    if there:
        app(pc.flatpak, there, "text/html;x-scheme-handler/http;x-scheme-handler/https;")
    pc.signs_in(old=False)
    assert (pc.config / "tgos/browser-wanted").exists() == wants


# --- the browser
def test_what_counts_as_a_browser(tmp_path):
    app(tmp_path, "zz.tgos.Browser", "x-scheme-handler/http;x-scheme-handler/https;")
    app(tmp_path, "org.kde.kate", "text/html;")
    app(tmp_path, "removed", "x-scheme-handler/https;", "Hidden=true\n")
    app(tmp_path, "mail", "x-scheme-handler/mailto;x-scheme-handler/httpsomething;")
    (tmp_path / "applications/gone.desktop").symlink_to(tmp_path / "nowhere")
    assert browser.browsers([tmp_path]) == []
    app(tmp_path, "com.brave.Browser", "text/html;x-scheme-handler/http;x-scheme-handler/https;")
    app(tmp_path, "last", "x-scheme-handler/https")
    assert browser.browsers([tmp_path, tmp_path / "none"]) == ["com.brave.Browser.desktop", "last.desktop"]


def test_the_size_of_the_download_counts_the_driver_for_nvidia(monkeypatch):
    for there, size in (False, "700 MB"), (True, "1.1 GB"):
        monkeypatch.setattr(Path, "exists", lambda self, there=there: there and str(self) == "/sys/module/nvidia/version")
        assert browser.most() == size


def test_nothing_is_loaded_over_a_metered_connection_without_a_press():
    assert {(c, m, a): browser.next_page(c, m, a) for c in ("none", "portal", "full") for m in (True, False) for a in (True, False)} == {
        ("none", True, True): "offline", ("none", True, False): "offline", ("none", False, True): "offline", ("none", False, False): "offline",
        ("portal", True, True): "portal", ("portal", True, False): "portal", ("portal", False, True): "portal", ("portal", False, False): "portal",
        ("full", True, True): "getting", ("full", True, False): "metered", ("full", False, True): "getting", ("full", False, False): "getting"}


def test_a_download_that_fails_by_itself_is_tried_again_later_and_not_for_ever(tmp_path):
    mark, now, tries = put(tmp_path, "browser-wanted"), 1_000_000.0, []
    assert browser.its_turn(mark, now)
    while mark.exists():
        browser.failed_by_itself(mark, now)
        if mark.exists():
            assert not browser.its_turn(mark, now + 60)
            wait = mark.stat().st_mtime - now
            assert browser.its_turn(mark, now + wait + 1)
            assert browser.its_turn(mark, now - 30 * 86400), "a clock that was set back must not stop it for weeks"
            tries.append(round(wait / 60))
            now += wait + 1
    assert tries == [5, 15, 45, 135, 405, 1215, 3645]
    assert not browser.its_turn(mark, now)


def test_the_bar_of_the_download_never_goes_back():
    share = browser.Share({"app/org.mozilla.firefox/x86_64/stable": 130, "runtime/org.freedesktop.Platform/x86_64/25.08": 260, "runtime/org.freedesktop.Platform.Locale/x86_64/25.08": 5000})
    steps = [share.at(*x) for x in (("runtime/org.freedesktop.Platform/x86_64/25.08", 50), ("runtime/org.freedesktop.Platform/x86_64/25.08", 100), ("runtime/org.freedesktop.Platform/x86_64/25.08", 20),
                                    ("runtime/org.freedesktop.Platform.Locale/x86_64/25.08", 100), ("app/org.mozilla.firefox/x86_64/stable", 130))]
    assert steps == sorted(steps) and steps[1] > 0.5 and steps[-1] == 1
    assert browser.Share({}).at("x", 50) == 0


def test_why_a_download_failed_is_said_in_one_line():
    assert "disk is full" in browser.reason("g-io-error-quark", 12, "No space left on device")
    assert "administrator" in browser.reason("g-dbus-error-quark", 9, "GDBus.Error:org.freedesktop.DBus.Error.AccessDenied: Flatpak system operation Deploy not allowed for user")
    assert "connection" in browser.reason("g-resolver-error-quark", 1, "Error resolving “dl.flathub.org”: Name or service not known")


def test_the_browser_is_only_brought_while_it_is_wanted():
    for kind in "service", "timer":
        assert "ConditionPathExists=%E/tgos/browser-wanted" in (FILES / f"usr/lib/systemd/user/tgos-browser.{kind}").read_text()
    link = FILES / "usr/lib/systemd/user/graphical-session.target.wants/tgos-browser.timer"
    assert link.is_symlink() and link.resolve() == (FILES / "usr/lib/systemd/user/tgos-browser.timer").resolve()


# --- an installer of another system
GAMES = [{"title": "VALORANT", "status": "blocked_proprietary_os_dependency"}, {"title": "PUBG: BATTLEGROUNDS", "other_names": ["PUBG"], "status": "supported_pending_vendor_opt_in"},
         {"title": "League of Legends", "aliases": ["LoL"], "status": "blocked_proprietary_os_dependency"}]


@pytest.mark.parametrize("name, title, button", [
    ("SteamSetup.exe", "Steam is already here", ("app", "steam.desktop")),
    ("steam_latest.deb", "Steam is already here", ("app", "steam.desktop")),
    ("steam.deb", "Steam is already here", ("app", "steam.desktop")),
    ("SteamTools-1.2.exe", "This app is for Windows", ("search", "SteamTools")),
    ("lutris_0.5.19_all.deb", "Lutris is already here", ("app", installer.LUTRIS)),
    ("EpicInstaller-18.6.0.msi", "Play your Epic games with Heroic", ("store", installer.HEROIC)),
    ("EpicPen.exe", "This app is for Windows", ("search", "EpicPen")),
    ("GOG_Galaxy_2.0.exe", "Play your GOG games with Heroic", ("store", installer.HEROIC)),
    ("Heroic-2.18.0-linux-amd64.deb", "Heroic is in the Store", ("store", installer.HEROIC)),
    ("Battle.net-Setup.exe", "Get Battle.net through Lutris", ("app", installer.LUTRIS)),
    ("EAappInstaller.exe", "Get the EA app through Lutris", ("app", installer.LUTRIS)),
    ("GeForceNOW-release.exe", "GeForce NOW has a version for Linux", ("web", "https://www.nvidia.com/en-us/geforce-now/download/")),
    ("google-chrome-stable_current_amd64.deb", "Chrome is in the Store", ("store", "com.google.Chrome")),
    ("DiscordSetup.exe", "Discord is in the Store", ("store", "com.discordapp.Discord")),
    ("TeamSpeak3-Client-win64-3.6.2.exe", "TeamSpeak 3 is in the Store", ("store", "com.teamspeak.TeamSpeak3")),
    ("MicrosoftEdgeSetup.exe", "Edge is in the Store", ("store", "com.microsoft.Edge")),
    ("MinecraftInstaller.exe", "Minecraft is in the Store", ("store", "com.mojang.Minecraft")),
    ("MinecraftDungeons.exe", "This app is for Windows", ("search", "MinecraftDungeons")),
    ("RobloxStudioInstaller.exe", "Roblox Studio is in the Store", ("store", "org.vinegarhq.Vinegar")),
    ("VSCodeUserSetup-x64-1.99.exe", "Visual Studio Code is in the Store", ("store", "com.visualstudio.code")),
    ("NVIDIA_app_v11.exe", "TGOS brings this itself", None),
    ("610.12-desktop-win10-win11-64bit-international-dch-whql.exe", "TGOS brings this itself", None),
    ("VC_redist.x64.exe", "TGOS brings this itself", None),
    ("Letter to Bob.DOCX", "LibreOffice opens this file", ("store", "org.libreoffice.LibreOffice")),
    ("budget.xlsm", "LibreOffice opens this file", ("store", "org.libreoffice.LibreOffice")),
    ("a letter without an ending", "LibreOffice opens this file", ("store", "org.libreoffice.LibreOffice")),
    ("d3d11.dll", "This file belongs to a Windows app", None),
    ("Acme-Setup-1.2.3-x64.exe", "This app is for Windows", ("search", "Acme")),
    ("CoolReader-1.0-1.fc45.x86_64.rpm", "This app is made for a different Linux", ("search", "CoolReader")),
    ("Setup.exe", "This app is for Windows", ("app", installer.STORE)),
    ("operation7.exe", "This app is for Windows", ("search", "operation7")),
    ("ZoomIt64.exe", "This app is for Windows", ("search", "ZoomIt64")),
    ("nvidiaProfileInspector.exe", "This app is for Windows", ("search", "nvidiaProfileInspector")),
    ("Setup (1).EXE", "This app is for Windows", ("app", installer.STORE)),
    ("Install VALORANT.exe", "VALORANT needs Windows", ("games", "")),
    ("Install League of Legends na.exe", "League of Legends needs Windows", ("games", "")),
    ("PUBG-Installer.exe", "PUBG: BATTLEGROUNDS isn't open to Linux yet", ("games", "")),
    ("LoLicon.exe", "This app is for Windows", ("search", "LoLicon")),
    ("", "Apps come from the Store", ("app", installer.STORE)),
])
def test_what_an_installer_is_answered(name, title, button):
    said = installer.answer(name, lambda: GAMES)
    assert said["title"] == title and (said["main"] and said["main"][1:]) == button
    assert said["text"].endswith(".") and len(said["text"]) < 230 and (said["main"] is None or len(said["main"][0]) < 60)


def test_the_list_of_games_is_the_one_of_tgos(monkeypatch):
    monkeypatch.setattr(installer, "GAMES", str(REPO / "src"))
    found = installer.games_of_tgos()
    assert "VALORANT" in {g["title"] for g in found} and len(found) > 20
    assert installer.answer("VALORANT.exe", lambda: found)["title"] == "VALORANT needs Windows"
    monkeypatch.setattr(sys, "path", [x for x in sys.path if not x.endswith("/src")])
    monkeypatch.setattr(installer, "GAMES", "/nowhere")
    for name in [x for x in sys.modules if x.partition(".")[0] == "tgos"]:
        monkeypatch.delitem(sys.modules, name)
    assert installer.games_of_tgos() == [], "without the list the window still opens"


def test_no_answer_leads_to_an_app_that_the_store_hides():
    """Bazzite's Store leaves out what is in the system already; a page of it stays empty."""
    ids = {where.rstrip("!") for _, _, where in installer.KNOWN if not where.startswith("https:")}
    assert not ids & {"com.valvesoftware.Steam", "net.lutris.Lutris", "org.kde.dolphin", "org.kde.kate", "org.kde.kwrite", "org.kde.ark", "org.kde.konsole"}
    assert "best here" in installer.answer("code_1.99_amd64.deb")["text"], "the Store itself says that this one runs better from elsewhere"


def test_the_name_of_a_file_comes_out_of_a_path_and_out_of_an_address():
    assert installer.file_name("/home/me/Downloads/A b.exe") == "A b.exe" == installer.file_name("file:///home/me/Downloads/A%20b.exe")
    assert installer.file_name("/home/me/100%25 real.exe") == "100%25 real.exe"


# --- what is out of sight
GROUP = tidy.RESTRICTIONS


@pytest.fixture
def base(tmp_path):
    """The parts of the base that tidy.py changes, in the form that they have there."""
    share = tmp_path / "usr/share"
    for name in tidy.PROGRAMS:
        app(share, name, "text/plain;", "NoDisplay=false\n\n[Desktop Action new]\nName=New\nNoDisplay=no\n")
    for name in tidy.PAGES:
        put(tmp_path, f"usr/lib64/qt6/plugins/plasma/kcms/systemsettings/{name}.so")
    for name in (*tidy.LOOKS, "org.kde.breeze.desktop"):
        put(share, f"plasma/look-and-feel/{name}/metadata.json", "{}")
        put(share, f"plasma/look-and-feel/{name}/contents/defaults")
    for name in (*tidy.PLASMA_STYLES, "default"):
        put(share, f"plasma/desktoptheme/{name}/metadata.json", json.dumps({"KPlugin": {"Name": name}, "X-Plasma-API": "6.0"}))
    for name in (*tidy.COLORS, "BreezeDark"):
        put(share, f"color-schemes/{name}.colors")
    for name in tidy.ICONS:
        put(share, f"icons/{name}/index.theme", "[Icon Theme]\nName=x\n\n[16x16]\nSize=16\n")
    put(share, "sounds/oxygen/index.theme", "[Sound Theme]\nName=Oxygen\n")
    for name in tidy.STYLES:
        put(share, f"kstyle/themes/{name}.themerc", "[Misc]\nName=Oxygen\n[KDE]\nWidgetStyle=Oxygen\n")
    put(tmp_path, "etc/xdg/kdeglobals", f"[KDE]\nSingleClick=false\n\n[{GROUP}][$i]\nkcm_updates=false\n\n[General]\nfont=x\n\n[{GROUP}][$i]\nkcm_gamecontroller=false")
    return tmp_path


def test_nothing_that_is_hidden_is_gone(base, capsys):
    tidy.main(base)
    assert capsys.readouterr().out == "", "it found all of its places"
    share = base / "usr/share"
    for name in tidy.PROGRAMS:
        text = (share / f"applications/{name}.desktop").read_text()
        assert text.count("NoDisplay=true\n") == 1 and "NoDisplay=false" not in text and "NoDisplay=no\n" in text and "MimeType=text/plain;" in text
    listed = {x.parent.name for x in share.glob("plasma/*/*/metadata.json")}
    assert listed == {"org.kde.breeze.desktop", "default"} and all((share / f"plasma/look-and-feel/{x}/contents/defaults").exists() for x in tidy.LOOKS)
    assert [x.name for x in share.glob("color-schemes/*.colors")] == ["BreezeDark.colors"]
    assert (share / "plasma/desktoptheme/air/metadata.desktop").read_text() == "[Desktop Entry]\nName=air\nNoDisplay=true\nX-Plasma-API=6.0\n"
    assert (share / "icons/oxygen/index.theme").read_text() == "[Icon Theme]\nHidden=true\nName=x\n\n[16x16]\nSize=16\n"
    assert (share / "kstyle/themes/oxygen.themerc").read_text().endswith("[Desktop Entry]\nHidden=true\n")
    assert (share / "kde-settings/kde-profile/default/xdg/kded5rc").read_text() == "[Module-donationmessage]\nautoload=false\n"


def test_an_account_can_take_a_page_of_settings_back_but_not_the_two_of_the_base(base):
    tidy.main(base)
    text = (base / "etc/xdg/kdeglobals").read_text()
    assert f"[{GROUP}][$i]" not in text and "kcm_updates[$i]=false\n" in text and "kcm_gamecontroller[$i]=false\n" in text
    assert re.findall(r"(?m)^(kcm_\w+)=false$", text) == list(tidy.PAGES) and "[KDE]\nSingleClick=false\n" in text and "[General]\nfont=x\n" in text


def test_a_second_run_changes_nothing(base):
    tidy.main(base)
    once = {x: x.read_bytes() for x in base.rglob("*") if x.is_file()}
    tidy.main(base)
    assert once == {x: x.read_bytes() for x in base.rglob("*") if x.is_file()}


def test_a_base_without_these_things_is_told_of_and_does_not_stop_the_build(tmp_path, capsys):
    tidy.main(tmp_path)
    said = capsys.readouterr().out.splitlines()
    assert len(said) == len(tidy.PROGRAMS) + len(tidy.PAGES) + len(tidy.LOOKS) + len(tidy.PLASMA_STYLES) + len(tidy.COLORS) + len(tidy.ICONS) + 1 + len(tidy.STYLES) and all("NOTE" in x for x in said)


# --- before the desktop starts
ENV = FILES / "etc/xdg/plasma-workspace/env"
IBUS = "/usr/share/applications/org.freedesktop.IBus.Panel.Wayland.Gtk3.desktop"


@pytest.fixture
def typing(tmp_path):
    """tgos-typing.sh in the shell that startplasma uses, with a kwriteconfig6 that writes like KDE's."""
    config, ibus = tmp_path / ".config", put(tmp_path, "ibus.desktop")
    put(tmp_path, "bin/kwriteconfig6", f"""#!{sys.executable}
import sys
import threading
from types import SimpleNamespace
from pathlib import Path
file, key, value = Path(sys.argv[2]), sys.argv[6], sys.argv[7]
lines = [x for x in (file.read_text().splitlines() if file.exists() else []) if not x.startswith(key)]
if "[Wayland]" not in lines: lines.append("[Wayland]")
lines.insert(lines.index("[Wayland]") + 1, key + "=" + value)
file.write_text("\\n".join(lines) + "\\n")
""").chmod(0o755)
    put(tmp_path, "bin/gsettings", f'''#!/bin/sh
[ "$1 $2 $3" = "get org.freedesktop.ibus.general preload-engines" ] && {{ cat "{tmp_path}/engines" 2>/dev/null || echo "@as []"; }}
[ "$1 $2 $3" = "set org.freedesktop.ibus.general preload-engines" ] && echo "$4" > "{tmp_path}/engines"
''').chmod(0o755)
    script = put(tmp_path, "typing.sh", (ENV / "tgos-typing.sh").read_text().replace(IBUS, str(ibus)))
    assert str(ibus) in script.read_text()

    def run(language, kwinrc=None, locale=None):
        if kwinrc is not None:
            put(config, "kwinrc", kwinrc)
        if locale is not None:
            put(config, "plasma-localerc", locale)
        done = subprocess.run(["sh", "-c", f'. "{script}"; echo "${{XMODIFIERS:-}}"; command -v tgos_typing | wc -l'], capture_output=True, text=True,
                              env={"HOME": str(tmp_path), "PATH": f"{tmp_path}/bin:/usr/bin:/bin", "LANG": language})
        words, left = done.stdout.splitlines()
        assert done.stderr == "" and left == "0"
        file = config / "kwinrc"
        chosen = re.findall(r"(?m)^InputMethod(?:\[\$e\])?=(.*)$", file.read_text()) if file.exists() else []
        return ["ibus" if x == str(ibus) else x for x in chosen], words
    return run


@pytest.mark.parametrize("language", ["ja_JP.UTF-8", "ko_KR.UTF-8", "zh_CN.UTF-8", "zh_TW.UTF-8"])
def test_an_account_in_a_language_that_needs_it_gets_ibus(typing, language):
    assert typing(language) == (["ibus"], "@im=ibus")


def test_every_other_account_is_left_alone(typing):
    assert typing("en_US.UTF-8") == ([], "") == typing("jam_JM.UTF-8") == typing("kok_IN")


def test_the_language_of_the_account_counts_and_not_that_of_the_pc(typing):
    assert typing("ja_JP.UTF-8", locale="[Formats]\nLANG=de_DE.UTF-8\n") == ([], "")
    assert typing("en_US.UTF-8", locale="[Translations]\nLANGUAGE=ko\n[Formats]\nLANG=ko_KR.UTF-8\n") == (["ibus"], "@im=ibus")


def test_what_somebody_chose_for_typing_stays(typing, tmp_path):
    other = put(tmp_path, "other.desktop")
    assert typing("ja_JP.UTF-8", f"[Wayland]\nInputMethod={other}\n") == ([str(other)], "")
    (tmp_path / ".config/tgos/typing-ja").unlink()
    assert typing("ja_JP.UTF-8", "[Wayland]\nInputMethod=\n") == ([""], ""), "an empty line is KDE's word for none"
    (tmp_path / ".config/tgos/typing-ja").unlink()
    assert typing("ja_JP.UTF-8", "[Wayland]\nInputMethod[$e]=/usr/share/applications/org.fcitx.gone.desktop\n") == (["ibus"], "@im=ibus")
    assert typing("ja_JP.UTF-8", "[Windows]\nPlacement=Smart\n") == ([], ""), "it was set once, and somebody took it out again"


def test_a_language_that_the_account_gets_later_can_be_typed_too(typing, tmp_path):
    engines = tmp_path / "engines"
    typing("ja_JP.UTF-8")
    assert not engines.exists(), "IBus writes its first list itself"
    engines.write_text("['xkb:us::eng', 'anthy']\n")
    for language, engine in ("ko_KR.UTF-8", "hangul"), ("zh_CN.UTF-8", "libpinyin"):
        typing(language)
        assert engines.read_text().strip().endswith(f", '{engine}']")
    engines.write_text("['xkb:us::eng']\n")
    typing("ko_KR.UTF-8")
    assert engines.read_text() == "['xkb:us::eng']\n", "somebody took it out"


def test_the_first_sign_in_is_tried_three_times_at_most(tmp_path):
    calls = tmp_path / "calls"
    tool = put(tmp_path, "tool", f"#!/bin/sh\necho x >> {calls}\nexit $(cat {tmp_path}/code)\n")
    tool.chmod(0o755)
    put(tmp_path, "bin/logger", "#!/bin/sh\n").chmod(0o755)
    script = put(tmp_path, "apps.sh", (ENV / "tgos-apps.sh").read_text().replace("/usr/libexec/tgos/apps-for-this-account", str(tool)))
    env = {"HOME": str(tmp_path), "PATH": f"{tmp_path}/bin:{os.environ['PATH']}"}
    for code, runs in (("1", 3), ("0", 1)):
        put(tmp_path, "code", code)
        for _ in range(5):
            assert subprocess.run(["sh", "-euc", f'. "{script}"; echo on'], env=env, capture_output=True, text=True).stdout == "on\n"
        assert calls.read_text().count("x") == runs
        calls.unlink()
        shutil.rmtree(tmp_path / ".config")


# --- the two windows, with a stand-in for GTK, NetworkManager and Flatpak
class Net:
    """What Gio.NetworkMonitor says of the network."""
    word, there, metered = "FULL", True, False

    def __init__(self):
        self.tells = []

    def connect(self, _signal, what):
        self.tells.append(what)

    def get_connectivity(self):
        return self.word

    def get_network_available(self):
        return self.there

    def get_network_metered(self):
        return self.metered

    def turns(self, word, there=True, metered=False):
        self.word, self.there, self.metered = word, there, metered
        for tell in self.tells:
            tell()


class FlatpakError(Exception):
    def __init__(self, message="", already=False):
        super().__init__(message)
        self.domain, self.code, self.message, self.already = "flatpak-error-quark", 0, message, already

    def matches(self, *_):
        return self.already


@pytest.fixture
def desktop(monkeypatch, tmp_path):
    """Runs main() of one of the two programs. The program's own steps are real; the windows, the network and Flatpak only write down what is asked of them."""
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / ".config"))
    for name in "XDG_DATA_HOME", "XDG_DATA_DIRS":
        monkeypatch.delenv(name, raising=False)

    class Desktop:
        net, ran, opened, threads, transactions, launched_app, pages, page, closed, checks = Net(), [], [], [], [], None, {}, None, 0, 0
        apps = {"org.kde.ark.desktop", "io.github.kolunmi.Bazaar.desktop", "net.lutris.Lutris.desktop", "steam.desktop"}

        def start(self, module, *words):
            """A second start reaches the program that runs already, as D-Bus does it."""
            if self.launched_app is None or self.launched_app.over:
                module.main([str(module.__file__)])
            line = SimpleNamespace(get_arguments=lambda: ["web-browser", *words])
            self.launched_app.do_command_line(line)
            return self.launched_app

        def press(self, word):
            """A press on the button of the page in sight."""
            (action,) = [button[1] for button in self.pages[self.page][3:5] if button and button[0] == word]
            self.launched_app.actions[action]()

        def flatpak(self, fails=None):
            """Lets the download that has begun come to its end."""
            thread, self.fails = self.threads.pop(0), fails
            thread()
            for later in self.later[:]:
                self.later.remove(later)
                later()

    d = Desktop()
    d.later, d.fails, d.net, d.ran, d.opened, d.threads, d.pages = [], None, Net(), [], [], [], {}

    class Application:
        def __init__(self, **said):
            self.said, self.actions, self.holds, self.over = said, {}, 0, False
            d.launched_app = self

        def run(self, argv):
            return 0

        def add_action(self, action):
            self.actions[action.name] = lambda: action.what(action, None)

        def hold(self):
            self.holds += 1

        def release(self):
            self.holds -= 1

        def quit(self):
            self.over = True

        def get_active_window(self):
            return SimpleNamespace(close=lambda: setattr(d, "closed", d.closed + 1))

    class Action:
        def __init__(self, name):
            self.name = name

        new = classmethod(lambda cls, name, _: cls(name))

        def connect(self, _signal, what):
            self.what = what

    class Window:
        def __init__(self, app, title, icon):
            self.app, self.title = app, title
            self.pages = SimpleNamespace(add_named=lambda page, name: d.pages.__setitem__(name, page), add_child=lambda page: d.pages.__setitem__("only", page),
                                         get_visible_child_name=lambda: d.page, set_visible_child_name=lambda name: setattr(d, "page", name))

        def connect(self, _signal, what):
            self.leaves = what

        def close(self):
            self.leaves(self)

        def get_application(self):
            return self.app

        def present(self):
            d.page = d.page or "only"

        def set_default_size(self, *size):
            self.size = size

    class Cancellable:
        gone = False

        def cancel(self):
            self.gone = True

        def is_cancelled(self):
            return self.gone

    class Transaction:
        """Calls back with exactly what libflatpak gives along: a handler with one argument more or less fails in GTK's log only."""
        def __init__(self):
            self.tells = {}

        def connect(self, signal, what):
            self.tells[signal] = what

        def get_operations(self):
            return [self.part]

        def add_install(self, *what):
            self.what = what

        def run(self, stop):
            d.transactions.append((self.what, self.place.quiet))
            if stop.gone:
                raise FlatpakError("stopped")
            self.part = SimpleNamespace(get_ref=lambda: self.what[1], get_download_size=lambda: 130)
            self.tells["ready"](self)
            steps = {}
            self.tells["new-operation"](self, self.part, SimpleNamespace(set_update_frequency=lambda _: None, connect=steps.__setitem__))
            for percent in 25, 50:
                steps["changed"](SimpleNamespace(get_progress=lambda percent=percent: percent))
            if d.fails:
                raise d.fails
            self.tells["operation-done"](self, self.part, "commit", 0)
            app(tmp_path / ".local/share/flatpak/exports/share", "org.mozilla.firefox", "x-scheme-handler/https;")

    def transaction(place, _stop):
        work = Transaction()
        work.place = place
        return work

    def desktop_app(name):
        return SimpleNamespace(launch_uris=lambda uris, _: d.opened.append((name, *uris)), launch=lambda files, _: d.opened.append((name, *files))) if name in d.apps | {"org.mozilla.firefox.desktop"} else None

    page = lambda icon, title, text, main=None, other=None, extra=None: ((icon, title, text, main, other), SimpleNamespace(set_label=lambda words: setattr(d, "words", words)))  # noqa: E731
    small = SimpleNamespace(SIZE=(460, 380), SmallWindow=Window, page=page)
    anything = MagicMock
    gio = SimpleNamespace(
        ApplicationFlags=SimpleNamespace(HANDLES_COMMAND_LINE=1, HANDLES_OPEN=2, NON_UNIQUE=4), NetworkMonitor=SimpleNamespace(get_default=lambda: d.net), SimpleAction=Action, Cancellable=Cancellable,
        NetworkConnectivity=SimpleNamespace(FULL="FULL", PORTAL="PORTAL"), SubprocessFlags=SimpleNamespace(NONE=0), Subprocess=SimpleNamespace(new=lambda words, _: d.ran.append(words)),
        AppInfo=SimpleNamespace(get_default_for_uri_scheme=lambda _: SimpleNamespace(get_id=lambda: "zz.tgos.Browser.desktop"), launch_default_for_uri=lambda uri, _: d.opened.append(("", uri))),
        DesktopAppInfo=SimpleNamespace(new=desktop_app), BusType=SimpleNamespace(SYSTEM=1), DBusCallFlags=SimpleNamespace(NONE=0),
        bus_get_sync=lambda _: SimpleNamespace(call=lambda *what: setattr(d, "checks", d.checks + (what[3] == "CheckConnectivity"))))

    class WebView:
        def __init__(self, **_):
            self.loads = []
            d.view = self

        def connect(self, signal, what):
            setattr(self, signal.replace("-", "_"), what)

        def load_uri(self, uri):
            self.loads.append(uri)

    repository = SimpleNamespace(
        Adw=SimpleNamespace(Application=Application), Gio=gio, Gdk=anything(), Gtk=anything(),
        GLib=SimpleNamespace(Error=FlatpakError, idle_add=lambda what: d.later.append(what)),
        Flatpak=SimpleNamespace(Error=SimpleNamespace(quark=lambda: 0, ALREADY_INSTALLED=1), Transaction=SimpleNamespace(new_for_installation=transaction),
                                Installation=SimpleNamespace(new_system=lambda _: (place := SimpleNamespace(quiet=None), setattr(place, "set_no_interaction", lambda quiet: setattr(place, "quiet", quiet)))[0])),
        WebKit=SimpleNamespace(WebView=WebView, NetworkSession=anything(), LoadEvent=SimpleNamespace(FINISHED=3)))
    monkeypatch.setitem(sys.modules, "gi", SimpleNamespace(require_version=lambda *_: None, repository=repository))
    monkeypatch.setitem(sys.modules, "gi.repository", repository)
    monkeypatch.setattr(browser, "beside", lambda name: small)
    monkeypatch.setattr(browser.threading, "Thread", lambda target, daemon: SimpleNamespace(start=lambda: d.threads.append(target)))
    monkeypatch.setattr(browser, "data_folders", lambda: [tmp_path / ".local/share/flatpak/exports/share"])
    monkeypatch.setattr(installer.importlib.util, "module_from_spec", lambda _: small)
    monkeypatch.setattr(installer.importlib.machinery, "SourceFileLoader", lambda name, _: SimpleNamespace(name=name, exec_module=lambda _: None))
    monkeypatch.setattr(installer.importlib.util, "spec_from_loader", lambda *_: None)
    d.mark = browser.wanted_mark()
    return d


def wants(d):
    d.mark.parent.mkdir(parents=True, exist_ok=True)
    d.mark.touch()


INSTALLED = ("flathub", "app/org.mozilla.firefox/x86_64/stable", None)


def test_firefox_comes_by_itself_with_the_connection_and_opens_the_link_that_waited(desktop):
    wants(desktop)
    desktop.net.word = "LOCAL"
    desktop.start(browser, "https://example.org/")
    assert desktop.page == "offline" and not desktop.threads
    desktop.net.turns("FULL")
    assert desktop.page == "getting" and len(desktop.threads) == 1
    desktop.net.turns("FULL")
    assert len(desktop.threads) == 1, "one download, however often the network says something"
    desktop.flatpak()
    assert desktop.transactions == [(INSTALLED, True)], "nobody asked for it, so nobody is asked for a password"
    assert desktop.opened == [("org.mozilla.firefox.desktop", "https://example.org/")] and not desktop.mark.exists() and desktop.launched_app.over and desktop.launched_app.holds == 0


def test_the_bar_of_the_window_moves_during_the_download(desktop):
    """It stood still at 0 % until a whole part was there: the handler of the progress had one argument too many (the review of 2026-12-29)."""
    wants(desktop)
    desktop.start(browser)
    bar = desktop.launched_app.window.bar
    desktop.flatpak()
    assert [x.args[0] for x in bar.set_fraction.call_args_list] == [0, 0, 0.25, 0.5, 1]


def test_what_the_service_opens_outlives_it_and_only_the_download_steps_back(desktop, monkeypatch):
    """The timer's own program can hold the window. systemd ended Firefox together with it, a moment after it was opened with the link that waited (the review of 2026-12-29)."""
    service = (FILES / "usr/lib/systemd/user/tgos-browser.service").read_text()
    assert "\nExitType=cgroup\n" in service and "\nPartOf=graphical-session.target\n" in service
    assert not re.search(r"(?m)^(Nice|IOScheduling\w+|CPU\w+)=", service), "Firefox would keep it as long as it is open"
    slowed = []
    monkeypatch.setattr(browser.os, "setpriority", lambda *what: slowed.append(what))
    wants(desktop)
    desktop.start(browser, "--by-itself")
    desktop.flatpak()
    assert slowed == [(os.PRIO_PROCESS, threading.get_native_id(), 10)], "one thread, not the program"
    slowed.clear()
    (tmp := browser.data_folders()[0] / "applications/org.mozilla.firefox.desktop").unlink()
    desktop.start(browser)
    desktop.press("Get Firefox")
    desktop.flatpak()
    assert not slowed and tmp.exists(), "who asked for it waits for it"


def test_the_timer_brings_it_without_a_window_and_never_over_a_metered_connection(desktop):
    wants(desktop)
    desktop.net.metered = True
    desktop.start(browser, "--by-itself")
    assert not desktop.threads
    desktop.net.metered = False
    desktop.start(browser, "--by-itself")
    assert desktop.launched_app.holds == 1 and desktop.page is None, "it stays until the download is done"
    desktop.flatpak()
    assert desktop.opened == [] and not desktop.mark.exists() and desktop.launched_app.holds == 0


def test_the_timer_leaves_a_pc_alone_that_nobody_wants_a_browser_on(desktop):
    desktop.start(browser, "--by-itself")
    assert not desktop.threads and desktop.page is None


def test_a_closed_window_does_not_stop_the_download(desktop):
    wants(desktop)
    desktop.start(browser, "https://example.org/")
    desktop.launched_app.window.close()
    desktop.flatpak()
    assert len(desktop.transactions) == 1 and desktop.opened == [], "and the link of a window that was closed doesn't open an hour later"


def test_a_metered_connection_is_asked_for(desktop):
    desktop.net.metered = True
    desktop.start(browser)
    assert desktop.page == "none"
    desktop.press("Get Firefox")
    assert desktop.page == "metered" and not desktop.threads and "700 MB" in desktop.pages["metered"][2]
    desktop.press("Download")
    assert desktop.page == "getting" and len(desktop.threads) == 1
    desktop.flatpak()
    assert desktop.transactions == [(INSTALLED, False)], "who pressed the button may be asked for a password"


def test_not_now_closes_the_window_and_nothing_is_loaded(desktop):
    desktop.net.metered = True
    desktop.start(browser)
    desktop.press("Get Firefox")
    desktop.press("Not Now")
    assert desktop.launched_app.window is None and not desktop.launched_app.asked
    desktop.net.turns("FULL")
    assert not desktop.threads


def test_a_network_that_hides_it_is_online_is_no_dead_end(desktop):
    """Filters for ads and some countries keep the PC from the server that says "online"."""
    desktop.net.word = "LIMITED"
    desktop.start(browser)
    desktop.press("Get Firefox")
    assert desktop.page == "offline" and not desktop.threads
    desktop.press("Try Anyway")
    assert desktop.page == "getting" and len(desktop.threads) == 1
    desktop.flatpak(FlatpakError("no route"))
    assert desktop.page == "failed"
    desktop.press("Try Again")
    assert desktop.page == "offline", "anyway counts for one try"
    desktop.press("Open Network Settings")
    assert desktop.ran == [["systemsettings", "kcm_networkmanagement"]]


def test_the_page_of_a_wifi_opens_in_the_window_and_the_download_follows(desktop):
    desktop.net.word = "PORTAL"
    desktop.start(browser, "https://example.org/", "http://example.org/plain")
    desktop.press("Get Firefox")
    assert desktop.page == "portal" and desktop.view.loads == ["http://example.org/plain"]
    desktop.view.load_changed(desktop.view, 1)
    assert desktop.checks == 0
    desktop.view.load_changed(desktop.view, 3)
    assert desktop.checks == 1, "NetworkManager would look again only minutes later"
    desktop.net.turns("FULL")
    assert desktop.page == "getting"


def test_cancel_means_it(desktop):
    wants(desktop)
    desktop.start(browser)
    desktop.press("Cancel")
    assert not desktop.mark.exists()
    desktop.flatpak()
    assert desktop.page == "none" and desktop.opened == [] and desktop.launched_app.holds == 0
    desktop.net.turns("FULL")
    assert not desktop.threads


def test_a_download_that_fails_says_why_and_comes_again(desktop):
    wants(desktop)
    desktop.start(browser)
    desktop.flatpak(FlatpakError("No space left on device"))
    assert desktop.page == "failed" and desktop.words == "The disk is full. Free some space, then try again." and desktop.mark.read_text() == "failed\n"
    desktop.press("Open the Store")
    assert desktop.opened == [("io.github.kolunmi.Bazaar.desktop", "appstream://org.mozilla.firefox")]
    desktop.press("Try Again")
    desktop.flatpak(FlatpakError("there already", already=True))
    assert desktop.launched_app.over


def test_who_wants_another_browser_gets_the_stores_choice(desktop):
    desktop.start(browser)
    desktop.press("Open the Store")
    assert desktop.ran == [["bazaar", "--search-for=browser"]]


def test_with_a_browser_the_stand_in_only_hands_over(desktop, tmp_path):
    app(tmp_path / ".local/share/flatpak/exports/share", "org.mozilla.firefox", "x-scheme-handler/https;")
    wants(desktop)
    desktop.start(browser, "https://example.org/", "file:///etc/passwd")
    assert desktop.opened == [("org.mozilla.firefox.desktop", "https://example.org/")] and desktop.page is None and not desktop.mark.exists()


@pytest.mark.parametrize("name, word, opened, ran", [
    ("SteamSetup.exe", "Open Steam", [("steam.desktop",)], []),
    ("DiscordSetup.exe", "Show Discord", [("io.github.kolunmi.Bazaar.desktop", "appstream://com.discordapp.Discord")], []),
    ("GeForceNOW-release.exe", "Open the Page", [("", "https://www.nvidia.com/en-us/geforce-now/download/")], []),
    ("Acme-Setup.exe", "Search the Store for “Acme”", [], [["bazaar", "--search-for=Acme"]]),
    ("Acme-Setup.exe", "Open Lutris", [("net.lutris.Lutris.desktop",)], []),
    ("tool_1.0_amd64.deb", "See What's Inside", [("org.kde.ark.desktop", "file")], []),
    ("VALORANT.exe", "Show the List of Games", [], [["tgos-dashboard", "--page=games"]]),
    ("", "Open the Store", [("io.github.kolunmi.Bazaar.desktop",)], []),
])
def test_every_button_of_an_answer_opens_what_it_says(desktop, monkeypatch, name, word, opened, ran):
    monkeypatch.setattr(installer, "GAMES", str(REPO / "src"))
    installer.main(["open-installer"])
    monkeypatch.setattr(installer, "file_name", lambda _: name)
    file = type("File", (str,), {"get_uri": lambda self: ""})("file")
    desktop.launched_app.do_open([file] if name else [], 1, "")
    desktop.press(word)
    assert desktop.opened == opened and desktop.ran == ran and desktop.closed == 1


# --- the names in our lists
def test_the_build_stops_at_a_name_that_the_base_does_not_have(tmp_path):
    check = program(APPS / "check.py")
    shutil.copytree(FILES, tmp_path, dirs_exist_ok=True)
    share, windows = tmp_path / "usr/share", "".join((LIBEXEC / x).read_text() for x in ("web-browser", "open-installer"))
    kinds = set(re.findall(r"(?m)^([\w.+-]+/[\w.+-]+)=", (FILES / "etc/xdg/kde-mimeapps.list").read_text())) | {k for x in (share / "applications").glob("zz.*") for k in re.findall(r"(?m)^MimeType=(.*)$", x.read_text())[0].split(";") if k}
    put(share, "mime/types", "\n".join(sorted(kinds)))
    put(share, "mime/aliases", "audio/x-flac audio/flac\n")
    gone = check.missing(tmp_path)
    assert {"the program org.kde.koko.desktop", "the program org.kde.ark.desktop", "the program steam.desktop", "the command bazaar", "the command systemsettings", "the page kcm_networkmanagement of Settings"} <= set(gone)
    for one in (x for x in gone if not x.startswith("the place")):
        what, name = one.split(" ")[1:3]
        put(tmp_path, {"program": f"usr/share/applications/{name}", "command": f"usr/bin/{name}", "page": f"usr/lib64/qt6/plugins/plasma/kcms/systemsettings/{name}.so"}[what])
    assert check.missing(tmp_path) == [f"the place for {x} in the Store's list of programs that are here" for x in tidy.HERE] and "kcm_networkmanagement" in windows
    blocks = put(share, "ublue-os/bazaar/blocklist.yaml", "blocklists:\n  - priority: 0\n    block:\n    - org.kde.dolphin\n    - org.kde.krdc\n")
    tidy.store(tmp_path)
    tidy.store(tmp_path)
    assert blocks.read_text() == "blocklists:\n  - priority: 0\n    block:\n    - org.kde.dolphin\n" + "".join(f"    - {x}\n" for x in tidy.HERE) + "    - org.kde.krdc\n"
    assert check.missing(tmp_path) == []
    put(share, "mime/types", "\n".join(sorted(kinds - {"video/mp4"})))
    assert check.missing(tmp_path) == ["the kind of file video/mp4"]


def test_what_is_out_of_sight_is_exactly_this():
    """A line more hides something that a player looks for. Who adds one says so here too."""
    assert set(tidy.PROGRAMS) == {"org.kde.kate", "bbrew", "org.kde.kdeconnect.sms"}
    assert set(tidy.PAGES) == {"kcm_kamera", "kcm_audiocd", "kcm_cddb", "kcm_activities", "kcm_debugsettings"}
    assert not [x for x in tidy.LOOKS if x in ("org.kde.breeze.desktop", "org.kde.breezedark.desktop") or "tgos" in x.lower()] and len(tidy.LOOKS) == 9
    names = program(REPO / "packaging/look/names.py")
    assert set(names.HIDDEN) == {"org.kde.kdebugsettings", "org.kde.kjournaldbrowser", "org.kde.kmenuedit", "com.gerbilsoft.rom-properties.rp-config", "waydroid-container-restart",
                                 "cardwire-gui"}                         # tgos-graphics-cards.sh shows it on a PC with more than one graphics card


def test_calculator_has_its_name_in_every_language_that_kalk_leaves_out():
    names = program(REPO / "packaging/look/names.py")
    file = "[Desktop Entry]\nName=Calculator\nName[de]=Taschenrechner\nExec=kalk\n"
    once = names.named(file, "Calculator")
    assert "Name[ja]=電卓\n" in once and "Name[nb]=Kalkulator\n" in once and once.count("Name[de]=") == 1 and names.named(once, "Calculator") == once


def test_backspace_and_cancel_are_two_drawings():
    """Calculator's key for the last digit has the first name, and its × for times looked the same."""
    names = json.loads((REPO / "packaging/look/draw/lines.json").read_text())["names"]
    (one,), (two,) = [[drawing for drawing, some in names.items() if x in some] for x in ("edit-clear", "dialog-cancel")]
    assert one != two and "backspace" in one + str(names[one])


def test_the_timer_and_the_service_of_the_browser(tmp_path):
    units = FILES / "usr/lib/systemd/user"
    timer, service = (units / "tgos-browser.timer").read_text(), (units / "tgos-browser.service").read_text()
    assert "ExecStart=/usr/libexec/tgos/web-browser --by-itself" in service and "browser-wanted" in timer + service and re.search(r"(?m)^On\w+=2", timer)
