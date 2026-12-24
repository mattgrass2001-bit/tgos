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
from importlib.machinery import SourceFileLoader
from pathlib import Path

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
@pytest.mark.parametrize("name, title, button", [
    ("SteamSetup.exe", "Steam is already here", ("app", "steam.desktop")),
    ("steam_latest.deb", "This program is packed for another Linux", ("search", "steam")),
    ("EpicInstaller-18.6.0.msi", "Play your Epic games with Heroic", ("store", "com.heroicgameslauncher.hgl")),
    ("GOG_Galaxy_2.0.exe", "Play your GOG games with Heroic", ("store", "com.heroicgameslauncher.hgl")),
    ("Battle.net-Setup.exe", "Get Battle.net through Lutris", ("app", installer.LUTRIS)),
    ("EAappInstaller.exe", "Get the EA app through Lutris", ("app", installer.LUTRIS)),
    ("google-chrome-stable_current_amd64.deb", "Chrome is in the Store", ("store", "com.google.Chrome")),
    ("DiscordSetup.exe", "Discord is in the Store", ("store", "com.discordapp.Discord")),
    ("NVIDIA_app_v11.exe", "TGOS brings this itself", None),
    ("VC_redist.x64.exe", "TGOS brings this itself", None),
    ("Letter to Bob.DOCX", "LibreOffice opens this file", ("store", "org.libreoffice.LibreOffice")),
    ("d3d11.dll", "This file belongs to a Windows program", None),
    ("Acme-Setup-1.2.3-x64.exe", "This program is for Windows", ("search", "Acme")),
    ("CoolReader-1.0-1.fc45.x86_64.rpm", "This program is packed for another Linux", ("search", "CoolReader")),
    ("Setup.exe", "This program is for Windows", ("app", installer.STORE)),
    ("operation7.exe", "This program is for Windows", ("search", "operation7")),
    ("ZoomIt64.exe", "This program is for Windows", ("search", "ZoomIt64")),
    ("nvidiaProfileInspector.exe", "This program is for Windows", ("search", "nvidiaProfileInspector")),
    ("Setup (1).EXE", "This program is for Windows", ("app", installer.STORE)),
    ("", "Programs come from the Store", ("app", installer.STORE)),
])
def test_what_an_installer_is_answered(name, title, button):
    said = installer.answer(name)
    assert said["title"] == title and (said["main"] and said["main"][1:]) == button
    assert said["text"].endswith(".") and len(said["text"]) < 230 and (said["main"] is None or len(said["main"][0]) < 60)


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
    put(share, "kstyle/themes/oxygen.themerc", "[Misc]\nName=Oxygen\n[KDE]\nWidgetStyle=Oxygen\n")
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
    assert len(said) == len(tidy.PROGRAMS) + len(tidy.PAGES) + len(tidy.LOOKS) + len(tidy.PLASMA_STYLES) + len(tidy.COLORS) + len(tidy.ICONS) + 2 and all("NOTE" in x for x in said)


# --- before the desktop starts
ENV = FILES / "etc/xdg/plasma-workspace/env"
IBUS = "/usr/share/applications/org.freedesktop.IBus.Panel.Wayland.Gtk3.desktop"


@pytest.fixture
def typing(tmp_path):
    """tgos-typing.sh in the shell that startplasma uses, with a kwriteconfig6 that writes like KDE's."""
    config, ibus = tmp_path / ".config", put(tmp_path, "ibus.desktop")
    put(tmp_path, "bin/kwriteconfig6", f"""#!{sys.executable}
import sys
from pathlib import Path
file, key, value = Path(sys.argv[2]), sys.argv[6], sys.argv[7]
lines = [x for x in (file.read_text().splitlines() if file.exists() else []) if not x.startswith(key)]
if "[Wayland]" not in lines: lines.append("[Wayland]")
lines.insert(lines.index("[Wayland]") + 1, key + "=" + value)
file.write_text("\\n".join(lines) + "\\n")
""").chmod(0o755)
    script = put(tmp_path, "typing.sh", (ENV / "tgos-typing.sh").read_text().replace(IBUS, str(ibus)))
    assert str(ibus) in script.read_text()

    def run(language, kwinrc=None, locale=None):
        if kwinrc is not None:
            put(config, "kwinrc", kwinrc)
        if locale is not None:
            put(config, "plasma-localerc", locale)
        done = subprocess.run(["sh", "-c", f'. "{script}"; echo "${{XMODIFIERS:-}}"; set | grep -c tgos_typing'], capture_output=True, text=True,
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
