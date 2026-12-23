"""The limits of the two services that read what comes from the radio and from the network (KI-352, D-306): the files, and the build's check that they fit the base."""
import importlib.util
import re
import shutil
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
    return tmp_path


def settings(unit):
    """Each word of the file with all its values."""
    found = {}
    for line in (FILES / f"{unit}.d" / OURS).read_text().splitlines():
        if line and line[0] not in "#[":
            word, _, value = line.partition("=")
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
    assert set(wifi["CapabilityBoundingSet"][0].split()) == {"CAP_NET_ADMIN", "CAP_NET_RAW", "CAP_CHOWN", "CAP_DAC_READ_SEARCH", "CAP_DAC_OVERRIDE"}
    assert "PrivateTmp" not in wifi and names["PrivateTmp"] == ["yes"]               # `wpa_cli` waits for its answers in a socket in /tmp
    assert wifi["ProtectHome"] == ["read-only"] and "/proc/sys/net" in wifi["ReadWritePaths"][0].split() and wifi["DeviceAllow"] == ["/dev/rfkill r"] and wifi["DevicePolicy"] == ["closed"]
    assert wifi["RuntimeDirectoryPreserve"] == ["yes"] and "AF_PACKET" in wifi["RestrictAddressFamilies"][0].split()
    # CAP_DAC_OVERRIDE: without it the service starts once and never again (its pid file)
    assert set(names["CapabilityBoundingSet"][0].split()) == {"CAP_SETUID", "CAP_SETGID", "CAP_SYS_CHROOT", "CAP_CHOWN", "CAP_KILL", "CAP_DAC_OVERRIDE"}
    assert names["ProtectHome"] == ["yes"] and names["ReadWritePaths"] == ["/run/avahi-daemon"] and names["PrivateDevices"] == ["yes"] and "AF_PACKET" not in names["RestrictAddressFamilies"][0].split()
    assert "chroot" in names["SystemCallFilter"][0].split() and "RuntimeDirectory" not in names          # systemd would delete the socket's folder at each stop


@pytest.mark.parametrize("unit", UNITS)
@pytest.mark.parametrize("line", ["NoNewPrivileges=yes", "NoNewPrivileges=true", " NoNewPrivileges = 1", "User=avahi", "DynamicUser=yes", "PAMName=x"])
@pytest.mark.parametrize("where", ["unit", "usr/lib", "etc"])
def test_the_build_stops_at_a_setting_that_keeps_systemds_domain(base, unit, line, where):
    if where == "unit":
        (base / ns.UNITS / unit).open("a").write(line + "\n")
    else:
        folder = base / where / f"systemd/system/{unit}.d"
        folder.mkdir(parents=True, exist_ok=True)
        (folder / "50-new.conf").write_text(f"[Service]\n{line}\n")
    assert f"{line.split('=')[0].strip()}: with it {unit} may stay in init_t" in ns.main(base)


@needs_analyze
@pytest.mark.parametrize("line", ["NoNewPrivileges=no", "NoNewPrivileges=false", "NoNewPrivileges=", "# NoNewPrivileges=yes", "ExecStartPre=-/usr/bin/true"])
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
