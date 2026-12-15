"""Everyday annoyance 5 of docs/linux-annoyances.md: with no static hostname, NetworkManager renames the PC after DHCP or a reverse DNS lookup, once or twice
per start, while the session runs. TGOS tells NetworkManager never to set the name. UNIT: the file that goes into the image is read; nothing was started."""
from __future__ import annotations

import configparser
import os
import re
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
FILES = Path(os.environ.get("TGOS_TEST_IMAGE_FILES") or REPO / "image" / "files")
CONF = FILES / "usr" / "lib" / "NetworkManager" / "conf.d" / "90-tgos-hostname.conf"
OTHER = FILES / "usr" / "lib" / "NetworkManager" / "conf.d" / "90-tgos-wifi-powersave.conf"


def nm_config(path: Path = CONF) -> configparser.ConfigParser:
    cp = configparser.ConfigParser(interpolation=None, delimiters=("=",), comment_prefixes=("#", ";"), strict=True)
    cp.optionxform = str
    cp.read_string(path.read_text(encoding="utf-8"))
    return cp


def test_networkmanager_never_sets_the_hostname():
    """NetworkManager.conf(5), [main] hostname-mode: default = DHCP or reverse DNS, dhcp = DHCP only, none = never set the transient hostname."""
    cp = nm_config()
    assert cp.sections() == ["main"]
    assert cp["main"]["hostname-mode"].strip() == "none"
    assert list(cp["main"]) == ["hostname-mode"]


def test_the_file_is_in_the_vendor_directory_and_is_not_the_wifi_file():
    assert CONF.is_file()
    assert CONF.relative_to(FILES).as_posix() == "usr/lib/NetworkManager/conf.d/90-tgos-hostname.conf"
    assert CONF.name != OTHER.name and CONF.suffix == ".conf" and not os.access(CONF, os.X_OK)


def test_the_way_back_is_written_in_the_file():
    text = CONF.read_text(encoding="utf-8")
    assert "/etc/NetworkManager/conf.d" in text and "hostname-mode=default" in text


def effective_hostname_mode(files: Path) -> str | None:
    """What NetworkManager would see in `files`: the conf.d files of /usr/lib and /etc, read in the order of their names, a file of /etc shadowing a file of the
    same name in /usr/lib, later files overriding earlier ones (NetworkManager.conf(5)); NetworkManager.conf itself is read after /usr/lib's files."""
    by_name: dict[str, Path] = {}
    for d in ("usr/lib/NetworkManager/conf.d", "etc/NetworkManager/conf.d"):           # /etc last: it shadows
        for f in sorted((files / d).glob("*.conf")) if (files / d).is_dir() else []:
            by_name[f.name] = f
    paths = [by_name[n] for n in sorted(by_name)]
    main = files / "etc" / "NetworkManager" / "NetworkManager.conf"
    if main.is_file():
        paths.append(main)
    mode = None
    for p in paths:
        cp = nm_config(p)
        if cp.has_option("main", "hostname-mode"):
            mode = cp["main"]["hostname-mode"].strip()
    return mode


def test_nothing_else_in_the_image_changes_the_mode_back():
    """A file of /etc with the same name, or a later file, would undo ours: the mode that NetworkManager ends with is the one in the file."""
    assert effective_hostname_mode(FILES) == "none"


def test_the_effective_mode_follows_shadowing_and_order(tmp_path):
    """The function above is the test's own model of NetworkManager's rules; it must see the two ways of undoing the setting."""
    (tmp_path / "usr/lib/NetworkManager/conf.d").mkdir(parents=True)
    (tmp_path / "usr/lib/NetworkManager/conf.d" / CONF.name).write_text("[main]\nhostname-mode=none\n")
    assert effective_hostname_mode(tmp_path) == "none"
    (tmp_path / "etc/NetworkManager/conf.d").mkdir(parents=True)
    (tmp_path / "etc/NetworkManager/conf.d" / CONF.name).write_text("[main]\nhostname-mode=default\n")
    assert effective_hostname_mode(tmp_path) == "default"                    # shadowed by /etc
    (tmp_path / "etc/NetworkManager/conf.d" / CONF.name).unlink()
    (tmp_path / "usr/lib/NetworkManager/conf.d" / "99-later.conf").write_text("[main]\nhostname-mode=dhcp\n")
    assert effective_hostname_mode(tmp_path) == "dhcp"                       # a later name wins


def test_the_name_the_pc_keeps_is_the_images_own_short_name():
    """With NetworkManager out of it the PC keeps what the image says; branding.py writes it into os-release (DEFAULT_HOSTNAME)."""
    assert CONF.is_file()
    branding = (REPO / "image" / "build" / "branding.py").read_text()
    m = re.search(r'"DEFAULT_HOSTNAME":\s*"([^"]+)"', branding)
    assert m and m[1] == "tgos"
    assert m[1] not in {"bazzite", "fedora", "localhost", "localhost.localdomain"} and 0 < len(m[1]) < 20      # Bazzite's documentation: 20 or more breaks Distrobox


def test_the_image_does_not_write_a_name_of_its_own():
    """No /etc/hostname in the image: a name that the person chose is not overwritten by an image update, and none is made up for a PC."""
    assert CONF.is_file() and not (FILES / "etc" / "hostname").exists()
