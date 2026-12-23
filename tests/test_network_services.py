"""The limits of the two services that read what comes from the radio and from the network (KI-352, D-306): the files, and the build's check that they fit the base."""
import importlib.util
import re
import shutil
import subprocess
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[1]
FILES = REPO / "image/files/usr/lib/systemd/system"
OURS = "20-tgos-sandbox.conf"
spec = importlib.util.spec_from_file_location("network_services", REPO / "image/build/network-services.py")
ns = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ns)
UNITS = list(ns.AS_READ)
needs_analyze = pytest.mark.skipif(shutil.which("systemd-analyze") is None, reason="systemd-analyze is not installed")


@pytest.fixture
def base(tmp_path):
    """The two units of the base (45.20261221), with what TGOS puts beside them."""
    at = tmp_path / ns.UNITS
    for unit, start in ns.AS_READ.items():
        shutil.copytree(FILES / f"{unit}.d", at / f"{unit}.d")
        (at / unit).write_text(f"[Unit]\nDescription=x\n[Service]\nType=dbus\nBusName=x.y\nExecStart={start}\n")
    for name, lines in ns.SETTINGS.items():
        (tmp_path / name).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / name).write_text("# a note\n\n" + "\n".join(lines) + "\n")
    return tmp_path


def settings(unit):
    """Each word of the file with all its values. A list begins with an empty line, which takes away what the base's unit says; it is looked at in a test of its own."""
    found = {}
    for line in (FILES / f"{unit}.d" / OURS).read_text().splitlines():
        if line and line[0] not in "#[":
            word, _, value = line.partition("=")
            if value:
                found.setdefault(word, []).append(value)
    return found


@needs_analyze
def test_the_limits_fit_the_base(base):
    assert ns.main(base) is None


@pytest.mark.parametrize("unit", UNITS)
def test_what_each_service_keeps(unit):
    has = settings(unit)
    assert not {"NoNewPrivileges", "User", "DynamicUser", "PAMName", "PrivateUsers"} & set(has)
    rights = set(has["CapabilityBoundingSet"][0].split())
    assert len(has["CapabilityBoundingSet"]) == 1 and not rights & {"CAP_SYS_ADMIN", "CAP_SYS_MODULE", "CAP_SYS_PTRACE", "CAP_SYS_RAWIO", "CAP_BPF", "CAP_PERFMON", "CAP_MKNOD", "CAP_SETPCAP", "CAP_SYS_BOOT"}
    assert has["ProtectSystem"] == ["strict"] and has["SystemCallErrorNumber"] == ["EPERM"] and has["SystemCallArchitectures"] == ["native"]
    assert has["SystemCallFilter"][0].startswith("@system-service") and has["SystemCallFilter"][1].startswith("~@aio @keyring")
    assert all(has[word] == ["yes"] for word in ("MemoryDenyWriteExecute", "RestrictNamespaces", "RestrictRealtime", "RestrictSUIDSGID", "LockPersonality", "ProtectClock", "ProtectControlGroups",
                                                 "ProtectHostname", "ProtectKernelLogs", "ProtectKernelModules", "ProtectKernelTunables"))


def test_what_only_one_of_them_needs():
    wifi, names = settings("wpa_supplicant.service"), settings("avahi-daemon.service")
    assert set(wifi["CapabilityBoundingSet"][0].split()) == {"CAP_NET_ADMIN", "CAP_NET_RAW", "CAP_CHOWN", "CAP_DAC_OVERRIDE"}
    assert "PrivateTmp" not in wifi and names["PrivateTmp"] == ["yes"]               # `wpa_cli` waits for its answers in a socket in /tmp
    assert wifi["ProtectHome"] == ["read-only"] and wifi["ReadWritePaths"] == ["-/etc/wpa_supplicant -/proc/sys/net/ipv4/conf -/proc/sys/net/ipv6/conf"]
    assert wifi["PrivateDevices"] == ["yes"] and wifi["BindPaths"] == ["-/dev/rfkill"] and wifi["DeviceAllow"] == ["/dev/rfkill r"] and wifi["DevicePolicy"] == ["closed"]
    assert wifi["RuntimeDirectoryPreserve"] == ["yes"] and "AF_PACKET" in wifi["RestrictAddressFamilies"][0].split()
    # CAP_DAC_OVERRIDE: without it the service starts once and never again (its pid file)
    assert set(names["CapabilityBoundingSet"][0].split()) == {"CAP_SETUID", "CAP_SETGID", "CAP_SYS_CHROOT", "CAP_CHOWN", "CAP_KILL", "CAP_DAC_OVERRIDE"}
    assert names["ProtectHome"] == ["yes"] and names["ReadWritePaths"] == ["/run/avahi-daemon"] and names["PrivateDevices"] == ["yes"] and "AF_PACKET" not in names["RestrictAddressFamilies"][0].split()
    assert "chroot" in names["SystemCallFilter"][0].split() and "RuntimeDirectory" not in names          # systemd would delete the socket's folder at each stop


@pytest.mark.parametrize("unit", UNITS)
def test_run_is_closed(unit):
    """ProtectSystem=strict alone leaves /run open beside ProtectControlGroups= and ProtectKernelTunables=, and with /run systemd's folder for units (seen in the small VM)."""
    assert settings(unit)["ReadOnlyPaths"] == ["/run"]


@needs_analyze
@pytest.mark.parametrize("unit", UNITS)
def test_what_the_bases_unit_adds_to_a_list_does_not_count(base, unit):
    """systemd adds up a list from all files of a unit. Each of ours begins with an empty line."""
    lines = (FILES / f"{unit}.d" / OURS).read_text().splitlines()
    lists = [word for word in ("CapabilityBoundingSet", "RestrictAddressFamilies", "SystemCallFilter", "ReadWritePaths", "DeviceAllow") if any(line.startswith(f"{word}=") for line in lines)]
    assert len(lists) == (5 if unit.startswith("wpa") else 4)
    assert all(next(line for line in lines if line.startswith(f"{word}=")) == f"{word}=" for word in lists)
    say = lambda: subprocess.run(["systemd-analyze", "security", "--offline=true", "--no-pager", f"--root={base}", unit], stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True).stdout.splitlines()[-1]
    before = say()
    (base / ns.UNITS / unit).open("a").write("CapabilityBoundingSet=CAP_SYS_ADMIN CAP_SYS_MODULE CAP_SYS_PTRACE\nSystemCallFilter=@system-service @mount @module\nRestrictAddressFamilies=AF_VSOCK\n")
    assert "exposure" in before and say() == before and ns.main(base) is None


@pytest.mark.parametrize("unit", UNITS)
@pytest.mark.parametrize("line", ["NoNewPrivileges=yes", "NoNewPrivileges=true", " NoNewPrivileges = 1", "User=avahi", "DynamicUser=yes", "PAMName=x"])
@pytest.mark.parametrize("where", ["unit", "usr/lib", "etc", "all"])
def test_the_build_stops_at_a_setting_that_nobody_has_read(base, unit, line, where):
    if where == "unit":
        (base / ns.UNITS / unit).open("a").write(line + "\n")
    else:
        folder = base / "usr/lib/systemd/system/service.d" if where == "all" else base / where / f"systemd/system/{unit}.d"
        folder.mkdir(parents=True, exist_ok=True)
        (folder / "50-new.conf").write_text(f"[Service]\n{line}\n")
    word, unit = line.split("=")[0].strip(), UNITS[0] if where == "all" else unit
    assert f"{word}: with it {unit} {'is not root' if word in ('User', 'PAMName') else 'may stay in init_t'}" in ns.main(base)


def test_the_build_looks_at_the_files_for_names_that_begin_alike(base):
    (folder := base / "etc/systemd/system/avahi-.service.d").mkdir(parents=True)
    (folder / "x.conf").write_text("[Service]\nDynamicUser=yes\n")
    assert "avahi-.service.d/x.conf sets DynamicUser" in ns.main(base)


@needs_analyze
@pytest.mark.parametrize("name", ns.SETTINGS)
def test_the_build_stops_when_the_bases_settings_are_others(base, name):
    text = (base / name).read_text()
    (base / name).write_text(text + "# another note\n")
    assert ns.main(base) is None
    (base / name).write_text(text + "new=1\n")
    assert f"/{name} is another one" in ns.main(base) and "new=1" in ns.main(base)
    (base / name).unlink()
    assert f"/{name} is another one" in ns.main(base)


@needs_analyze
@pytest.mark.parametrize("line", ["NoNewPrivileges=no", "NoNewPrivileges=false", "NoNewPrivileges=", "# NoNewPrivileges=yes", "ExecStartPre=-/usr/bin/true", "User=root"])
def test_a_line_that_changes_nothing_of_it_passes(base, line):
    (base / ns.UNITS / UNITS[0]).open("a").write(line + "\n")
    assert ns.main(base) is None


@pytest.mark.parametrize("unit", UNITS)
def test_the_build_stops_when_the_base_starts_it_in_another_way(base, unit):
    text = (base / ns.UNITS / unit).read_text()
    (base / ns.UNITS / unit).write_text(text.rstrip("\n") + " --new\n")
    assert "started in another way" in ns.main(base) and "--new" in ns.main(base)
    (base / ns.UNITS / unit).write_text(text)
    (base / "etc/systemd/system" / f"{unit}.d").mkdir(parents=True)
    (base / "etc/systemd/system" / f"{unit}.d/x.conf").write_text("[Service]\nExecStart=\nExecStart=/usr/bin/other\n")
    assert "started in another way" in ns.main(base)
    (base / ns.UNITS / unit).unlink()
    assert f"{unit} is not there" in ns.main(base)


@pytest.mark.parametrize("unit", UNITS)
def test_the_build_stops_without_the_limits(base, unit):
    (base / ns.UNITS / f"{unit}.d" / OURS).unlink()
    assert "has no limits" in ns.main(base)


@needs_analyze
@pytest.mark.parametrize("unit", UNITS)
@pytest.mark.parametrize("old, new, says", [("RestrictNamespaces=yes", "RestrictNamespace=yes", "RestrictNamespace"), ("@system-service", "@system-servicee", "@system-servicee"), ("RestrictRealtime=yes", "RestrictRealtime=ja", "ja")])
def test_the_build_stops_at_a_word_that_systemd_does_not_know(base, unit, old, new, says):
    file = base / ns.UNITS / f"{unit}.d" / OURS
    assert old in file.read_text()
    file.write_text(file.read_text().replace(old, new))
    said = ns.main(base)
    assert "does not take the limits" in said and says in said


@needs_analyze
@pytest.mark.parametrize("unit", UNITS)
def test_the_build_stops_when_the_limits_have_no_effect(base, unit):
    (base / "etc/systemd/system" / f"{unit}.d").mkdir(parents=True)
    (base / "etc/systemd/system" / f"{unit}.d" / OURS).touch()                      # a file of this name in /etc takes the place of TGOS's: the way back for the PC's owner, and no state for an image
    assert "have no effect" in ns.main(base)


def test_the_build_runs_the_check():
    text = (REPO / "image/build/build.sh").read_text()
    assert text.count('python3 "$CTX/image/build/network-services.py"\n') == 1
    assert sorted(f"{d.name}/{OURS}" for d in FILES.glob("*.d") if (d / OURS).exists()) == sorted(f"{unit}.d/{OURS}" for unit in UNITS)       # each file with limits is looked at
    assert re.search(r"^set -\S*e", text, re.M)


def test_the_small_vm_tests_both():
    guest = (REPO / "evidence/fixes/network-services-sandbox/small-vm/guest.py").read_text()
    assert all(f'"{unit.removesuffix(".service")}": ' in guest for unit in UNITS)


def test_the_probe_reaches_the_service_and_all_its_tries_are_counted():
    """The services do not see /var/tmp, where the lab puts the files; and guest.py knows how many things probe.py tries."""
    guest, probe = ((REPO / "evidence/fixes/network-services-sandbox/small-vm" / name).read_text() for name in ("guest.py", "probe.py"))
    assert "-I /run/lab/probe.py" in guest and 'Path("/run/lab/probe.py").write_bytes' in guest
    tries = re.findall(r'^        "([^"]+)": ', probe[probe.index("tries = {"):], re.M)
    assert f"len(lines) == {len(tries)}," in guest
    named = set(re.findall(r'"([^"]+)"', guest[guest.index("MAY = {"):guest.index("bad = 0")])) - {"wpa_supplicant", "avahi-daemon"}
    assert named < set(tries)
