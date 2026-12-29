"""tools/first-start-report.py: a read-only report of a PC's first start of a new version, with the PC's names, ids and private
setup left out (E-225). Everything here runs on a made-up PC: files under tmp_path, the commands answered by a stand-in."""
import base64
import datetime
import hashlib
import importlib.util
import json
import os
import re
import resource
import signal
import struct
import sys
import threading
from pathlib import Path

import pytest

TOOL = Path(__file__).resolve().parents[1] / "tools" / "first-start-report.py"
spec = importlib.util.spec_from_file_location("first_start_report", TOOL)
fsr = importlib.util.module_from_spec(spec)
sys.modules["first_start_report"] = fsr
spec.loader.exec_module(fsr)

HOST, USER, USER2 = "gamer-rig", "alexq", "jordanp"
THIS_BOOT, OTHER_BOOT = "0b5e4a2c-7d1f-4c3e-9a8b-2f6d1e0c9b7a", "11111111-2222-4333-8444-555555555555"
ROOT_UUID = "1b2c3d4e-0000-4000-8000-123456789abc"
MAC = "a4:bb:6d:12:34:56"
DISK = "ata-Samsung_SSD_870_EVO_1TB_S6PUNX0R123456"
NEW_DIGEST, OLD_DIGEST = "sha256:" + "f0" * 32, "sha256:" + "2f" * 32
NOW_FILES, BEFORE_FILES = "c" * 64, "d" * 64
CMDLINE = (f"BOOT_IMAGE=(hd0,gpt2)/ostree/default-abc/vmlinuz-7.3.6 rhgb quiet root=UUID={ROOT_UUID} rw "
           f"ostree=/ostree/boot.1/default/{NOW_FILES}/0 lockdown=integrity amdgpu.ppfeaturemask=0xfff7bfff tgos.mode=protected")
BEFORE = (f"Linux version 7.2.9\nCommand line: BOOT_IMAGE=(hd0,gpt2)/ostree/default-abc/vmlinuz-7.2.9 root=UUID={ROOT_UUID} rw "
          f"ostree=/ostree/boot.0/default/{BEFORE_FILES}/0 amdgpu.runpm=0\nKernel command line: BOOT_IMAGE=(hd0,gpt2)/x "
          f"ostree=/ostree/boot.0/default/{BEFORE_FILES}/0\n")
GPU = "0000:03:00.0"
GPU_LINE = (f"{GPU}: runtime power management switched off for this boot: amdgpu uses ATPX for this card, on a PC that is not "
            "portable. The screen would not come back after the card powered down (KI-80)")
EK_SERIAL = 0x5EC2E7

VERSION, FIRST, START, WARN, NOW = ("A new version started", "First start of this version",
                                    "Status check during the start (tgos-status.service)",
                                    "No CryptographyDeprecationWarning in this start (KI-02)", "sudo tgos status now")
GPU_ROW, GREEN, ENTRIES, LOG, SYSTEM = ("Graphics card kept powered (KI-80)", "greenboot's health check of this start",
                                        "Boot entries and key file", "Event log fits the firmware's log area", "Start of the system")
NAMES = [VERSION, FIRST, START, WARN, NOW, GPU_ROW, GREEN, ENTRIES, LOG, SYSTEM]
TPM = "TPM (shown only)"


def ek_der() -> bytes:
    from cryptography import x509
    from cryptography.hazmat.primitives import hashes
    from cryptography.hazmat.primitives.asymmetric import ec
    from cryptography.hazmat.primitives.serialization import Encoding
    from cryptography.x509.oid import NameOID
    key = ec.generate_private_key(ec.SECP256R1())
    issuer = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "Test PTT CA")])
    now = datetime.datetime(2026, 1, 1, tzinfo=datetime.timezone.utc)
    cert = (x509.CertificateBuilder().subject_name(x509.Name([])).issuer_name(issuer).public_key(key.public_key())
            .serial_number(EK_SERIAL).not_valid_before(now).not_valid_after(now + datetime.timedelta(days=3650))
            .sign(key, hashes.SHA256()))
    return cert.public_bytes(Encoding.DER)


EK = ek_der()
PEM = "-----BEGIN CERTIFICATE-----\nMIIBszCCAVmgAwIBAgIDXsLn\n-----END CERTIFICATE-----"


def deployment(version, digest, booted=False, staged=False, packages=(), pinned=False):
    return {"version": version, "booted": booted, "staged": staged, "pinned": pinned, "checksum": "c" * 64,
            "container-image-reference": "ostree-image-signed:docker://ghcr.io/mattgrass2001-bit/tgos:stable",
            "container-image-reference-digest": digest, "requested-packages": list(packages), "requested-local-packages": [],
            "requested-base-removals": [], "requested-base-local-replacements": []}


def journal_json(*lines):
    """(time, message[, invocation id[, the field that holds it]]) -> journalctl -o json lines."""
    rows = []
    for t, m, *rest in lines:
        e = {"MESSAGE": m, "__MONOTONIC_TIMESTAMP": str(int(t * 1e6)), "_HOSTNAME": HOST, "_BOOT_ID": THIS_BOOT.replace("-", "")}
        inv = rest[0] if rest else "a1"
        if inv:
            e[rest[1] if len(rest) > 1 else "_SYSTEMD_INVOCATION_ID"] = inv
        rows.append(json.dumps(e) + "\n")
    return "".join(rows)


def tpm2_table(laml=65536, length=76, lasa=0x7E000000):
    t = bytearray(76)
    t[0:4] = b"TPM2"
    t[4:8] = length.to_bytes(4, "little")
    t[64:68] = laml.to_bytes(4, "little")
    t[68:76] = lasa.to_bytes(8, "little")
    return bytes(t)


def status(state="met", rc_checks="pass", mb1="pass"):
    return {"checks": [{"id": "PM-2", "title": "x", "status": rc_checks, "basis": "local", "detail": f"root=UUID={ROOT_UUID}",
                        "evidence": {"proc_cmdline": CMDLINE, "nic": MAC, "disk": DISK, "home": f"/var/home/{USER}/.steam",
                                     "owner": f"games of {USER2}", "db": PEM, "hostname": HOST}},
                       {"id": "TPM-1", "title": "y", "status": "pass", "basis": "local", "detail": "", "evidence": {}},
                       {"id": "MB-1", "title": "z", "status": mb1, "basis": "local", "detail": "", "evidence": {}}],
            "verdict": {"state": state, "failing": [] if state == "met" else ["PM-2"]},
            "last_attestation": {"result": {"subject": {"ek_pseudonym": "SECRETPSEUDONYM"}}},
            "last_attestation_check": {"boot": "CHECK-OF-THE-SAVED-RESULT"}, "tpm": {"manufacturer": "INTC"},
            "tpm_clock": {"clock": 123456, "reset_count": 4141, "restart_count": 3},
            "board": {"maker": "Gigabyte", "contact": f"{USER}@example.com"}}


STATUS_JOURNAL = ("journalctl", "-b", "-u", "tgos-status.service", "-o", "json", "--no-pager")
BOOT_JOURNAL = ("journalctl", "-b", "-o", "cat", "--no-pager")
PREVIOUS = ("journalctl", "-b", "-1", "-k", "-o", "cat", "--no-pager")
GPU_JOURNAL = ("journalctl", "-b", "-k", "-t", "tgos-gpu-runtime-pm", "-o", "cat", "--no-pager")
GREEN_SHOW = ("systemctl", "show", "greenboot-healthcheck.service", "--property=Result,ActiveState,ExecMainStatus")
GREEN_JOURNAL = ("journalctl", "-b", "-u", "greenboot-healthcheck.service", "-o", "cat", "--no-pager")
FAILED = ("systemctl", "--failed", "--plain", "--no-legend", "--no-pager")
RPM = ("rpm-ostree", "status", "--json")
STATUS_NOW = (fsr.TGOS, "status", "--json")
BOOTENTRIES = (fsr.TGOS, "bootentries", "status", "--json")
GETCAP = ("tpm2_getcap", "-T", "device:/dev/tpmrm0", "properties-fixed")
VIRT = ("systemd-detect-virt",)
# greenboot 0.16.4 and 0.16.6 at a good start after an update (evidence/fixes/boot-counting/sources, main.rs:332)
DISARM = "INFO  greenboot > Kernel booted successfully, disarming GRUB fallback before healthchecks"


class Stand:
    """The made-up PC's answers, one per read-only command."""

    def __init__(self):
        self.answers = {
            RPM: (0, json.dumps({"deployments": [
                deployment("45.20261207-tgos.0.1.8", NEW_DIGEST, booted=True, packages=["secret-package"]),
                deployment("45.20261125-tgos.0.1.7", OLD_DIGEST, packages=["secret-package"])]}), ""),
            VIRT: (1, "none\n", ""),
            PREVIOUS: (0, BEFORE, ""),
            STATUS_JOURNAL: (0, journal_json(
                (11.5, "Starting tgos-status.service - TGOS platform status snapshot...", "a1", "INVOCATION_ID"),
                (11.9, "waited 0.21 s for the end of processes from before the capability drop: plymouthd"),
                (12.4, "wrote /run/tgos/status.json: EAC v2 local verdict met"),
                (900.0, "waited 7.00 s for nothing in particular", "b2"),
                (900.5, "wrote /run/tgos/status.json: EAC v2 local verdict not_met; error: x", "b2")), ""),
            BOOT_JOURNAL: (0, f"Linux version 7.3.6\nsession opened for user {USER}\nlink {MAC} up\n", ""),
            STATUS_NOW: (0, json.dumps(status()), ""),
            GPU_JOURNAL: (0, GPU_LINE + "\n", ""),
            GREEN_SHOW: (0, "Result=success\nActiveState=active\nExecMainStatus=0\n", ""),
            GREEN_JOURNAL: (0, f"{DISARM}\nINFO  greenboot            > greenboot health-check passed.\n", ""),
            BOOTENTRIES: (0, json.dumps({
                "up_to_date": True, "key_entry": True, "errors": [],
                "key_file": {"state": "current", "path": "/boot/efi/TGOS-KERNEL-KEY.cer", "note": ""},
                "default_entries": [{"options": f"root=UUID={ROOT_UUID} rw tgos.mode=protected"}]}), ""),
            GETCAP: (0, 'TPM2_PT_MANUFACTURER:\n  raw: 0x494E5443\n  value: "INTC"\n', ""),
            ("systemd-analyze", "time"): (0, "Startup finished in 13.8s (firmware) + 3.1s (loader) + 21.6s (userspace) = 38.5s\n", ""),
            FAILED: (0, "", ""),
            ("systemctl", "show", "uupd.timer", "--property=UnitFileState,ActiveState"): (0, "UnitFileState=enabled\nActiveState=active\n", ""),
        }

    def __call__(self, argv):
        return self.answers[argv]


def write(root: Path, rel: str, content):
    p = root / rel
    p.parent.mkdir(parents=True, exist_ok=True)
    (p.write_bytes if isinstance(content, bytes) else p.write_text)(content)


def grubenv(*pairs: str) -> bytes:
    text = "# GRUB Environment Block\n" + "".join(f"{p}\n" for p in pairs)
    return (text + "#" * (1024 - len(text))).encode()


def pci(root: Path, slot, vendor="0x1002", cls="0x030000", control="on", driver="amdgpu"):
    base = f"sys/bus/pci/devices/{slot}"
    write(root, f"{base}/vendor", vendor + "\n")
    write(root, f"{base}/class", cls + "\n")
    write(root, f"{base}/power/control", control + "\n")
    write(root, f"{base}/power/runtime_status", "active\n")
    if driver:
        (root / base / "driver").symlink_to(f"../../../bus/pci/drivers/{driver}")


@pytest.fixture
def pc(tmp_path, monkeypatch):
    for v in ("SUDO_UID", "SUDO_GID", "SUDO_USER"):
        monkeypatch.delenv(v, raising=False)
    root = tmp_path / "pc"
    write(root, "etc/hostname", "")
    write(root, "proc/sys/kernel/hostname", HOST + "\n")
    write(root, "etc/passwd", f"root:x:0:0:root:/root:/bin/bash\n{USER}:x:1000:1000::/var/home/{USER}:/bin/bash\n"
                              f"{USER2}:x:1001:1001::/var/home/jp:/bin/bash\nnobody:x:65534:65534::/:/sbin/nologin\n")
    write(root, "etc/adjtime", "0.0 0 0.0\n0\nLOCAL\n")
    write(root, "proc/cmdline", CMDLINE + "\n")
    write(root, "proc/sys/kernel/random/boot_id", THIS_BOOT + "\n")
    write(root, "proc/uptime", "312.5 600.0\n")
    snap = status() | {"meta": {"boot_id": THIS_BOOT, "boot_time": 1_800_000_000, "generated_at": 1_800_000_014}}
    write(root, "run/tgos/status.json", json.dumps(snap))
    write(root, "sys/kernel/security/tpm0/binary_bios_measurements", b"\0" * 54507)
    write(root, "sys/firmware/acpi/tables/TPM2", tpm2_table())
    pci(root, GPU)
    pci(root, "0000:00:02.0", vendor="0x8086", control="auto", driver="i915")
    pci(root, "0000:03:00.1", cls="0x040300", control="auto", driver="snd_hda_intel")
    write(root, "boot/grub2/grubenv", grubenv("saved_entry=ostree-1", "boot_success=1", f"kernelopts=root=UUID={ROOT_UUID} rw",
                                              "menu_auto_hide=1"))
    write(root, "boot/grub2/grub.cfg", "if [ -n \"${boot_counter}\" ]; then\n  decrement boot_counter\nfi\n"
                                       "set boot_success=0\nsave_env boot_success### END 08_greenboot.cfg ###\n")
    stand = Stand()
    p = fsr.PC(root=root, run=stand, ek=lambda: EK)
    p.stand = stand
    return p


def run(pc, tmp_path, name="out"):
    out = tmp_path / name
    rc = fsr.main([str(out)], pc=pc, when=1_800_000_312)
    return rc, out


def everything(out: Path) -> str:
    return "\n".join(f.read_text() for f in sorted(out.rglob("*")) if f.is_file())


def row(out: Path, name: str) -> list[str]:
    for line in (out / "report.md").read_text().splitlines():
        if line.startswith(f"| {name} |"):
            return [c.strip() for c in line.strip("|").split(" | ")]
    raise AssertionError(f"no row {name}")


def fails(pc, tmp_path, name, state, folder="out"):
    """The one row that is not PASS, and the report's exit code 1."""
    rc, out = run(pc, tmp_path, folder)
    assert rc == 1 and row(out, name)[1] == state
    assert [n for n in NAMES if row(out, n)[1] != "PASS"] == [name]
    return row(out, name)[2]


def passes(pc, tmp_path, name, state="PASS", folder="out"):
    """The row in `state` (PASS or INFO), every other row PASS, and the report's exit code 0."""
    rc, out = run(pc, tmp_path, folder)
    assert rc == 0 and row(out, name)[1] == state
    assert [n for n in NAMES if row(out, n)[1] != "PASS"] == ([] if state == "PASS" else [name])
    return row(out, name)[2]


# --- a good first start -------------------------------------------------------------------------------------------------------------
def test_a_good_first_start_passes_every_check(pc, tmp_path):
    rc, out = run(pc, tmp_path)
    assert rc == 0
    report = (out / "report.md").read_text()
    assert report.startswith("# First start of TGOS 0.1.8 (PHYSICAL, 2027-01-15 08:05 UTC)\n")
    for name in NAMES:
        assert row(out, name)[1] == "PASS", name
    assert row(out, TPM)[1] == "INFO"
    assert report.endswith("## Ready to commit?\n\nYes: the search of CONTRIBUTING.md rule 4's kinds and for this PC's names found nothing.\n")
    assert sorted(p.name for p in (out / "raw").iterdir()) == sorted([
        "versions.txt", "tgos-status-journal.txt", "status-file.json", "tgos-status-now.json", "gpu.txt", "greenboot.txt",
        "bootentries.json", "tpm-properties-fixed.txt", "system.txt", "cmdline.txt"])


def test_what_each_row_says(pc, tmp_path):
    _, out = run(pc, tmp_path)
    assert row(out, VERSION)[2] == ("running 45.20261207-tgos.0.1.8 (sha256:f0f0f0f0f0f0...); other entry 45.20261125-tgos.0.1.7 "
                                    "(sha256:2f2f2f2f2f2f...); loaded none")
    assert row(out, FIRST)[2] == ("kernel and initramfs of this start cccccccccccc..., of the previous start of Linux dddddddddddd...: "
                                  "the previous start ran another deployment")
    assert row(out, START)[2] == ("first run's snapshot at 12.4 s: verdict met; it waited 0.21 s for the end of processes from before the "
                                  "capability drop: plymouthd; 1 later run (Refresh) not judged; the dashboard's file "
                                  "/run/tgos/status.json: verdict met, taken 14 s after the start")
    assert row(out, WARN)[2] == "none in 3 lines of this start's journal"
    assert row(out, NOW)[2] == "exit 0, verdict met; every check pass or n/a"
    assert row(out, GPU_ROW)[2] == (f"{GPU}: switched off for this boot, power/control on; amdgpu.runpm=0 is not on the command line; "
                                    "amdgpu.ppfeaturemask=0xfff7bfff kept")
    assert row(out, GREEN)[2] == ("passed; unit Result=success ActiveState=active; GRUB's environment: saved_entry=ostree-1, "
                                  "boot_success=1, menu_auto_hide=1; /boot/grub2/grub.cfg: 2 lines with boot_counter (greenboot's "
                                  "counting), the glued line 'save_env boot_success### END ...' of greenboot 0.16.5 and older (E-177 "
                                  "fact 2)")
    assert row(out, ENTRIES)[2] == "mode protected; General block up to date: True; key entry: True; key file: current; exit 0"
    assert row(out, LOG)[2].startswith("event log 54,507 bytes; the firmware's minimum log area (LAML) 65,536 bytes; 11,029 bytes left.")
    assert row(out, SYSTEM)[2] == ("0 failed units; Startup finished in 13.8s (firmware) + 3.1s (loader) + 21.6s (userspace) = 38.5s; "
                                   "clock chip LOCAL; uupd.timer UnitFileState=enabled ActiveState=active")
    assert row(out, TPM)[2] == ("tpm2_getcap exit 0, manufacturer INTC; EK certificate (RSA, NV 0x01C00002; neither it nor its serial "
                                "number is stored): issuer CN=Test PTT CA")


def test_the_terminal_gets_the_same_scrubbed_rows(pc, tmp_path, capsys):
    run(pc, tmp_path)
    shown = capsys.readouterr().out
    assert "PASS      greenboot's health check of this start: passed;" in shown and f"written: {tmp_path}/out/report.md" in shown
    for private in (HOST, USER, USER2, ROOT_UUID, THIS_BOOT, MAC):
        assert private not in shown


# --- it only reads ------------------------------------------------------------------------------------------------------------------
def test_it_runs_only_read_only_commands_each_once_and_writes_only_its_folder(pc, tmp_path):
    before = {p: p.read_bytes() for p in pc.root.rglob("*") if p.is_file()}
    run(pc, tmp_path)
    assert sorted(pc.commands) == sorted(fsr.READ_ONLY)                # each command once, and nothing else
    assert {p: p.read_bytes() for p in pc.root.rglob("*") if p.is_file()} == before
    assert sorted(p.name for p in tmp_path.iterdir()) == ["out", "pc"]


@pytest.mark.parametrize("argv", [("rpm-ostree", "upgrade"), ("systemctl", "reboot"), ("grub2-editenv", "/boot/grub2/grubenv", "list"),
                                  (fsr.TGOS, "attest"), ("tpm2_nvread", "0x01c00002"), ("tpm2_getcap", "properties-fixed")])
def test_a_command_that_is_not_in_the_list_is_refused(pc, argv):
    with pytest.raises(AssertionError):
        pc.sh(*argv)
    assert pc.commands == []


def test_the_read_only_commands_are_these():
    words = {w for argv in fsr.READ_ONLY for w in argv}
    assert not words & {"upgrade", "rollback", "reboot", "start", "stop", "restart", "set", "unset", "attest", "regenerate", "remove",
                        "deploy", "rebase", "switch", "kargs", "cleanup", "nvwrite", "evictcontrol", "clear", "grub2-editenv"}
    assert {argv[0] for argv in fsr.READ_ONLY} == {"rpm-ostree", "systemd-detect-virt", "journalctl", fsr.TGOS, "systemctl",
                                                   "tpm2_getcap", "systemd-analyze"}
    assert [a for a in fsr.READ_ONLY if a[0] == "systemctl"] == [GREEN_SHOW, FAILED,
                                                                 ("systemctl", "show", "uupd.timer", "--property=UnitFileState,ActiveState")]
    assert GETCAP in fsr.READ_ONLY                                     # always the kernel's resource manager (review F8)


# --- what never reaches the folder --------------------------------------------------------------------------------------------------
def test_names_ids_and_home_folders_are_replaced(pc, tmp_path):
    _, out = run(pc, tmp_path)
    text = everything(out)
    for private in (HOST, USER, USER2, ROOT_UUID, THIS_BOOT, MAC, DISK, f"{USER}@example.com", "/var/home/", "/home/", "BEGIN CERTIFICATE"):
        assert private.lower() not in text.lower(), private
    for left in ("root=UUID=<uuid>", "<mac>", "<certificate removed>", "games of user", "<disk id>", "<home>/.steam", "<e-mail>"):
        assert left in text, left


def test_the_tpms_reset_count_is_cut(pc, tmp_path):
    _, out = run(pc, tmp_path)
    assert json.loads((out / "raw/status-file.json").read_text())["tpm_clock"] == {"clock": 123456, "reset_count": "(cut)",
                                                                                   "restart_count": 3}
    assert "4141" not in everything(out)


def test_local_rpm_ostree_changes_are_counted_never_named(pc, tmp_path):
    _, out = run(pc, tmp_path)
    assert "secret-package" not in everything(out)
    assert "local rpm-ostree changes (counted, not named): packages 1, local-packages 0, base-removals 0, base-local-replacements 0" in \
        (out / "raw/versions.txt").read_text()


def test_the_saved_attestation_and_the_ek_certificate_are_not_stored(pc, tmp_path):
    _, out = run(pc, tmp_path)
    text = everything(out)
    assert "SECRETPSEUDONYM" not in text and "CHECK-OF-THE-SAVED-RESULT" not in text
    assert json.loads((out / "raw/tgos-status-now.json").read_text())["last_attestation"] == "left out by tools/first-start-report.py"
    assert json.loads((out / "raw/status-file.json").read_text())["last_attestation"] == "left out by tools/first-start-report.py"
    assert base64.b64encode(EK).decode()[:40] not in text and EK.hex()[:40] not in text.lower()
    assert str(EK_SERIAL) not in text and f"{EK_SERIAL:x}" not in text.lower()          # review F10


def test_a_host_name_with_a_domain_and_the_one_in_etc_hostname_are_replaced(pc, tmp_path):
    write(pc.root, "etc/hostname", "den-pc.home.arpa\n")
    write(pc.root, "proc/sys/kernel/hostname", "gamer-rig.lan\n")
    s = status()
    s["checks"][1]["detail"] = "seen on den-pc.home.arpa and den-pc, and gamer-rig.lan and GAMER-RIG"
    pc.stand.answers[STATUS_NOW] = (0, json.dumps(s), "")
    assert fsr.names(pc)[:4] == ["den-pc.home.arpa", "gamer-rig.lan", "gamer-rig", "jordanp"]
    rc, out = run(pc, tmp_path)
    text = everything(out)
    assert rc == 0 and "den-pc" not in text and "gamer-rig" not in text.lower() and "arpa" not in text
    assert "seen on user and user, and user and user" in text


def test_names_shorter_than_three_letters_and_the_default_host_names_are_kept(pc, tmp_path):
    write(pc.root, "proc/sys/kernel/hostname", "bazzite\n")
    assert fsr.names(pc) == [USER2, USER]                             # not "jp", the home folder of USER2
    _, out = run(pc, tmp_path)
    assert "ghcr.io/mattgrass2001-bit/tgos:stable" in (out / "raw/versions.txt").read_text()


def test_names_never_change_the_reports_own_words(pc, tmp_path):
    """A user named like a word of the report changes only what was read from the PC (review F12)."""
    write(pc.root, "etc/passwd", "pass:x:1000:1000::/var/home/pass:/bin/bash\nfirst:x:1001:1001::/var/home/first:/bin/bash\n"
                                 "protected:x:1002:1002::/var/home/x:/bin/bash\n")
    rc, out = run(pc, tmp_path)
    report = (out / "report.md").read_text()
    assert rc == 3 and report.startswith("# First start of TGOS 0.1.8 (PHYSICAL, ")
    assert [row(out, n)[:2] for n in NAMES] == [[n, "PASS"] for n in NAMES]
    assert row(out, ENTRIES)[2].startswith("mode user;")              # read from the PC: replaced
    assert "Ready to commit?\n\n**NO.**" in report                     # and the search still names every place


def test_systemds_escaped_unit_names_are_unescaped_and_not_named(pc, tmp_path):
    """Units of disks carry their ids, in systemd's \\x2d form (review F1)."""
    cryptsetup = "systemd-cryptsetup@luks\\x2d" + ROOT_UUID.replace("-", "\\x2d") + ".service"
    disk = "dev-disk-by\\x2did-ata\\x2dSamsung_SSD_870_EVO_1TB_S6PUNX0R123456.device"
    pc.stand.answers[FAILED] = (0, f"{cryptsetup} loaded failed failed Cryptography Setup\n{disk} loaded failed failed X\n"
                                   "tgos-status.service loaded failed failed TGOS\n", "")
    seen = fails(pc, tmp_path, SYSTEM, "FAIL")
    assert seen.startswith("3 failed units: tgos-status.service and 2 others not named here (a unit's name can carry a disk id or a "
                           "folder's name; `systemctl --failed` shows them);")
    assert fsr.scrubber([])(f"{cryptsetup} {disk}") == "systemd-cryptsetup@luks-<uuid>.service dev-disk-by-id-<disk id>"


@pytest.mark.parametrize("text, hit", [
    ("nothing here", False), ("metadata-store and update-data-1", False),
    ("/home/", True), ("/var/home", True), ("/VAR/HOME", True),
    ("mail Someone@Example.COM", True), ("aa:BB:cc:dd:EE:", True),
    ("-----BEGIN CERTIFICATE-----", True), ("begin certificate", True),
    ("by-id/ata-x", True), ("WWN-0x5002538e", True), ("dev-disk-by\\x2did-ata\\x2dSamsung", True), ("wwn\\x2d0x5", True)])
def test_the_search_finds_each_kind_of_rule_4(text, hit):
    assert fsr.search({"a.txt": f"first\n{text}\n"}, []) == (["a.txt:2"] if hit else [])


def test_the_search_looks_for_the_pcs_names_too():
    files = {"b.txt": "x\n", "a.txt": "nothing\nfiles of Alexq here\nalexqz is another word\n"}
    assert fsr.search(files, [USER]) == ["a.txt:2"] and fsr.search(files, []) == []


@pytest.mark.parametrize("text, scrubbed", [
    ("-----BEGIN CERTIFICATE-----\nMIIBsz\n-----END CERTIFICATE-----\nnext", "<certificate removed>\nnext"),
    ("cut: -----BEGIN CERTIFICATE-----\nMIIBsz", "cut: <certificate removed>\nMIIBsz"),
    ("/home/alexq/x and /var/home/alexq", "<home>/x and <home>"),
    (f"UUID={ROOT_UUID.upper()}", "UUID=<uuid>"), (f"{MAC.upper()} and {MAC.replace(':', '-')}", "<mac> and <mac>"),
    ("nvme-WDC_WDS100T2B0C_12345 and wwn-0x5002538e40a1b2c3", "<disk id> and <disk id>"),
    ('"reset_count": 17, "reset_count": "18"', '"reset_count": "(cut)", "reset_count": "(cut)"'),
    ("x@y.org", "<e-mail>")])
def test_the_scrubber(text, scrubbed):
    assert fsr.scrubber([])(text) == scrubbed


def test_a_private_leftover_stops_the_commit(pc, tmp_path):
    s = status()
    s["checks"][1]["detail"] = "by-id wwn-unknownform and /dev/disk/by-id/ata-short"
    pc.stand.answers[STATUS_NOW] = (0, json.dumps(s), "")
    rc, out = run(pc, tmp_path)
    report = (out / "report.md").read_text()
    assert rc == 3 and "**NO.** The search found" in report and "raw/tgos-status-now.json:" in report
    assert "wwn-unknownform" not in report                            # the place is named, never the text


# --- the version and whether it is its first start ----------------------------------------------------------------------------------
def deps(*ds):
    return (0, json.dumps({"deployments": list(ds)}), "")


def test_a_running_version_that_is_not_the_default_fails(pc, tmp_path):
    pc.stand.answers[RPM] = deps(deployment("45.20261207-tgos.0.1.9", NEW_DIGEST), deployment("45.20261207-tgos.0.1.8", OLD_DIGEST, booted=True))
    assert "not the default entry" in fails(pc, tmp_path, VERSION, "FAIL")


@pytest.mark.parametrize("other", ["45.20261207-tgos.0.1.8", "45.20261207-tgos.0.1.9", "41.20250101.0", None])
def test_no_change_to_a_newer_version_is_not_seen(pc, tmp_path, other):
    ds = [deployment("45.20261207-tgos.0.1.8", NEW_DIGEST, booted=True)] + ([deployment(other, OLD_DIGEST)] if other else [])
    pc.stand.answers[RPM] = deps(*ds)
    assert fails(pc, tmp_path, VERSION, "NOT SEEN").endswith("No change to a newer TGOS version is seen in the boot entries")


NEWER = "sha256:" + "9" * 64


def test_a_pre_release_and_the_version_after_it(pc, tmp_path):
    """D-425: a developer build has the number of the version it leads up to. The report names it, and the published version after it counts as new."""
    old, dev = deployment("45.20261207-tgos.0.1.8", OLD_DIGEST), deployment("45.20261207-tgos.0.1.9", NEWER)
    dev["container-image-reference"] = "ostree-image-signed:docker://ghcr.io/mattgrass2001-bit/tgos-dev:latest"
    pc.stand.answers[RPM] = deps(dev | {"booted": True}, old)
    out = run(pc, tmp_path)[1]
    assert (out / "report.md").read_text().startswith("# First start of TGOS 0.1.9-pre-release-999999999999 (")
    pc.stand.answers[RPM] = deps(deployment("45.20261207-tgos.0.1.9", NEW_DIGEST, booted=True), dev, old)
    assert fsr.check_version(pc)[0].state == "PASS"
    pc.stand.answers[RPM] = deps(dev | {"booted": True}, deployment("45.20261207-tgos.0.1.9", NEW_DIGEST))
    assert fsr.check_version(pc)[0].state == "NOT SEEN"


def test_the_other_entry_is_the_one_after_the_running_version_not_a_pinned_one(pc, tmp_path):
    pc.stand.answers[RPM] = deps(deployment("45.20261207-tgos.0.1.8", NEW_DIGEST, booted=True), deployment("45.20261125-tgos.0.1.7", OLD_DIGEST),
                                 deployment("45.20261230-tgos.0.1.9", NEWER, pinned=True))
    assert "other entry 45.20261125-tgos.0.1.7" in passes(pc, tmp_path, VERSION)


def test_a_newer_entry_after_the_running_version_is_not_a_change(pc, tmp_path):
    pc.stand.answers[RPM] = deps(deployment("45.20261207-tgos.0.1.8", NEW_DIGEST, booted=True), deployment("45.20261230-tgos.0.1.9", NEWER),
                                 deployment("45.20261125-tgos.0.1.7", OLD_DIGEST, pinned=True))
    assert "other entry 45.20261230-tgos.0.1.9" in fails(pc, tmp_path, VERSION, "NOT SEEN")


def test_a_loaded_update_is_named_and_does_not_count_as_an_entry(pc, tmp_path):
    pc.stand.answers[RPM] = deps(deployment("45.20261220-tgos.0.1.9", "sha256:" + "ab" * 32, staged=True),
                                 deployment("45.20261207-tgos.0.1.8", NEW_DIGEST, booted=True),
                                 deployment("45.20261125-tgos.0.1.7", OLD_DIGEST))
    assert passes(pc, tmp_path, VERSION).endswith("loaded 45.20261220-tgos.0.1.9 (sha256:abababababab...)")


def test_rpm_ostree_without_an_answer_is_not_seen(pc, tmp_path):
    pc.stand.answers[RPM] = (1, "", "error: Couldn't start daemon")
    rc, out = run(pc, tmp_path)
    assert rc == 1 and row(out, VERSION) == [VERSION, "NOT SEEN", "rpm-ostree status --json gave no deployments (exit 1; error: "
                                                                  "Couldn't start daemon)"]
    assert (out / "report.md").read_text().startswith("# First start of TGOS unknown (PHYSICAL, ")


def test_a_second_start_of_the_same_version_is_not_its_first(pc, tmp_path):
    pc.stand.answers[PREVIOUS] = (0, BEFORE.replace(BEFORE_FILES, NOW_FILES), "")
    assert fails(pc, tmp_path, FIRST, "NOT SEEN").endswith(": not shown that this is the first start of the running deployment")


def test_the_first_command_line_line_of_the_previous_start_is_read(pc, tmp_path):
    pc.stand.answers[PREVIOUS] = (0, f"Kernel command line: ostree=/ostree/boot.0/default/{BEFORE_FILES}/0\n"
                                     f"Command line: ostree=/ostree/boot.0/default/{NOW_FILES}/0\n", "")
    assert passes(pc, tmp_path, FIRST).endswith("the previous start ran another deployment")


def test_no_earlier_start_in_the_journal_is_not_seen(pc, tmp_path):
    pc.stand.answers[PREVIOUS] = (1, "", "Data from the specified boot (-1) is not available: No such boot ID in journal\nmore")
    assert fails(pc, tmp_path, FIRST, "NOT SEEN") == ("the journal has no earlier start of Linux with its command line (exit 1; Data "
                                                      "from the specified boot (-1) is not available: No such boot ID in journal)")


def test_a_command_line_without_an_ostree_path_is_not_seen(pc, tmp_path):
    write(pc.root, "proc/cmdline", CMDLINE.replace(f"ostree=/ostree/boot.1/default/{NOW_FILES}/0", "") + "\n")
    assert fails(pc, tmp_path, FIRST, "NOT SEEN") == "the kernel command line has no ostree= path"


@pytest.mark.parametrize("answer, heading", [((0, "kvm\n", ""), "(VIRTUAL, kvm, "),
                                             ((None, "", "FileNotFoundError: systemd-detect-virt"),
                                              "(level unknown: systemd-detect-virt did not answer, "),
                                             ((1, "", ""), "(level unknown: systemd-detect-virt did not answer, ")])
def test_the_heading_says_where_it_ran(pc, tmp_path, answer, heading):
    pc.stand.answers[VIRT] = answer
    rc, out = run(pc, tmp_path)
    assert rc == 0 and (out / "report.md").read_text().startswith(f"# First start of TGOS 0.1.8 {heading}2027-01-15 08:05 UTC)")


# --- the start's own status check ---------------------------------------------------------------------------------------------------
@pytest.mark.parametrize("verdict", ["not_met", "met_on_virtual_tpm"])
def test_a_status_check_of_the_start_that_is_not_met_fails(pc, tmp_path, verdict):
    pc.stand.answers[STATUS_JOURNAL] = (0, journal_json((12.4, f"wrote /run/tgos/status.json: EAC v2 local verdict {verdict}"),
                                                        (900.0, "wrote /run/tgos/status.json: EAC v2 local verdict met", "b2")), "")
    assert fails(pc, tmp_path, START, "FAIL").startswith(f"first run's snapshot at 12.4 s: verdict {verdict}; it waited for nothing; "
                                                         "1 later run (Refresh) not judged;")


def test_a_refresh_does_not_stand_in_for_the_starts_own_run(pc, tmp_path):
    """Review F2: the start's run wrote nothing, the dashboard's Refresh later wrote met."""
    pc.stand.answers[STATUS_JOURNAL] = (0, journal_json((11.5, "Starting tgos-status.service ...", "a1", "INVOCATION_ID"),
                                                        (11.6, "Traceback (most recent call last):"),
                                                        (900.0, "wrote /run/tgos/status.json: EAC v2 local verdict met", "b2"),
                                                        (950.0, "wrote /run/tgos/status.json: EAC v2 local verdict met", "c3")), "")
    assert fails(pc, tmp_path, START, "FAIL").startswith("the unit's first run at 11.5 s wrote no snapshot; 2 later runs (Refresh) not "
                                                         "judged; the dashboard's file")


def test_what_the_start_waited_for_is_its_own_runs(pc, tmp_path):
    pc.stand.answers[STATUS_JOURNAL] = (0, journal_json((12.4, "wrote /run/tgos/status.json: EAC v2 local verdict met"),
                                                        (899.0, "waited 9.00 s for x", "b2"),
                                                        (900.0, "wrote /run/tgos/status.json: EAC v2 local verdict met", "b2")), "")
    assert "verdict met; it waited for nothing; 1 later run" in passes(pc, tmp_path, START)


def test_a_start_that_did_not_wait_says_so(pc, tmp_path):
    """src/tgos/dashboard/helper.py's line when it could not wait."""
    pc.stand.answers[STATUS_JOURNAL] = (0, journal_json((12.0, "did not wait for processes from before the capability drop: "
                                                               "PermissionError(13)"),
                                                        (12.4, "wrote /run/tgos/status.json: EAC v2 local verdict met")), "")
    assert passes(pc, tmp_path, START).startswith("first run's snapshot at 12.4 s: verdict met; it did not wait for processes from "
                                                  "before the capability drop: PermissionError(13); the dashboard's file")


def test_a_journal_without_invocation_ids_is_one_run(pc, tmp_path):
    pc.stand.answers[STATUS_JOURNAL] = (0, journal_json((12.4, "wrote /run/tgos/status.json: EAC v2 local verdict met", None),
                                                        (900.0, "wrote /run/tgos/status.json: EAC v2 local verdict not_met", None)), "")
    assert passes(pc, tmp_path, START).startswith("first run's snapshot at 12.4 s: verdict met; it waited for nothing; the dashboard's")


def test_a_message_journalctl_gives_as_bytes_is_read(pc, tmp_path):
    lines = journal_json((12.0, list(b"waited 0.10 s for the end of processes from before the capability drop: \xff")),
                         (12.4, list(b"wrote /run/tgos/status.json: EAC v2 local verdict met")))
    pc.stand.answers[STATUS_JOURNAL] = (0, lines + "not json\n[1, 2]\n", "")
    assert passes(pc, tmp_path, START).startswith("first run's snapshot at 12.4 s: verdict met; it waited 0.10 s for the end of "
                                                  "processes from before the capability drop: \ufffd;")


def test_no_run_of_the_unit_is_not_seen(pc, tmp_path):
    pc.stand.answers[STATUS_JOURNAL] = (0, "", "")
    assert fails(pc, tmp_path, START, "NOT SEEN") == ("no run of the unit in this start's journal; the dashboard's file "
                                                      "/run/tgos/status.json: verdict met, taken 14 s after the start")


def test_a_status_file_of_another_start_is_named_so(pc, tmp_path):
    write(pc.root, "run/tgos/status.json", json.dumps(status() | {"meta": {"boot_id": OTHER_BOOT, "boot_time": 1, "generated_at": 2}}))
    assert passes(pc, tmp_path, START).endswith("verdict met, NOT of this start")


def test_a_missing_status_file_is_named_so(pc, tmp_path):
    (pc.root / "run/tgos/status.json").unlink()
    assert passes(pc, tmp_path, START).endswith("the dashboard's file /run/tgos/status.json is missing or unreadable")


# --- the warning and the status now -------------------------------------------------------------------------------------------------
def test_the_cryptography_warning_fails(pc, tmp_path):
    pc.stand.answers[BOOT_JOURNAL] = (0, "a\n/usr/lib/tgos/src/tgos/status/ekroca.py:88: CryptographyDeprecationWarning: Parsed a "
                                         "serial number which wasn't positive\n", "")
    assert fails(pc, tmp_path, WARN, "FAIL") == "1 of 2 lines of this start's journal"


def test_a_search_for_the_warning_is_not_the_warning(pc, tmp_path):
    """Review F11: sudo logs the command that looked for it."""
    pc.stand.answers[BOOT_JOURNAL] = (0, "a\n  user : TTY=pts/0 ; PWD=/root ; USER=root ; COMMAND=/usr/bin/journalctl -b -g "
                                         "CryptographyDeprecationWarning\n", "")
    assert passes(pc, tmp_path, WARN) == "none in 2 lines of this start's journal"


def test_an_empty_journal_is_not_seen(pc, tmp_path):
    pc.stand.answers[BOOT_JOURNAL] = (0, "", "")
    assert fails(pc, tmp_path, WARN, "NOT SEEN") == "this start's journal has no lines"


@pytest.mark.parametrize("answer", [(1, "", "Failed to connect to bus"), (None, "", "FileNotFoundError: journalctl")])
def test_a_journal_that_does_not_answer_is_not_seen(pc, tmp_path, answer):
    pc.stand.answers[BOOT_JOURNAL] = answer
    assert fails(pc, tmp_path, WARN, "NOT SEEN").startswith("journalctl failed: ")


def test_tgos_status_not_met_fails(pc, tmp_path):
    pc.stand.answers[STATUS_NOW] = (1, json.dumps(status("not_met", "fail")), "")
    assert fails(pc, tmp_path, NOW, "FAIL") == "exit 1, verdict not_met; not pass: PM-2 fail"


@pytest.mark.parametrize("rc, verdict", [(1, "met"), (0, "met_on_virtual_tpm"), (3, "met_on_virtual_tpm")])
def test_tgos_status_needs_both_exit_0_and_met(pc, tmp_path, rc, verdict):
    pc.stand.answers[STATUS_NOW] = (rc, json.dumps(status(verdict)), "")
    fails(pc, tmp_path, NOW, "FAIL")


def test_tgos_status_without_json_is_not_seen(pc, tmp_path):
    pc.stand.answers[STATUS_NOW] = (2, "", "Traceback")
    rc, out = run(pc, tmp_path)
    assert rc == 1 and row(out, NOW)[1:] == ["NOT SEEN", "no JSON (exit 2; Traceback)"]


# --- the graphics card --------------------------------------------------------------------------------------------------------------
def test_the_workaround_on_the_command_line_fails(pc, tmp_path):
    write(pc.root, "proc/cmdline", CMDLINE + " amdgpu.runpm=0\n")
    assert "amdgpu.runpm=0 IS on the command line" in fails(pc, tmp_path, GPU_ROW, "FAIL")


def test_a_card_without_a_line_of_the_rule_is_not_seen(pc, tmp_path):
    pc.stand.answers[GPU_JOURNAL] = (0, "", "")
    assert fails(pc, tmp_path, GPU_ROW, "NOT SEEN").startswith(f"{GPU}: no line of the rule, power/control on;")


def test_a_card_left_to_power_down_fails(pc, tmp_path):
    write(pc.root, f"sys/bus/pci/devices/{GPU}/power/control", "auto\n")
    assert fails(pc, tmp_path, GPU_ROW, "FAIL").startswith(f"{GPU}: switched off for this boot, power/control auto;")


def test_a_card_that_powered_down_before_the_rule_fails(pc, tmp_path):
    pc.stand.answers[GPU_JOURNAL] = (0, f"{GPU}: runtime power management unchanged: amdgpu uses ATPX for this card, on a PC that is "
                                        "not portable, but the card's runtime power state is already 'suspended': it powered down\n", "")
    assert fails(pc, tmp_path, GPU_ROW, "FAIL").startswith(f"{GPU}: the rule came too late, the card had powered down already;")


def test_a_card_that_does_not_need_the_rule_is_info(pc, tmp_path):
    """Review F13: BACO, laptops and APUs rightly keep amdgpu's setting."""
    write(pc.root, f"sys/bus/pci/devices/{GPU}/power/control", "auto\n")
    pc.stand.answers[GPU_JOURNAL] = (0, f"{GPU}: runtime power management unchanged: amdgpu does not use ATPX for this card\n", "")
    assert passes(pc, tmp_path, GPU_ROW, "INFO").startswith(f"{GPU}: not needed here (amdgpu does not use ATPX for this card);")


def test_no_amd_card_is_not_seen(pc, tmp_path):
    write(pc.root, f"sys/bus/pci/devices/{GPU}/vendor", "0x10de\n")
    assert fails(pc, tmp_path, GPU_ROW, "NOT SEEN") == "no AMD display device"


def second_card(pc, line=None, control="auto", driver="amdgpu"):
    pci(pc.root, "0000:0c:00.0", control=control, driver=driver)
    if line:
        pc.stand.answers[GPU_JOURNAL] = (0, f"{GPU_LINE}\n0000:0c:00.0: runtime power management {line}\n", "")


def test_two_cards_each_with_its_line(pc, tmp_path):
    second_card(pc, "unchanged: amdgpu does not use ATPX for this card")
    assert passes(pc, tmp_path, GPU_ROW).startswith(f"{GPU}: switched off for this boot, power/control on; 0000:0c:00.0: not needed "
                                                    "here (amdgpu does not use ATPX for this card);")


def test_a_second_card_that_the_rule_left_powered_down_fails(pc, tmp_path):
    second_card(pc, "switched off for this boot: x")
    assert "0000:0c:00.0: switched off for this boot, power/control auto" in fails(pc, tmp_path, GPU_ROW, "FAIL")


def test_a_second_card_without_a_line_is_not_seen(pc, tmp_path):
    second_card(pc)
    assert "0000:0c:00.0: no line of the rule, power/control auto" in fails(pc, tmp_path, GPU_ROW, "NOT SEEN")


@pytest.mark.parametrize("driver", ["vfio-pci", None])
def test_a_card_that_amdgpu_does_not_drive_is_info(pc, tmp_path, driver):
    second_card(pc, driver=driver)
    assert (f"0000:0c:00.0: driven by {driver or 'none'}, not amdgpu: the rule does not run for it"
            in passes(pc, tmp_path, GPU_ROW))
    assert f"0000:0c:00.0 {driver or 'none'} auto active" in (tmp_path / "out/raw/gpu.txt").read_text()


# --- greenboot ----------------------------------------------------------------------------------------------------------------------
def greenboot(pc, *lines, show="Result=success\nActiveState=active\nExecMainStatus=0\n"):
    pc.stand.answers[GREEN_JOURNAL] = (0, "".join(f"{ln}\n" for ln in lines), "")
    pc.stand.answers[GREEN_SHOW] = (0, show, "")


def test_a_health_check_that_did_not_pass_fails(pc, tmp_path):
    greenboot(pc, "ERROR greenboot > x")
    assert fails(pc, tmp_path, GREEN, "FAIL").startswith("no 'health-check passed' line;")


@pytest.mark.parametrize("line", ["WARN  greenboot > GRUB kernel fallback detected",
                                  "WARN  greenboot > FALLBACK BOOT DETECTED! Default rpm-ostree deployment has been rolled back.",
                                  "TGOS goes back here in greenboot's place: expected deployment sha256:aa, booted 4e00."])
def test_a_fallback_fails_even_with_a_passing_check(pc, tmp_path, line):
    greenboot(pc, line, "INFO  greenboot > greenboot health-check passed.")
    assert fails(pc, tmp_path, GREEN, "FAIL").startswith(f"passed; {' '.join(line.split())}; unit Result=success")


def test_disarming_the_fallback_is_a_good_start(pc, tmp_path):
    greenboot(pc, DISARM, "INFO  greenboot > greenboot health-check passed.")
    assert passes(pc, tmp_path, GREEN).startswith("passed; unit Result=success ActiveState=active;")


@pytest.mark.parametrize("state", ["activating", "reloading"])
def test_a_health_check_that_still_runs_is_not_seen(pc, tmp_path, state):
    greenboot(pc, DISARM, show=f"Result=success\nActiveState={state}\nExecMainStatus=0\n")
    assert fails(pc, tmp_path, GREEN, "NOT SEEN").startswith("the health check still runs: run the report again later; no 'health-check")


@pytest.mark.parametrize("show", ["Result=exit-code\nActiveState=failed\n", "Result=timeout\nActiveState=active\n",
                                  "Result=success\nActiveState=inactive\n", ""])
def test_a_unit_that_did_not_succeed_fails(pc, tmp_path, show):
    greenboot(pc, "INFO  greenboot > greenboot health-check passed.", show=show)
    fails(pc, tmp_path, GREEN, "FAIL")


RUNNING = f"tgos_counted=running:{NEW_DIGEST}"


def test_the_count_of_the_next_starts_is_a_good_start(pc, tmp_path):
    """Since D-176 TGOS counts the next starts as soon as the check has passed, so boot_success=0 is no failed start."""
    write(pc.root, "boot/grub2/grubenv", grubenv("boot_counter=4", "boot_success=0", f"greenboot_next_deployment_id={NEW_DIGEST}", RUNNING,
                                                 f"tgos_left={OLD_DIGEST}"))
    assert f"{RUNNING}, tgos_left={OLD_DIGEST};" in passes(pc, tmp_path, GREEN)


@pytest.mark.parametrize("env", [("boot_success=0",), ("boot_success=1", "boot_counter=3"), ("boot_success=1", "boot_counter=-1"), (),
                                 ("boot_success=0", "boot_counter=-1", RUNNING), ("boot_success=0", "boot_counter=0", RUNNING),
                                 ("boot_success=0", RUNNING), ("boot_success=0", "boot_counter=4", f"tgos_counted={NEW_DIGEST}")])
def test_grubs_environment_must_say_the_start_succeeded(pc, tmp_path, env):
    write(pc.root, "boot/grub2/grubenv", grubenv(*env))
    fails(pc, tmp_path, GREEN, "FAIL")


def test_a_missing_grubenv_fails_and_is_named(pc, tmp_path):
    (pc.root / "boot/grub2/grubenv").unlink()
    assert "GRUB's environment: none of those variables" in fails(pc, tmp_path, GREEN, "FAIL")
    assert "(/boot/grub2/grubenv could not be read)" in (tmp_path / "out/raw/greenboot.txt").read_text()


def test_no_lines_of_the_health_check_are_not_seen(pc, tmp_path):
    greenboot(pc, "")
    assert fails(pc, tmp_path, GREEN, "NOT SEEN").startswith("no journal lines of greenboot's health check in this start; no 'health-check "
                                                             "passed' line; unit Result=success")


def test_grubs_environment_is_reported_by_its_known_variables_only(pc, tmp_path):
    _, out = run(pc, tmp_path)
    assert "kernelopts" not in everything(out)
    write(pc.root, "boot/grub2/grubenv", grubenv("boot_counter=4", "boot_success=0", "fallback=1", f"greenboot_next_deployment_id={NEW_DIGEST}",
                                                 f"tgos_counted={NEW_DIGEST}", "foo=bar", "#boot_indeterminate=1"))
    _, out = run(pc, tmp_path, "out2")
    assert (f"GRUB's environment: boot_counter=4, boot_success=0, fallback=1, greenboot_next_deployment_id={NEW_DIGEST}, "
            f"tgos_counted={NEW_DIGEST};") in row(out, GREEN)[2] and "foo" not in everything(out) and "indeterminate" not in everything(out)


@pytest.mark.parametrize("cfg, said", [
    ("set boot_success=0\nsave_env boot_success\n### END 08_greenboot.cfg ###\n",
     "/boot/grub2/grub.cfg: 0 lines with boot_counter (greenboot's counting), no glued 'save_env boot_success###' line"),
    ("save_env boot_success ### END 08_greenboot.cfg ###\n", "no glued 'save_env boot_success###' line"),
    (None, "/boot/grub2/grub.cfg could not be read")])
def test_grub_cfg_is_named_as_it_is(pc, tmp_path, cfg, said):
    if cfg is None:
        (pc.root / "boot/grub2/grub.cfg").unlink()
    else:
        write(pc.root, "boot/grub2/grub.cfg", cfg)
    assert said in passes(pc, tmp_path, GREEN)


# --- boot entries, the event log, the TPM, the system -------------------------------------------------------------------------------
@pytest.mark.parametrize("change", [{"up_to_date": False}, {"key_file": {"state": "missing", "path": "x", "note": ""}}, {"key_file": None}])
def test_boot_entries_that_are_not_current_fail(pc, tmp_path, change):
    st = json.loads(pc.stand.answers[BOOTENTRIES][1]) | change
    pc.stand.answers[BOOTENTRIES] = (0, json.dumps(st), "")
    fails(pc, tmp_path, ENTRIES, "FAIL")


def test_boot_entries_status_that_exits_1_fails(pc, tmp_path):
    pc.stand.answers[BOOTENTRIES] = (1, pc.stand.answers[BOOTENTRIES][1], "")
    fails(pc, tmp_path, ENTRIES, "FAIL")


def test_boot_entries_without_json_are_not_seen(pc, tmp_path):
    pc.stand.answers[BOOTENTRIES] = (2, "", "error: x")
    assert fails(pc, tmp_path, ENTRIES, "NOT SEEN") == "mode protected; tgos bootentries status gave no JSON (exit 2; error: x)"


def test_a_log_longer_than_the_minimum_area_that_replays_is_info(pc, tmp_path):
    """Review F7: LAML is a minimum; MB-1 says whether the whole log reached the kernel."""
    write(pc.root, "sys/firmware/acpi/tables/TPM2", tpm2_table(laml=54507))
    assert passes(pc, tmp_path, LOG, "INFO").endswith("0 bytes left. The key entry of 0.1.8 adds about 1,422 bytes to every start "
                                                      "(E-076's tester). LAML is only a minimum, and MB-1 passes (the log replays to "
                                                      "the TPM's PCRs), so it fitted")


@pytest.mark.parametrize("mb1, said", [("fail", "fail"), (None, "not known")])
def test_a_log_longer_than_the_area_that_does_not_replay_fails(pc, tmp_path, mb1, said):
    write(pc.root, "sys/firmware/acpi/tables/TPM2", tpm2_table(laml=50000))
    s = status(mb1=mb1)
    if mb1 is None:
        s["checks"] = s["checks"][:2]
    pc.stand.answers[STATUS_NOW] = (0, json.dumps(s), "")
    assert fails(pc, tmp_path, LOG, "FAIL").endswith(f"-4,507 bytes left. The key entry of 0.1.8 adds about 1,422 bytes to every start "
                                                     f"(E-076's tester). MB-1 of tgos status: {said}")


@pytest.mark.parametrize("table", [tpm2_table()[:64], tpm2_table(length=64), b"TCPA" + tpm2_table()[4:], tpm2_table(laml=0),
                                   tpm2_table(lasa=0)])
def test_a_tpm2_table_without_a_log_area_is_not_seen(pc, tmp_path, table):
    write(pc.root, "sys/firmware/acpi/tables/TPM2", table)
    assert fails(pc, tmp_path, LOG, "NOT SEEN") == ("event log 54,507 bytes; the ACPI TPM2 table names no log area (or could not be "
                                                    "read)")


def test_an_event_log_that_cannot_be_read_is_not_seen(pc, tmp_path):
    (pc.root / "sys/kernel/security/tpm0/binary_bios_measurements").unlink()
    assert fails(pc, tmp_path, LOG, "NOT SEEN") == "the event log could not be read"


def test_laml_and_lasa_are_read_where_linux_reads_them():
    assert fsr.laml(tpm2_table(laml=0x40000)) == (0x40000, 0x7E000000)
    assert fsr.laml(tpm2_table(laml=0x40000, length=100) + b"\0" * 24) == (0x40000, 0x7E000000)
    assert fsr.laml(None) is None and fsr.laml(b"") is None


@pytest.mark.parametrize("form", ["strict", "with padding", "inside an OCTET STRING", "names out of order", "flags written out", "no seconds"])
def test_an_ek_certificate_that_the_verifier_reads_is_read(pc, form):
    """The report and the verifier read the same certificates (D-465, D-468)."""
    import test_ek_not_strict_der as D
    from cryptography.hazmat.primitives.asymmetric import rsa
    key, ek = D.A.ca_key(), rsa.generate_private_key(65537, 2048)
    held, issuer, defect = {
        "strict": (EK, "CN=Test PTT CA", ""), "with padding": (EK + b"\xff" * 400, "CN=Test PTT CA", ""),
        "inside an OCTET STRING": (D.A._tlv(0x04, EK) + b"\xff" * 9, "CN=Test PTT CA", ""),
        "names out of order": (D.leaf(ek, D.ROOT_NAME, key), "CN=Nuvoton TPM Root CA", "the parts of a name are not in DER's order"),
        "flags written out": (D.intel(ek, key), "CN=Vendor Root", "critical flag FALSE is written out"),
        "no seconds": (D.amd(ek, key), "CN=Vendor Root", "a time has no seconds")}[form]
    pc.ek = lambda: held
    seen = fsr.check_tpm(pc).seen
    assert issuer in seen and "not read" not in seen and defect in seen and ("not strict DER" in seen) is bool(defect), seen


def test_an_ek_certificate_that_cannot_be_read_is_named(pc, tmp_path):
    def no_ek():
        raise OSError("no index")
    pc.ek = no_ek
    pc.stand.answers[GETCAP] = (1, "", "ERROR: tcti")
    rc, out = run(pc, tmp_path)
    assert rc == 0 and row(out, TPM)[1:] == ["INFO", "tpm2_getcap exit 1; EK certificate not read (OSError: no index)"]
    assert (out / "raw/tpm-properties-fixed.txt").read_text() == "exit 1\nERROR: tcti\nEK certificate not read (OSError: no index)\n"


def test_failed_units_fail(pc, tmp_path):
    pc.stand.answers[FAILED] = (0, "tgos-x.service loaded failed failed X\nfoo.mount loaded failed failed Y\n", "")
    assert fails(pc, tmp_path, SYSTEM, "FAIL").startswith("2 failed units: tgos-x.service and 1 other not named here (")


def test_one_failed_unit_not_of_the_image(pc, tmp_path):
    pc.stand.answers[FAILED] = (0, "var-mnt-Games2.mount loaded failed failed Y\n", "")
    seen = fails(pc, tmp_path, SYSTEM, "FAIL")
    assert seen.startswith("1 failed unit: 1 other not named here (") and "Games2" not in everything(tmp_path / "out")


def test_failed_units_that_cannot_be_asked_are_not_seen(pc, tmp_path):
    pc.stand.answers[FAILED] = (1, "", "Failed to connect to bus: Host is down\nmore")
    assert fails(pc, tmp_path, SYSTEM, "NOT SEEN") == ("systemctl --failed did not answer (exit 1; Failed to connect to bus: Host is "
                                                       "down); Startup finished in 13.8s (firmware) + 3.1s (loader) + 21.6s "
                                                       "(userspace) = 38.5s")


def test_the_clock_chip_and_the_installers_clock_log_are_named(pc, tmp_path):
    (pc.root / "etc/adjtime").unlink()
    write(pc.root, "root/tgos-ks-clock.log", "clock: LOCAL kept\n")
    seen = passes(pc, tmp_path, SYSTEM)
    assert "clock chip not set (no /etc/adjtime: UTC);" in seen and seen.endswith("; the installer's clock log is there")
    assert (tmp_path / "out/raw/system.txt").read_text().endswith("/root/tgos-ks-clock.log: present, below\nclock: LOCAL kept\n")


# --- how it is run ------------------------------------------------------------------------------------------------------------------
def test_a_folder_with_files_is_refused_before_anything_is_read(pc, tmp_path):
    (tmp_path / "out").mkdir()
    (tmp_path / "out" / "keep.txt").write_text("x")
    rc, _ = run(pc, tmp_path)
    assert rc == 2 and [p.name for p in (tmp_path / "out").iterdir()] == ["keep.txt"] and pc.commands == []


def test_a_linked_folder_is_refused(pc, tmp_path):
    (tmp_path / "real").mkdir()
    (tmp_path / "out").symlink_to(tmp_path / "real")
    rc, _ = run(pc, tmp_path)
    assert rc == 2 and list((tmp_path / "real").iterdir()) == [] and pc.commands == []


def test_writing_never_follows_a_link(tmp_path):
    (tmp_path / "real").mkdir()
    (tmp_path / "out").symlink_to(tmp_path / "real")
    with pytest.raises(OSError):
        fsr.write_folder(tmp_path / "out", {"report.md": "x"})
    (tmp_path / "out2").mkdir()
    (tmp_path / "out2" / "report.md").symlink_to(tmp_path / "real" / "planted")
    with pytest.raises(FileExistsError):
        fsr.write_folder(tmp_path / "out2", {"report.md": "x"})
    assert list((tmp_path / "real").iterdir()) == []


def test_an_empty_folder_is_taken_and_made_the_runners_only(pc, tmp_path):
    (tmp_path / "out").mkdir(mode=0o755)
    rc, out = run(pc, tmp_path)
    assert rc == 0 and out.stat().st_mode & 0o777 == 0o700


def test_a_new_folder_is_the_runners_only(pc, tmp_path):
    _, out = run(pc, tmp_path)
    assert out.stat().st_mode & 0o777 == 0o700


def test_the_folder_belongs_to_the_person_who_ran_sudo(pc, tmp_path, monkeypatch):
    calls = []
    monkeypatch.setattr(fsr.os, "fchown", lambda fd, uid, gid: calls.append((os.readlink(f"/proc/self/fd/{fd}"), uid, gid)))
    monkeypatch.setenv("SUDO_UID", "1000")
    monkeypatch.setenv("SUDO_GID", "1001")
    _, out = run(pc, tmp_path)
    made = sorted([str(out)] + [str(p) for p in out.rglob("*")])
    assert sorted(path for path, _, _ in calls) == made and {(u, g) for _, u, g in calls} == {(1000, 1001)}


def test_a_file_system_without_owners_does_not_stop_it(pc, tmp_path, monkeypatch):
    def refuse(*_):
        raise PermissionError("Operation not permitted")
    monkeypatch.setattr(fsr.os, "fchown", refuse)
    monkeypatch.setenv("SUDO_UID", "1000")
    monkeypatch.setenv("SUDO_GID", "1000")
    assert run(pc, tmp_path)[0] == 0


def test_without_sudo_nothing_is_given_away(pc, tmp_path, monkeypatch):
    calls = []
    monkeypatch.setattr(fsr.os, "fchown", lambda *a: calls.append(a))
    monkeypatch.setenv("SUDO_UID", "")
    run(pc, tmp_path)
    assert calls == []


def test_the_default_folder_names_the_version_and_the_day(pc, tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    assert fsr.main([], pc=pc, when=1_800_000_312) == 0
    assert (tmp_path / "first-start-0.1.8-2027-01-15" / "report.md").is_file()


def test_it_needs_root(monkeypatch, capsys):
    monkeypatch.setattr(fsr.os, "geteuid", lambda: 1000)
    assert fsr.main([]) == 2 and "must run as root" in capsys.readouterr().err


@pytest.mark.parametrize("argv", [["a", "b"], ["--help"], ["-"], ["--ek-template", "a", "b"], ["--ek", "a"]])
def test_usage(argv, capsys):
    assert fsr.main(argv) == 2 and "usage: sudo python3 -I tools/first-start-report.py [--ek-template] [OUTDIR]" in capsys.readouterr().err


# --- --ek-template: the endorsement key's template, never the key (D-123, E-228) -----------------------------------------------------
EK_ROW = "Endorsement key's template (D-123)"
L1_POLICY = bytes.fromhex("837197674484B3F81A90CC8D46A5D724FD52D76E06520B64F2A1DA1B331469AA")
POLICY_B = bytes.fromhex("CA3D0A99A2B93906F7A3342414EFCFB3A385D44CD1FD459089D19B5071C0B7A0")
MODULUS = bytes([0xD3]) + b"".join(hashlib.sha256(bytes([i])).digest() for i in range(8))[:255]      # a made-up TPM's key
ECC_X, ECC_Y = hashlib.sha256(b"x").digest(), hashlib.sha256(b"y").digest()
VARIABLE = ("TPM2_PT_PERMANENT:\n  ownerAuthSet:              0\n  endorsementAuthSet:        {eh_auth}\n"
            "  lockoutAuthSet:            1\n  reserved1:                 0\n  disableClear:              0\n"
            "  inLockout:                 {lockout}\n  tpmGeneratedEPS:           0\n  reserved2:                 0\n"
            "TPM2_PT_STARTUP_CLEAR:\n  phEnable:                  1\n  shEnable:                  1\n  ehEnable:                  {eh}\n"
            "  phEnableNV:                1\n  reserved1:                 0\n  orderly:                   0\nTPM2_PT_LOCKOUT_COUNTER: 0x0\n")


def area(typ=0x0001, name_alg=0x000B, attrs=0x000300B2, policy=L1_POLICY, sym=(0x0006, 128, 0x0043), scheme=(0x0010,), bits=2048,
         exponent=0, modulus=MODULUS, ecc=(ECC_X, ECC_Y), sized=True) -> bytes:
    """A TPM2B_PUBLIC as tpm2_createek -u writes it; by default the TCG template L-1 with MODULUS as its key."""
    body = struct.pack(">HHI", typ, name_alg, attrs) + struct.pack(">H", len(policy)) + policy
    body += struct.pack(">H", sym[0]) + (struct.pack(">HH", *sym[1:]) if sym[0] != 0x0010 else b"")
    body += b"".join(struct.pack(">H", x) for x in scheme)
    if typ == 0x0023:
        body += struct.pack(">HH", 0x0003, 0x0010) + b"".join(struct.pack(">H", len(c)) + c for c in ecc)
    else:
        body += struct.pack(">HI", bits, exponent) + struct.pack(">H", len(modulus)) + modulus
    return struct.pack(">H", len(body)) + body if sized else body


@pytest.fixture
def ekpc(pc):
    pc.stand.answers[fsr.EK_STATE] = (0, VARIABLE.format(eh_auth=0, lockout=0, eh=1), "")
    pc.made = []
    pc.ek_area = lambda: pc.made.append(1) or (0, area(), "")
    return pc


def run_ek(pc, tmp_path, name="out", flag_first=True):
    out = tmp_path / name
    return fsr.main(["--ek-template", str(out)] if flag_first else [str(out), "--ek-template"], pc=pc, when=1_800_000_312), out


def ek_raw(out: Path) -> str:
    return (out / "raw/tpm-ek-template.txt").read_text()


def windows(data: bytes, n=8):
    """Every n-byte piece of `data`, as hex (both cases) and in base64 at each of the three alignments."""
    for i in range(len(data) - n + 1):
        piece = data[i:i + n]
        yield piece.hex()
        yield piece.hex().upper()
    for k in range(3):
        b64 = base64.b64encode(data[k:]).decode()
        for i in range(0, len(b64) - 12, 4):
            yield b64[i:i + 12]


def test_without_the_flag_no_key_is_made_and_the_report_says_so(ekpc, tmp_path):
    rc, out = run(ekpc, tmp_path)
    assert rc == 0 and ekpc.made == [] and fsr.EK_STATE not in ekpc.commands
    assert EK_ROW not in (out / "report.md").read_text() and not (out / "raw/tpm-ek-template.txt").exists()
    assert "- The endorsement key's template (D-123): read only with `--ek-template`" in (out / "report.md").read_text()


@pytest.mark.parametrize("flag_first", [True, False])
def test_with_the_flag_the_template_l1_passes(ekpc, tmp_path, flag_first):
    rc, out = run_ek(ekpc, tmp_path, flag_first=flag_first)
    assert rc == 0 and ekpc.made == [1]
    assert sorted(ekpc.commands) == sorted(fsr.READ_ONLY + (fsr.EK_STATE,))
    state, seen = row(out, EK_ROW)[1:]
    assert state == "PASS" and seen.startswith("check_endorsement_key accepted: template L-1 (this checkout's src/tgos/tpm/structures.py)")
    assert "objectAttributes: 0x000300b2" in seen and "keyBits: 2048" in seen and "exponent as written: 0x00000000" in seen
    assert [n for n in NAMES if row(out, n)[1] != "PASS"] == []
    assert "read only with `--ek-template`" not in (out / "report.md").read_text()


def test_the_raw_file_has_each_field_of_the_template(ekpc, tmp_path):
    _, out = run_ek(ekpc, tmp_path)
    assert ek_raw(out).splitlines() == [
        "tpm2_getcap properties-variable: exit 0; endorsementAuthSet 0, ehEnable 1, inLockout 0",
        "tpm2_createek -T device:/dev/tpmrm0 -c ek.ctx -G rsa -u ek.pub -R (in a temporary folder, deleted): exit 0",
        "type: 0x0001 (rsa)", "nameAlg: 0x000b (sha256)",
        "objectAttributes: 0x000300b2 (fixedTPM, fixedParent, sensitiveDataOrigin, adminWithPolicy, restricted, decrypt)",
        f"authPolicy: {L1_POLICY.hex()} (32 bytes; template L-1's PolicySecret(TPM_RH_ENDORSEMENT))",
        "symmetric: 0x0006 (aes) 128 bits, mode 0x0043 (cfb)", "scheme: 0x0010 (null)", "keyBits: 2048",
        "exponent as written: 0x00000000 (0 stands for 65537)",
        "area: 314 bytes (TPMT_PUBLIC); its unique field, the modulus, has 2048 bits and is not stored",
        "check_endorsement_key (this checkout's src/tgos/tpm/structures.py): accepted: template L-1"]


@pytest.mark.parametrize("kind", ["rsa", "ecc", "explicit exponent"])
def test_the_key_its_area_and_its_name_never_reach_the_folder(ekpc, tmp_path, capsys, kind):
    data = {"rsa": area(), "ecc": area(typ=0x0023), "explicit exponent": area(exponent=65537)}[kind]
    ekpc.ek_area = lambda: (0, data, "")
    _, out = run_ek(ekpc, tmp_path)
    said = capsys.readouterr()
    text = everything(out) + said.out + said.err
    body = data[2:]
    name = hashlib.sha256(body).digest()
    for secret in ([MODULUS] if kind != "ecc" else [ECC_X, ECC_Y]) + [name, hashlib.sha1(body).digest()]:
        for piece in windows(secret):
            assert piece not in text, piece
    assert str(int.from_bytes(MODULUS, "big"))[:24] not in text
    assert "ek.pub" in ek_raw(out) and not list(out.rglob("ek.*"))


def test_the_vtpm_area_of_the_lab_is_template_l1(ekpc, tmp_path):
    """A real public area from swtpm (lab VM, VIRTUAL): tests/vectors/fc45-generic/ek.pub, made by the agent's tpm2_createek."""
    ekpc.ek_area = lambda: (0, (Path(__file__).parent / "vectors/fc45-generic/ek.pub").read_bytes(), "")
    rc, out = run_ek(ekpc, tmp_path)
    assert rc == 0 and row(out, EK_ROW)[1] == "PASS"


@pytest.mark.parametrize("data, line", [
    (area(exponent=65537), "exponent as written: 0x00010001"),
    (area(attrs=0x000300F2, policy=POLICY_B), "objectAttributes: 0x000300f2 (fixedTPM, fixedParent, sensitiveDataOrigin, userWithAuth, "
                                              "adminWithPolicy, restricted, decrypt)"),
    (area(attrs=0x000300F2, policy=POLICY_B), f"authPolicy: {POLICY_B.hex()} (32 bytes)"),
    (area(typ=0x0023), "area: 122 bytes; not an RSA key, so no further fields are read"),
    (area(sym=(0x0006, 256, 0x0043)), "symmetric: 0x0006 (aes) 256 bits, mode 0x0043 (cfb)"),
    (area(name_alg=0x000C), "nameAlg: 0x000c (sha384)"),
    (area(sym=(0x0010,), scheme=(0x0014, 0x000B), exponent=3), "exponent as written: 0x00000003"),
    (area(sym=(0x0010,), scheme=(0x0014, 0x000B), exponent=3), "scheme: 0x0014 (rsassa), hash 0x000b (sha256)"),
    (area(sym=(0x0010,), scheme=(0x0015,), exponent=17), "exponent as written: 0x00000011"),
    (area(policy=b"", exponent=5), "authPolicy: (empty) (0 bytes)"),
    (area(policy=b"", exponent=5), "exponent as written: 0x00000005"),
    (area(bits=2048, modulus=b"\x01" + MODULUS[1:]), "the modulus, has 2041 bits and is not stored"),
], ids=["exponent 65537", "H-1 attributes", "H-1 policy", "ecc", "aes 256", "sha384", "rsassa exponent", "rsassa scheme",
        "rsaes exponent", "empty policy", "empty policy exponent", "short modulus"])
def test_another_template_fails_and_says_which_field(ekpc, tmp_path, data, line):
    ekpc.ek_area = lambda: (0, data, "")
    rc, out = run_ek(ekpc, tmp_path)
    assert rc == 1 and row(out, EK_ROW)[1] == "FAIL" and "check_endorsement_key refused: the endorsement key" in row(out, EK_ROW)[2]
    assert line in ek_raw(out).splitlines() or any(ln.endswith(line) for ln in ek_raw(out).splitlines())
    assert [n for n in NAMES if row(out, n)[1] != "PASS"] == []


@pytest.mark.parametrize("answer, said", [
    ((0, VARIABLE.format(eh_auth=1, lockout=0, eh=1), ""), "endorsementAuthSet 1, ehEnable 1, inLockout 0"),
    ((0, VARIABLE.format(eh_auth=0, lockout=1, eh=1), ""), "endorsementAuthSet 0, ehEnable 1, inLockout 1"),
    ((0, VARIABLE.format(eh_auth=0, lockout=0, eh=0), ""), "endorsementAuthSet 0, ehEnable 0, inLockout 0"),
])
def test_a_password_a_switched_off_hierarchy_or_a_lockout_makes_no_key(ekpc, tmp_path, answer, said):
    ekpc.stand.answers[fsr.EK_STATE] = answer
    rc, out = run_ek(ekpc, tmp_path)
    assert rc == 1 and ekpc.made == [] and row(out, EK_ROW)[1] == "NOT SEEN"
    assert row(out, EK_ROW)[2].startswith(f"{said}: the key is made only when") and "no password was tried" in row(out, EK_ROW)[2]


@pytest.mark.parametrize("answer, start", [
    ((1, "", "ERROR: tcti device:/dev/tpmrm0 busy"), "tpm2_getcap properties-variable did not answer (exit 1; ERROR: tcti"),
    ((None, "", "FileNotFoundError: tpm2_getcap"), "tpm2_getcap properties-variable did not answer (exit None"),
    ((0, "TPM2_PT_LOCKOUT_COUNTER: 0x0\n", ""), "tpm2_getcap properties-variable did not show the endorsement hierarchy's state"),
    ((0, VARIABLE.format(eh_auth=0, lockout=0, eh=1) + "  endorsementAuthSet:        0\n", ""),
     "tpm2_getcap properties-variable did not show the endorsement hierarchy's state (endorsementAuthSet ?"),
    ((0, VARIABLE.format(eh_auth="yes", lockout=0, eh=1), ""), "tpm2_getcap properties-variable did not show"),
    ((1, VARIABLE.format(eh_auth=0, lockout=0, eh=1), "ERROR: the rest failed"), "tpm2_getcap properties-variable did not answer (exit 1"),
], ids=["busy", "missing", "no permanent attributes", "twice", "not a bit", "failed after a good answer"])
def test_without_a_clear_answer_from_the_tpm_no_key_is_made(ekpc, tmp_path, answer, start):
    ekpc.stand.answers[fsr.EK_STATE] = answer
    rc, out = run_ek(ekpc, tmp_path)
    assert rc == 1 and ekpc.made == [] and row(out, EK_ROW)[1] == "NOT SEEN" and row(out, EK_ROW)[2].startswith(start)
    assert row(out, EK_ROW)[2].endswith(": no key was made")


def test_without_check_endorsement_key_no_key_is_made(ekpc, tmp_path):
    ekpc.checker = lambda: ("", None)
    rc, out = run_ek(ekpc, tmp_path)
    assert rc == 1 and ekpc.made == [] and "has check_endorsement_key (D-123): no key was made" in row(out, EK_ROW)[2]


@pytest.mark.parametrize("result, seen", [
    ((1, None, "ERROR:esys:src/tss2-esys/api/Esys_CreatePrimary.c:401:Esys_CreatePrimary_Finish() Received a non-TPM Error\nmore"),
     "tpm2_createek exit 1 (ERROR:esys:src/tss2-esys/api/Esys_CreatePrimary.c:401:Esys_CreatePrimary_Finish() Received a non-TPM Error); "
     "ek.pub not read"),
    ((None, None, ""), "tpm2_createek exit None; ek.pub not read"),
    ((0, None, ""), "tpm2_createek exit 0; ek.pub not read"),
    ((0, struct.pack(">H", 198) + area()[2:200], ""), "the public area that tpm2_createek wrote was not read (TPMParseError: TPMT_PUBLIC: "
                                                      "truncated"),
    ((0, area(typ=0x0099), ""), "the public area that tpm2_createek wrote was not read (TPMParseError: unsupported object type 0x0099)"),
], ids=["esys error", "not started", "no ek.pub", "truncated", "unknown type"])
def test_a_key_that_was_not_made_or_not_read_is_not_seen(ekpc, tmp_path, result, seen):
    ekpc.ek_area = lambda: result
    rc, out = run_ek(ekpc, tmp_path)
    assert rc == 1 and row(out, EK_ROW)[1] == "NOT SEEN" and row(out, EK_ROW)[2].startswith(seen)
    for piece in windows(MODULUS[:150]):
        assert piece not in everything(out)


def test_the_call_is_the_agents_with_the_resource_manager_and_its_own_flush():
    agent = (Path(__file__).resolve().parents[1] / "src/tgos/agent/agent.py").read_text()
    call = re.search(r'_run\(\["tpm2_createek", ([^\]]*)\]', agent).group(1)
    assert ("tpm2_createek", *re.findall(r'"([^"]*)"', call)) == ("tpm2_createek", "-c", "ek.ctx", "-G", "rsa", "-u", "ek.pub")
    assert fsr.EK_CREATE == ("tpm2_createek", "-T", "device:/dev/tpmrm0", "-c", "ek.ctx", "-G", "rsa", "-u", "ek.pub", "-R")
    c = fsr.EK_CREATE[fsr.EK_CREATE.index("-c") + 1]
    assert not re.fullmatch(r"(0x)?[0-9a-fA-F]+|-", c)          # a number or "-" would make the key persistent (tpm2_createek.c)
    assert "-t" not in fsr.EK_CREATE and "-P" not in fsr.EK_CREATE and "-w" not in fsr.EK_CREATE     # no NV template, no passwords
    assert fsr.EK_STATE == ("tpm2_getcap", "-T", "device:/dev/tpmrm0", "properties-variable")
    assert fsr.EK_STATE not in fsr.READ_ONLY and fsr.EK_CREATE not in fsr.READ_ONLY


def test_the_key_is_made_in_a_new_root_only_folder_that_is_deleted(tmp_path, monkeypatch):
    bin_, tmp, seen = tmp_path / "bin", tmp_path / "tmp", tmp_path / "seen"
    bin_.mkdir()
    tmp.mkdir()
    fake = bin_ / "tpm2_createek"
    fake.write_text(f'#!/bin/sh\necho "$*" > {seen}/argv\npwd > {seen}/cwd\nstat -c %a . > {seen}/mode\nls -A > {seen}/before\n'
                    'printf "\\000\\001AB" > ek.pub\nprintf "context" > ek.ctx\necho "the modulus on stdout"\necho "a note" >&2\n')
    fake.chmod(0o755)
    seen.mkdir()
    monkeypatch.setenv("PATH", f"{bin_}:{os.environ['PATH']}")
    monkeypatch.setattr(fsr.tempfile, "tempdir", str(tmp))
    handlers = [signal.getsignal(s) for s in (signal.SIGTERM, signal.SIGHUP)]
    assert fsr.create_ek_area() == (0, b"\0\1AB", "a note\n")
    assert [signal.getsignal(s) for s in (signal.SIGTERM, signal.SIGHUP)] == handlers          # put back
    assert (seen / "argv").read_text().split() == list(fsr.EK_CREATE[1:])
    cwd = Path((seen / "cwd").read_text().strip())
    assert cwd.parent == tmp and cwd.name.startswith("tgos-ek-template-") and (seen / "mode").read_text().strip() == "700"
    assert (seen / "before").read_text() == "" and list(tmp.iterdir()) == []


def test_a_failed_call_is_not_read_and_still_leaves_nothing(tmp_path, monkeypatch):
    bin_, tmp = tmp_path / "bin", tmp_path / "tmp"
    bin_.mkdir()
    tmp.mkdir()
    (bin_ / "tpm2_createek").write_text('#!/bin/sh\nprintf "half" > ek.pub\necho "ERROR: auth" >&2\nexit 1\n')
    (bin_ / "tpm2_createek").chmod(0o755)
    monkeypatch.setenv("PATH", f"{bin_}:{os.environ['PATH']}")
    monkeypatch.setattr(fsr.tempfile, "tempdir", str(tmp))
    assert fsr.create_ek_area() == (1, None, "ERROR: auth\n") and list(tmp.iterdir()) == []


def test_the_check_is_this_checkouts_loaded_under_its_own_name():
    where, s = fsr.ek_checker()
    assert where == "this checkout's src/tgos/tpm/structures.py"
    assert Path(s.__file__) == Path(__file__).resolve().parents[1] / "src/tgos/tpm/structures.py"
    assert s.__name__.startswith("tgos_ek_structures_") and s.check_endorsement_key(s.parse_public(area())) == []


MODULUS2 = bytes([0xE7]) + b"".join(hashlib.sha256(bytes([100 + i])).digest() for i in range(8))[:255]      # another TPM's key


@pytest.mark.parametrize("make, answer", [
    (lambda m, xy: area(modulus=m), b"accepted"), (lambda m, xy: area(modulus=m, exponent=65537), b"refused"),
    (lambda m, xy: area(modulus=m, attrs=0x000300F2, policy=POLICY_B), b"refused"), (lambda m, xy: area(typ=0x0023, ecc=xy), b"refused")],
    ids=["L-1", "exponent 65537", "H-1", "ecc"])
def test_two_tpms_whose_keys_differ_give_the_same_folder_and_output(ekpc, tmp_path, capsys, monkeypatch, make, answer):
    """Review F2: nothing that is a function of the key (a digest, a piece, a fingerprint) can reach the folder or the terminal,
    because two keys of the same template give the same bytes everywhere."""
    seen = []
    for name, m, xy in (("a", MODULUS, (ECC_X, ECC_Y)), ("b", MODULUS2, (ECC_Y, ECC_X))):
        data = make(m, xy)
        ekpc.ek_area = lambda data=data: (0, data, "")
        (tmp_path / name).mkdir()
        monkeypatch.chdir(tmp_path / name)
        rc = fsr.main(["--ek-template", "out"], pc=ekpc, when=1_800_000_312)
        out = Path("out").resolve()
        said = capsys.readouterr()
        seen.append((rc, {str(f.relative_to(out)): f.read_bytes() for f in sorted(out.rglob("*")) if f.is_file()}, said.out, said.err))
    assert f"check_endorsement_key ".encode() + answer in seen[0][1]["report.md"]
    assert seen[0] == seen[1]


def test_a_folder_that_cannot_be_written_gets_no_key(ekpc, tmp_path, monkeypatch):
    """Review F3: without OUTDIR the default folder is known only after the version was read; the key waits for it."""
    monkeypatch.chdir(tmp_path)
    assert fsr.main(["--ek-template"], pc=ekpc, when=1_800_000_312) == 0 and ekpc.made == [1]
    assert fsr.main(["--ek-template"], pc=ekpc, when=1_800_000_312) == 2 and ekpc.made == [1]        # the same day: the folder exists


def test_an_outdir_with_files_gets_no_key(ekpc, tmp_path):
    (tmp_path / "out").mkdir()
    (tmp_path / "out" / "x").write_text("")
    assert run_ek(ekpc, tmp_path)[0] == 2 and ekpc.made == [] and fsr.EK_STATE not in ekpc.commands


def tree(root: Path, new: bool) -> Path:
    """A src folder whose structures.py has check_endorsement_key (D-123) or, like 0.1.8's, has not."""
    t = root / "src" / "tgos" / "tpm"
    t.mkdir(parents=True)
    real = (Path(__file__).resolve().parents[1] / "src/tgos/tpm/structures.py").read_text()
    (t / "structures.py").write_text(real if new else real.split("def check_endorsement_key")[0])
    return root / "src"


@pytest.mark.parametrize("checkout, installed, where", [
    (True, True, "this checkout's src/tgos/tpm/structures.py"), (True, False, "this checkout's src/tgos/tpm/structures.py"),
    (False, True, "the installed src/tgos/tpm/structures.py"), (None, True, "the installed src/tgos/tpm/structures.py"),
    (False, False, ""), (None, None, "")])
def test_the_check_comes_from_the_checkout_else_the_installed_version(tmp_path, monkeypatch, checkout, installed, where):
    """Review F4. None: no such folder; False: a structures.py without check_endorsement_key (0.1.8's)."""
    co, inst = tmp_path / "co", tmp_path / "inst"
    (co / "tools").mkdir(parents=True)
    inst.mkdir()
    if checkout is not None:
        tree(co, checkout)
    monkeypatch.setattr(fsr, "__file__", str(co / "tools" / "first-start-report.py"))
    monkeypatch.setattr(fsr, "INSTALLED", tree(inst, installed) if installed is not None else inst / "src")
    got, s = fsr.ek_checker()
    assert got == where and (s is None) == (where == "")
    if s is not None:
        assert Path(s.__file__) == (co if where.startswith("this") else inst) / "src/tgos/tpm/structures.py"


def test_with_only_0_1_8s_check_no_key_is_made(ekpc, tmp_path, monkeypatch):
    co = tmp_path / "co"
    (co / "tools").mkdir(parents=True)
    tree(co, False)
    monkeypatch.setattr(fsr, "__file__", str(co / "tools" / "first-start-report.py"))
    monkeypatch.setattr(fsr, "INSTALLED", tmp_path / "none")
    ekpc.checker = fsr.ek_checker
    rc, out = run_ek(ekpc, tmp_path)
    assert rc == 1 and ekpc.made == [] and row(out, EK_ROW)[1] == "NOT SEEN"


@pytest.mark.parametrize("sig", [signal.SIGTERM, signal.SIGHUP])
def test_a_stopped_report_still_deletes_the_temporary_folder(tmp_path, monkeypatch, sig):
    """Review F5: a closed terminal or a SIGTERM during tpm2_createek ends the report, and the folder with ek.pub goes too."""
    bin_, tmp = tmp_path / "bin", tmp_path / "tmp"
    bin_.mkdir()
    tmp.mkdir()
    (bin_ / "tpm2_createek").write_text('#!/bin/sh\nprintf "area" > ek.pub\nexec sleep 30\n')
    (bin_ / "tpm2_createek").chmod(0o755)
    monkeypatch.setenv("PATH", f"{bin_}:{os.environ['PATH']}")
    monkeypatch.setattr(fsr.tempfile, "tempdir", str(tmp))
    def mine(*_):
        raise AssertionError("the report's own handler did not run")
    before = signal.signal(sig, mine)
    timer = threading.Timer(0.5, os.kill, (os.getpid(), sig))
    timer.start()
    try:
        with pytest.raises(SystemExit) as stop:
            fsr.create_ek_area()
        assert signal.getsignal(sig) is mine                                                  # put back
    finally:
        timer.cancel()
        signal.signal(sig, before)
    assert stop.value.code == 128 + sig and list(tmp.iterdir()) == []


def test_a_report_that_does_not_fit_on_the_disk_is_not_called_written(pc, tmp_path, capsys):
    """A disk that fills up takes the first part of a file without an error, and the end of report.md is the answer to "Ready to commit?". The limit on a file's size cuts it in the same way."""
    rc, good = run(pc, tmp_path, "good")
    files = {f.relative_to(good): f.read_bytes() for f in good.rglob("*") if f.is_file()}
    assert rc == 0 and "written: " in capsys.readouterr().out and files[Path("report.md")].endswith(b"found nothing.\n")
    soft, hard = resource.getrlimit(resource.RLIMIT_FSIZE)
    resource.setrlimit(resource.RLIMIT_FSIZE, (max(map(len, files.values())) - 1, hard))
    try:
        rc, _out = run(pc, tmp_path, "cut")
    finally:
        resource.setrlimit(resource.RLIMIT_FSIZE, (soft, hard))
    said = capsys.readouterr()
    assert rc == 2 and "written: " not in said.out and "NOT complete" in said.err and "PASS" in said.out          # what was seen is still told
    rc, again = run(pc, tmp_path, "again")                                                                        # and with room again, all of it
    assert rc == 0 and {f.relative_to(again): f.read_bytes() for f in again.rglob("*") if f.is_file()} == files
