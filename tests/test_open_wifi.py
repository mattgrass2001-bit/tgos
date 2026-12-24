"""A Wi-Fi network without a password gets the firewall's zone "public" (KI-310, D-262): NetworkManager's script with stand-ins for nmcli and busctl. The VM case is a-wifi-network-without-a-password."""
import os
import re
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
SCRIPT = ROOT / "image/files/usr/lib/NetworkManager/dispatcher.d/pre-up.d/90-tgos-open-wifi"
NMCLI = '''#!/bin/bash
[[ $LC_ALL == C ]] || exit 2                                     # (its words are read)
[[ "$1 $2 $3 $4" == "connection modify --temporary uuid" ]] && { [[ $DEAF ]] && { echo "Error: not now" >&2; exit 1; }; echo "in memory: $5 $6 $7" >>"$DONE"; echo "Connection 'Lab' ($5) successfully modified."; exit; }
[[ $1 == -g && "$3 $4 $5 $6" == "connection show uuid u-1" ]] || exit 2
[[ $GONE ]] && { echo "Error: u-1 - no such connection profile." >&2; exit 10; }
case $2 in connection.type) echo "${TYPE-802-11-wireless}" ;; 802-11-wireless.mode) echo "${MODE-infrastructure}" ;; connection.zone) echo "$ZONE" ;; 802-11-wireless-security.key-mgmt) echo "$KEY" ;; *) exit 2 ;; esac
'''
BUSCTL = '''#!/bin/bash
[[ "$1 $2 $3 $4 $5 $6" == "--system --auto-start=no --timeout=10 call org.fedoraproject.FirewallD1 /org/fedoraproject/FirewallD1" ]] || exit 2
shift 6
case "$*" in
  "org.fedoraproject.FirewallD1 getDefaultZone") [[ $OFF == *asked* ]] && { echo "Call failed: The name is not activatable" >&2; exit 1; }; echo "s \\"${USUAL-FedoraWorkstation}\\"" ;;
  "org.fedoraproject.FirewallD1.zone changeZoneOfInterface ss "*) [[ $OFF == *told* ]] && { echo "Call failed" >&2; exit 1; }; echo "$5 $4" >>"$DONE"; echo "s \\"$4\\"" ;;
  *) exit 2 ;;
esac
'''


def run(tmp: Path, *words: str, uuid: str = "u-1", **about: str) -> tuple[subprocess.CompletedProcess, str]:
    """`firewalld.conf` in the folder TMP is the firewall's file, if the test has made one."""
    script = SCRIPT.read_text()
    assert script.count("/etc/") == script.count(" /etc/firewalld/firewalld.conf ")
    for name, text in {"nmcli": NMCLI, "busctl": BUSCTL, "script": script.replace("/etc/firewalld/", f"{tmp}/")}.items():
        (tmp / name).write_text(text)
        (tmp / name).chmod(0o755)
    done = subprocess.run([tmp / "script", *(words or ("wlan0", "pre-up"))], env={"PATH": f"{tmp}:{os.environ['PATH']}", "CONNECTION_UUID": uuid, "DONE": str(tmp / "done"), **about}, capture_output=True, text=True, timeout=20)
    return done, (tmp / "done").read_text() if (tmp / "done").exists() else ""


@pytest.mark.parametrize("card", ["wlan0", "wlp5s0"])
@pytest.mark.parametrize("about", [{}, {"KEY": "owe"}, {"MODE": ""}, {"MODE": "adhoc"}], ids=["open", "encrypted without a password", "no mode named", "ad hoc"])
def test_a_network_that_anybody_can_join_is_public(tmp_path, about, card):
    """At the firewall at once, and at NetworkManager, in memory and not in the network's file: NetworkManager gives the zone out again when firewalld loads its settings again, and at the next connection from the start."""
    done, changed = run(tmp_path, card, "pre-up", **about)
    assert done.returncode == 0 and changed == f"{card} public\nin memory: u-1 connection.zone public\n" and not done.stderr
    assert done.stdout.startswith(f"{card}: this Wi-Fi network has no password.") and '"public"' in done.stdout and done.stdout.count("\n") == 1


def test_a_networkmanager_that_does_not_take_it_leaves_the_firewall_closed(tmp_path):
    done, changed = run(tmp_path, DEAF="1")
    assert done.returncode and changed == "wlan0 public\n" and done.stderr and not done.stdout


@pytest.mark.parametrize("about", [{"KEY": "wpa-psk"}, {"KEY": "sae"}, {"KEY": "wpa-eap"}, {"KEY": "none"}, {"ZONE": "FedoraWorkstation"}, {"ZONE": "drop"}, {"ZONE": "public"}, {"MODE": "ap"}, {"TYPE": "802-3-ethernet"}, {"TYPE": "wireguard"},
                                   {"USUAL": "drop"}, {"USUAL": "home"}], ids=lambda x: "=".join(*x.items()))
def test_everything_else_is_left_alone(tmp_path, about):
    done, changed = run(tmp_path, **about)
    assert (done.returncode, changed, done.stdout) == (0, "", "")


@pytest.mark.parametrize("words, uuid", [(("wlan0", "up"), "u-1"), (("tun0", "vpn-pre-up"), "u-1"), (("wlan0", "pre-up"), ""), (("wlan0",), "u-1")])
def test_another_event_does_nothing(tmp_path, words, uuid):
    done, changed = run(tmp_path, *words, uuid=uuid)
    assert (done.returncode, changed) == (0, "")


def test_a_network_that_is_gone_is_said_and_never_called_done(tmp_path):
    done, changed = run(tmp_path, GONE="1")
    assert done.returncode and changed == "" and done.stderr and not done.stdout


@pytest.mark.parametrize("off", ["asked", "told", "asked and told"], ids=["back in the middle", "goes in the middle", "all the time"])
def test_a_firewall_that_starts_again_or_is_off_for_now_has_the_zone_from_networkmanager_when_it_is_back(tmp_path, off):
    """`systemctl restart firewalld`, or a person who stops it for a moment, while the PC joins the network. NetworkManager gives each connection's zone out when firewalld is back, and nobody else tells it which one."""
    (tmp_path / "firewalld.conf").write_text("# DefaultZone=drop\nDefaultZone=FedoraWorkstation\nMinimalMark=100\n")
    done, changed = run(tmp_path, OFF=off)
    told = "told" in off
    assert changed == ("" if told else "wlan0 public\n") + "in memory: u-1 connection.zone public\n" and done.stderr
    assert (done.returncode, bool(done.stdout)) == ((1, False) if told else (0, True))      # what goes wrong is never called done


@pytest.mark.parametrize("file", [None, "DefaultZone=home\n", "DefaultZone=FedoraWorkstation2\n", "#DefaultZone=FedoraWorkstation\n", ""], ids=["no firewalld", "another usual zone", "a zone with a longer name", "a remark", "an empty file"])
def test_a_pc_without_firewalld_or_with_another_zone_has_its_network_and_nothing_is_changed(tmp_path, file):
    if file is not None:
        (tmp_path / "firewalld.conf").write_text(file)
    done, changed = run(tmp_path, OFF="asked")
    assert (done.returncode, changed, done.stdout) == (0, "", "")


def test_networkmanager_runs_it():
    """NetworkManager skips a script that others may write to or that cannot be run, and one that is not under pre-up.d is not waited for."""
    assert os.access(SCRIPT, os.X_OK) and not SCRIPT.stat().st_mode & 0o022


BUILD = (ROOT / "image/build/build.sh").read_text()


@pytest.mark.parametrize("lost", [None, "etc/firewalld/firewalld.conf", "usr/lib/firewalld/zones/public.xml", "etc/systemd/system/dbus-org.freedesktop.nm-dispatcher.service"])
def test_a_base_with_another_firewall_stops_the_build(tmp_path, lost):
    step = re.search(r"^# --- 6g\. .*?(?=^# --- )", BUILD, re.M | re.S)[0]
    for name, text in {"etc/firewalld/firewalld.conf": "# DefaultZone=x\nDefaultZone=FedoraWorkstation\n", "usr/lib/firewalld/zones/public.xml": "<zone/>", "etc/systemd/system/dbus-org.freedesktop.nm-dispatcher.service": ""}.items():
        (tmp_path / name).parent.mkdir(parents=True, exist_ok=True)
        if name != lost:
            (tmp_path / name).write_text(text)
        elif name.endswith(".conf"):
            (tmp_path / name).write_text("DefaultZone=public\n")
    script = tmp_path / "usr/lib/NetworkManager/dispatcher.d/pre-up.d/90-tgos-open-wifi"
    script.parent.mkdir(parents=True)
    script.write_text("#!/usr/bin/bash\n")
    script.chmod(0o755)
    run = lambda: subprocess.run(["bash", "-euo", "pipefail", "-c", re.sub(r"(?<=[ >])/(?=etc/|usr/)", f"{tmp_path}/", step)], capture_output=True, text=True, timeout=20)
    done = run()
    assert (done.returncode, "D-262" in done.stderr) == ((1, True) if lost else (0, False))
    if not lost:
        script.chmod(0o644)                                                         # as build.sh installed it before E-389's last repair: NetworkManager passes over it
        done = run()
        assert done.returncode == 1 and "not executable" in done.stderr
