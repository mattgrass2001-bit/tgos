"""Everyday annoyances 3 and 4 of docs/linux-annoyances.md: shader caches that fill at 1 GB (stutter comes back) and Wi-Fi power saving (lag spikes).
TGOS ships a bigger shader cache and Wi-Fi power saving off as defaults. UNIT: the files that go into the image are read; nothing was started."""
from __future__ import annotations

import configparser
import os
import re
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
FILES = Path(os.environ.get("TGOS_TEST_IMAGE_FILES") or REPO / "image" / "files")
ENVD = FILES / "usr" / "lib" / "environment.d" / "60-tgos-shader-cache.conf"
NM = FILES / "usr" / "lib" / "NetworkManager" / "conf.d" / "90-tgos-wifi-powersave.conf"

GIB = 1024 ** 3


def environment_d(path: Path) -> dict[str, str]:
    """environment.d(5): comments start with '#' or ';'; every other line is NAME=value (no 'export', no quotes needed, a name of letters, digits, '_')."""
    out: dict[str, str] = {}
    for n, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        if not line.strip() or line.lstrip().startswith(("#", ";")):
            continue
        m = re.fullmatch(r"([A-Za-z_][A-Za-z0-9_]*)=(.*)", line)
        assert m, f"{path.name}:{n} is not a NAME=value line of environment.d: {line!r}"
        assert m[1] not in out, f"{m[1]} is set twice"
        out[m[1]] = m[2]
    return out


def mesa_size_in_bytes(text: str) -> int:
    """MESA_SHADER_CACHE_MAX_SIZE: a number with an optional K, M or G (Mesa's documentation)."""
    m = re.fullmatch(r"(\d+)([KMG]?)", text)
    assert m, text
    return int(m[1]) * {"": GIB, "K": 1024, "M": 1024 ** 2, "G": GIB}[m[2]]


# --- shader caches ----------------------------------------------------------------------------------------------------------------------

def test_both_drivers_get_a_cache_of_ten_gibibytes():
    env = environment_d(ENVD)
    assert mesa_size_in_bytes(env["MESA_SHADER_CACHE_MAX_SIZE"]) == 10 * GIB
    assert int(env["__GL_SHADER_DISK_CACHE_SIZE"]) == 10 * GIB


def test_the_cache_is_bigger_than_the_1_gb_default_but_still_has_a_limit():
    """Larger than the default that evicts shaders; not unlimited (that would be __GL_SHADER_DISK_CACHE_SKIP_CLEANUP=1 or a huge number)."""
    env = environment_d(ENVD)
    for size in (mesa_size_in_bytes(env["MESA_SHADER_CACHE_MAX_SIZE"]), int(env["__GL_SHADER_DISK_CACHE_SIZE"])):
        assert 4 * GIB <= size <= 32 * GIB, size
    assert "__GL_SHADER_DISK_CACHE_SKIP_CLEANUP" not in env


def test_nothing_else_is_put_in_the_environment_of_the_session():
    assert set(environment_d(ENVD)) == {"MESA_SHADER_CACHE_MAX_SIZE", "__GL_SHADER_DISK_CACHE_SIZE"}


def test_the_environment_file_is_in_the_vendor_directory_with_a_name_that_systemd_reads():
    """systemd reads /usr/lib/environment.d/*.conf; a file of the same name in /etc/environment.d replaces it."""
    assert ENVD.is_file()
    assert ENVD.relative_to(FILES).as_posix() == "usr/lib/environment.d/60-tgos-shader-cache.conf"
    assert re.fullmatch(r"\d\d-[a-z0-9-]+\.conf", ENVD.name)


# --- Wi-Fi power saving -----------------------------------------------------------------------------------------------------------------

def nm_config() -> configparser.ConfigParser:
    cp = configparser.ConfigParser(interpolation=None, delimiters=("=",), comment_prefixes=("#", ";"), strict=True)
    cp.optionxform = str
    cp.read_string(NM.read_text(encoding="utf-8"))
    return cp


def test_wifi_power_saving_is_disabled_for_every_connection_by_default():
    """NetworkManager.conf(5), [connection]: defaults for connections that set nothing themselves. nm-settings(5): powersave 0 = default, 1 = ignore, 2 = disable, 3 = enable."""
    cp = nm_config()
    assert cp.sections() == ["connection"]
    assert cp["connection"]["wifi.powersave"].strip() == "2"
    assert list(cp["connection"]) == ["wifi.powersave"]


def test_the_wifi_file_is_in_the_vendor_directory_and_sorts_after_fedoras_own_files():
    assert NM.is_file()
    assert NM.relative_to(FILES).as_posix() == "usr/lib/NetworkManager/conf.d/90-tgos-wifi-powersave.conf"
    assert NM.suffix == ".conf" and NM.name[:2].isdigit() and int(NM.name[:2]) >= 90      # NetworkManager reads conf.d files in name order; the last one wins


def test_the_nvidia_doubt_is_written_in_the_file():
    """The size limit alone may not stop NVIDIA's driver from dropping shaders; the file says so instead of promising a fix."""
    text = ENVD.read_text(encoding="utf-8")
    assert "may not be enough" in text and "forums.developer.nvidia.com" in text


def test_the_way_back_is_written_in_the_file():
    text = NM.read_text(encoding="utf-8")
    assert "/etc/NetworkManager/conf.d" in text and "wifi.powersave = 3" in text


def test_the_build_installs_these_files_as_plain_files():
    build = (REPO / "image" / "build" / "build.sh").read_text()
    assert "*) mode=0644" in build
    for p in (ENVD, NM):
        assert p.is_file() and not os.access(p, os.X_OK)
