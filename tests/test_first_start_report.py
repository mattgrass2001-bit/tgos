"""tools/first-start-report.py: a read-only report of a real PC's first start of a new version, with the PC's names, ids and the
owner's setup left out (E-225). Everything here runs on a made-up PC: files under tmp_path, the commands answered by a stand-in."""
import base64
import datetime
import importlib.util
import json
import sys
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
CMDLINE = (f"BOOT_IMAGE=(hd0,gpt2)/ostree/default-abc/vmlinuz-7.3.6 rhgb quiet root=UUID={ROOT_UUID} rw "
           f"ostree=/ostree/boot.1/default/{'c' * 64}/0 lockdown=integrity amdgpu.ppfeaturemask=0xfff7bfff tgos.mode=protected")
GPU_LINE = ("0000:03:00.0: runtime power management switched off for this boot: amdgpu uses ATPX for this card. The screen would not "
            "come back after the card powered down (KI-80)")


def ek_der() -> bytes:
    from cryptography import x509
    from cryptography.hazmat.primitives import hashes
    from cryptography.hazmat.primitives.asymmetric import ec
    from cryptography.x509.oid import NameOID
    key = ec.generate_private_key(ec.SECP256R1())
    issuer = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "Test PTT CA")])
    now = datetime.datetime(2026, 1, 1, tzinfo=datetime.timezone.utc)
    cert = (x509.CertificateBuilder().subject_name(x509.Name([])).issuer_name(issuer).public_key(key.public_key())
            .serial_number(0x5EC2E7).not_valid_before(now).not_valid_after(now + datetime.timedelta(days=3650))
            .sign(key, hashes.SHA256()))
    from cryptography.hazmat.primitives.serialization import Encoding
    return cert.public_bytes(Encoding.DER)


EK = ek_der()
PEM = "-----BEGIN CERTIFICATE-----\nMIIBszCCAVmgAwIBAgIDXsLn\n-----END CERTIFICATE-----"


def deployment(version, digest, booted=False, staged=False, packages=()):
    return {"version": version, "booted": booted, "staged": staged, "pinned": False, "checksum": "c" * 64,
            "container-image-reference": "ostree-image-signed:docker://ghcr.io/mattgrass2001-bit/tgos:stable",
            "container-image-reference-digest": digest, "requested-packages": list(packages), "requested-local-packages": [],
            "requested-base-removals": [], "requested-base-local-replacements": []}


def journal_json(*lines):
    return "".join(json.dumps({"MESSAGE": m, "__MONOTONIC_TIMESTAMP": str(int(t * 1e6)), "_HOSTNAME": HOST}) + "\n" for t, m in lines)


def tpm2_table(laml=65536, length=76):
    t = bytearray(76)
    t[0:4] = b"TPM2"
    t[4:8] = length.to_bytes(4, "little")
    t[64:68] = laml.to_bytes(4, "little")
    t[68:76] = (0x7E000000).to_bytes(8, "little")
    return bytes(t)


def status(state="met", rc_checks="pass"):
    return {"checks": [{"id": "PM-2", "title": "x", "status": rc_checks, "basis": "local", "detail": f"root=UUID={ROOT_UUID}",
                        "evidence": {"proc_cmdline": CMDLINE, "nic": MAC, "disk": DISK, "home": f"/var/home/{USER}/.steam",
                                     "owner": f"games of {USER2}", "db": PEM, "hostname": HOST}},
                       {"id": "TPM-1", "title": "y", "status": "pass", "basis": "local", "detail": "", "evidence": {}}],
            "verdict": {"state": state, "failing": [] if state == "met" else ["PM-2"]},
            "last_attestation": {"result": {"subject": {"ek_pseudonym": "SECRETPSEUDONYM"}}},
            "last_attestation_check": {"boot": "CHECK-OF-THE-SAVED-RESULT"}, "tpm": {"manufacturer": "INTC"},
            "board": {"maker": "Gigabyte", "contact": f"{USER}@example.com"}}


class Stand:
    """The made-up PC's answers, one per read-only command."""

    def __init__(self):
        self.answers = {
            ("rpm-ostree", "status", "--json"): (0, json.dumps({"deployments": [
                deployment("45.20261207-tgos.0.1.8", NEW_DIGEST, booted=True, packages=["secret-package"]),
                deployment("45.20261125-tgos.0.1.7", OLD_DIGEST, packages=["secret-package"])]}), ""),
            ("journalctl", "-b", "-u", "tgos-status.service", "-o", "json", "--no-pager"): (0, journal_json(
                (11.5, "Starting tgos-status.service - TGOS platform status snapshot..."),
                (11.9, "waited 0.21 s for the end of processes from before the capability drop: plymouthd"),
                (12.4, "wrote /run/tgos/status.json: EAC v2 local verdict met"),
                (900.0, "wrote /run/tgos/status.json: EAC v2 local verdict not_met; error: x")), ""),
            ("journalctl", "-b", "-o", "cat", "--no-pager"): (0, f"Linux version 7.3.6\nsession opened for user {USER}\nlink {MAC} up\n", ""),
            (fsr.TGOS, "status", "--json"): (0, json.dumps(status()), ""),
            ("journalctl", "-b", "-k", "-t", "tgos-gpu-runtime-pm", "-o", "cat", "--no-pager"): (0, GPU_LINE + "\n", ""),
            ("systemctl", "show", "greenboot-healthcheck.service", "--property=Result,ActiveState,ExecMainStatus"):
                (0, "Result=success\nActiveState=active\nExecMainStatus=0\n", ""),
            ("journalctl", "-b", "-u", "greenboot-healthcheck.service", "-o", "cat", "--no-pager"):
                (0, "INFO  greenboot            > greenboot health-check passed.\n", ""),
            ("grub2-editenv", "/boot/grub2/grubenv", "list"):
                (0, f"saved_entry=ostree-1\nboot_success=1\nkernelopts=root=UUID={ROOT_UUID} rw\nmenu_auto_hide=1\n", ""),
            (fsr.TGOS, "bootentries", "status", "--json"): (0, json.dumps({
                "up_to_date": True, "key_entry": True, "errors": [],
                "key_file": {"state": "current", "path": "/boot/efi/TGOS-KERNEL-KEY.cer", "note": ""},
                "default_entries": [{"options": f"root=UUID={ROOT_UUID} rw tgos.mode=protected"}]}), ""),
            ("tpm2_getcap", "properties-fixed"): (0, 'TPM2_PT_MANUFACTURER:\n  raw: 0x494E5443\n  value: "INTC"\n', ""),
            ("systemd-analyze", "time"): (0, "Startup finished in 13.8s (firmware) + 3.1s (loader) + 21.6s (userspace) = 38.5s\n", ""),
            ("systemctl", "--failed", "--plain", "--no-legend", "--no-pager"): (0, "", ""),
            ("timedatectl", "show", "--property=LocalRTC,NTPSynchronized"): (0, "LocalRTC=yes\nNTPSynchronized=yes\n", ""),
            ("systemctl", "show", "uupd.timer", "--property=UnitFileState,ActiveState"): (0, "UnitFileState=enabled\nActiveState=active\n", ""),
        }

    def __call__(self, argv):
        return self.answers[argv]


def write(root: Path, rel: str, content):
    p = root / rel
    p.parent.mkdir(parents=True, exist_ok=True)
    (p.write_bytes if isinstance(content, bytes) else p.write_text)(content)


@pytest.fixture
def pc(tmp_path):
    root = tmp_path / "pc"
    write(root, "etc/hostname", "")
    write(root, "proc/sys/kernel/hostname", HOST + "\n")
    write(root, "etc/passwd", f"root:x:0:0:root:/root:/bin/bash\n{USER}:x:1000:1000::/var/home/{USER}:/bin/bash\n"
                              f"{USER2}:x:1001:1001::/var/home/jp:/bin/bash\nnobody:x:65534:65534::/:/sbin/nologin\n")
    write(root, "proc/cmdline", CMDLINE + "\n")
    write(root, "proc/sys/kernel/random/boot_id", THIS_BOOT + "\n")
    write(root, "proc/uptime", "312.5 600.0\n")
    snap = status() | {"meta": {"boot_id": THIS_BOOT, "boot_time": 1_800_000_000, "generated_at": 1_800_000_014}}
    write(root, "run/tgos/status.json", json.dumps(snap))
    write(root, "sys/kernel/security/tpm0/binary_bios_measurements", b"\0" * 54507)
    write(root, "sys/firmware/acpi/tables/TPM2", tpm2_table())
    for slot, vendor, cls, control in (("0000:03:00.0", "0x1002", "0x030000", "on"), ("0000:00:02.0", "0x8086", "0x030000", "auto"),
                                       ("0000:04:00.0", "0x1002", "0x040300", "auto")):
        write(root, f"sys/bus/pci/devices/{slot}/vendor", vendor + "\n")
        write(root, f"sys/bus/pci/devices/{slot}/class", cls + "\n")
        write(root, f"sys/bus/pci/devices/{slot}/power/control", control + "\n")
        write(root, f"sys/bus/pci/devices/{slot}/power/runtime_status", "active\n")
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


NAMES = ["A new version started", "Status check during the start (tgos-status.service)",
         "No CryptographyDeprecationWarning in this start (KI-02)", "sudo tgos status now", "Graphics card kept powered (KI-80)",
         "greenboot's health check of this start", "Boot entries and key file", "Event log fits the firmware's log area",
         "Start of the system"]


# --- a good first start -------------------------------------------------------------------------------------------------------------
def test_a_good_first_start_passes_every_check(pc, tmp_path):
    rc, out = run(pc, tmp_path)
    assert rc == 0
    report = (out / "report.md").read_text()
    assert report.startswith("# First start of TGOS 0.1.8 on a real PC (PHYSICAL, 2027-01-15 08:05 UTC)")
    for name in NAMES:
        assert row(out, name)[1] == "PASS", name
    assert row(out, "TPM (shown only)")[1] == "INFO"
    assert "Yes: the search of CLAUDE.md rule 4 and for this PC's names found nothing." in report
    assert sorted(p.name for p in (out / "raw").iterdir()) == sorted([
        "versions.txt", "tgos-status-journal.txt", "status-file.json", "tgos-status-now.json", "gpu.txt", "greenboot.txt",
        "bootentries.json", "tpm-properties-fixed.txt", "system.txt", "cmdline.txt"])


def test_what_each_row_says(pc, tmp_path):
    _, out = run(pc, tmp_path)
    assert row(out, NAMES[0])[2] == ("running 45.20261207-tgos.0.1.8 (sha256:f0f0f0f0f0f0...); other entry 45.20261125-tgos.0.1.7 "
                                     "(sha256:2f2f2f2f2f2f...); loaded none")
    assert row(out, NAMES[1])[2] == ("first snapshot at 12.4 s: verdict met; it waited 0.21 s for the end of processes from before the "
                                     "capability drop: plymouthd; the dashboard's file /run/tgos/status.json: verdict met, taken 14 s "
                                     "after the start")
    assert row(out, NAMES[2])[2] == "none in 3 lines of this start's journal"
    assert row(out, NAMES[3])[2] == "exit 0, verdict met; every check pass or n/a"
    assert row(out, NAMES[4])[2] == ('the rule says "switched off for this boot"; power/control on; amdgpu.runpm=0 is not on the command '
                                     "line; amdgpu.ppfeaturemask=0xfff7bfff kept")
    assert row(out, NAMES[5])[2].startswith("passed; GRUB's environment: saved_entry=ostree-1, boot_success=1, menu_auto_hide=1; "
                                            "/boot/grub2/grub.cfg: 2 lines with boot_counter")
    assert "the glued line 'save_env boot_success### END ...'" in row(out, NAMES[5])[2]
    assert row(out, NAMES[6])[2] == "mode protected; General block up to date: True; key entry: True; key file: current; exit 0"
    assert row(out, NAMES[7])[2].startswith("event log 54,507 bytes; the firmware's minimum log area (LAML) 65,536 bytes; 11,029 bytes left.")
    assert row(out, NAMES[8])[2].startswith("failed units: none; Startup finished in 13.8s (firmware)")
    assert "LocalRTC=yes NTPSynchronized=yes; uupd.timer UnitFileState=enabled ActiveState=active" in row(out, NAMES[8])[2]
    tpm = row(out, "TPM (shown only)")[2]
    assert "manufacturer INTC" in tpm and "issuer CN=Test PTT CA; subject (empty)" in tpm


# --- it only reads ------------------------------------------------------------------------------------------------------------------
def test_it_runs_only_read_only_commands_and_writes_only_its_folder(pc, tmp_path):
    before = {p: p.read_bytes() for p in pc.root.rglob("*") if p.is_file()}
    run(pc, tmp_path)
    assert pc.commands and all(c in fsr.READ_ONLY for c in pc.commands)
    assert len(set(pc.commands)) == len(fsr.READ_ONLY)                 # each command once, and nothing else
    assert {p: p.read_bytes() for p in pc.root.rglob("*") if p.is_file()} == before
    assert sorted(p.name for p in tmp_path.iterdir()) == ["out", "pc"]


@pytest.mark.parametrize("argv", [("rpm-ostree", "upgrade"), ("systemctl", "reboot"), ("grub2-editenv", "/boot/grub2/grubenv", "set", "x=1"),
                                  (fsr.TGOS, "attest"), ("tpm2_nvread", "0x01c00002")])
def test_a_command_that_is_not_read_only_is_refused(pc, argv):
    with pytest.raises(AssertionError):
        pc.sh(*argv)
    assert pc.commands == []


def test_the_read_only_commands_are_these():
    words = {w for argv in fsr.READ_ONLY for w in argv}
    assert not words & {"upgrade", "rollback", "reboot", "start", "stop", "restart", "set", "unset", "attest", "regenerate", "remove",
                        "deploy", "rebase", "switch", "kargs", "cleanup", "nvwrite", "evictcontrol", "clear"}
    assert {argv[0] for argv in fsr.READ_ONLY} == {"rpm-ostree", "journalctl", fsr.TGOS, "systemctl", "grub2-editenv", "tpm2_getcap",
                                                   "systemd-analyze", "timedatectl"}
    assert [a for a in fsr.READ_ONLY if a[0] == "systemctl"] == [
        ("systemctl", "show", "greenboot-healthcheck.service", "--property=Result,ActiveState,ExecMainStatus"),
        ("systemctl", "--failed", "--plain", "--no-legend", "--no-pager"),
        ("systemctl", "show", "uupd.timer", "--property=UnitFileState,ActiveState")]


# --- what never reaches the folder --------------------------------------------------------------------------------------------------
def test_names_ids_and_home_folders_are_replaced(pc, tmp_path):
    _, out = run(pc, tmp_path)
    text = everything(out)
    for private in (HOST, USER, USER2, ROOT_UUID, THIS_BOOT, MAC, DISK, f"{USER}@example.com", "/var/home/", "/home/", "BEGIN CERTIFICATE"):
        assert private.lower() not in text.lower(), private
    assert "root=UUID=<uuid>" in text and "<mac>" in text and "<certificate removed>" in text and "games of user" in text and "<disk id>" in text and "<home>/.steam" in text and "<e-mail>" in text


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


def test_grubs_environment_is_reported_by_its_known_variables_only(pc, tmp_path):
    _, out = run(pc, tmp_path)
    assert "kernelopts" not in everything(out)
    pc.stand.answers[("grub2-editenv", "/boot/grub2/grubenv", "list")] = (0, "boot_counter=4\nboot_success=0\nfallback=1\n"
                                                                            f"greenboot_next_deployment_id={NEW_DIGEST}\n"
                                                                            f"tgos_counted={NEW_DIGEST}\nfoo=bar\n", "")
    _, out = run(pc, tmp_path, "out2")
    assert (f"GRUB's environment: boot_counter=4, boot_success=0, fallback=1, greenboot_next_deployment_id={NEW_DIGEST}, "
            f"tgos_counted={NEW_DIGEST};") in row(out, NAMES[5])[2] and "foo" not in everything(out)


def test_a_grub_cfg_without_the_glued_line_is_named_so(pc, tmp_path):
    write(pc.root, "boot/grub2/grub.cfg", "set boot_success=0\nsave_env boot_success\n### END 08_greenboot.cfg ###\n")
    _, out = run(pc, tmp_path)
    assert "/boot/grub2/grub.cfg: 0 lines with boot_counter (greenboot's counting), no glued 'save_env boot_success###' line" in row(out, NAMES[5])[2]


def test_a_private_leftover_stops_the_commit(pc, tmp_path):
    s = status()
    s["checks"][1]["detail"] = "by-id wwn-unknownform and /dev/disk/by-id/ata-short"
    pc.stand.answers[(fsr.TGOS, "status", "--json")] = (0, json.dumps(s), "")
    rc, out = run(pc, tmp_path)
    report = (out / "report.md").read_text()
    assert rc == 3 and "**NO.** The search found" in report and "raw/tgos-status-now.json:" in report
    assert "wwn-unknownform" not in report                            # the place is named, never the text


def test_the_search_looks_for_the_pcs_names_too(tmp_path):
    (tmp_path / "a.txt").write_text("nothing\nfiles of Alexq here\nalexqz is another word\n")
    assert fsr.search(tmp_path, [USER]) == ["a.txt:2"] and fsr.search(tmp_path, []) == []


def test_the_search_does_not_take_data_for_a_disk_id(tmp_path):
    (tmp_path / "a.txt").write_text("metadata-store and update-data-1\nwwn-0x5002538e\n")
    assert fsr.search(tmp_path, []) == ["a.txt:2"]


# --- what fails or is not seen ------------------------------------------------------------------------------------------------------
def fails(pc, tmp_path, name, state):
    rc, out = run(pc, tmp_path)
    assert rc == 1 and row(out, name)[1] == state
    assert [n for n in NAMES if row(out, n)[1] != "PASS"] == [name]
    return row(out, name)[2]


@pytest.mark.parametrize("verdict", ["not_met", "met_on_virtual_tpm"])
def test_a_status_check_of_the_start_that_is_not_met_fails(pc, tmp_path, verdict):
    pc.stand.answers[("journalctl", "-b", "-u", "tgos-status.service", "-o", "json", "--no-pager")] = (0, journal_json(
        (12.4, f"wrote /run/tgos/status.json: EAC v2 local verdict {verdict}"), (900.0, "wrote /run/tgos/status.json: EAC v2 local verdict met")), "")
    assert fails(pc, tmp_path, NAMES[1], "FAIL").startswith(f"first snapshot at 12.4 s: verdict {verdict}; it waited for nothing")


def test_no_snapshot_of_this_start_is_not_seen(pc, tmp_path):
    pc.stand.answers[("journalctl", "-b", "-u", "tgos-status.service", "-o", "json", "--no-pager")] = (0, "", "")
    assert fails(pc, tmp_path, NAMES[1], "NOT SEEN").startswith("no snapshot line of this start in the journal")


def test_a_status_file_of_another_start_is_named_so(pc, tmp_path):
    snap = status() | {"meta": {"boot_id": OTHER_BOOT, "boot_time": 1, "generated_at": 2}}
    write(pc.root, "run/tgos/status.json", json.dumps(snap))
    _, out = run(pc, tmp_path)
    assert row(out, NAMES[1])[2].endswith("verdict met, NOT of this start")


def test_the_cryptography_warning_fails(pc, tmp_path):
    pc.stand.answers[("journalctl", "-b", "-o", "cat", "--no-pager")] = (0, "a\nCryptographyDeprecationWarning: Parsed a serial number\n", "")
    assert fails(pc, tmp_path, NAMES[2], "FAIL") == "1 of 2 lines of this start's journal"


def test_an_empty_journal_is_not_seen(pc, tmp_path):
    pc.stand.answers[("journalctl", "-b", "-o", "cat", "--no-pager")] = (0, "", "")
    assert fails(pc, tmp_path, NAMES[2], "NOT SEEN") == "this start's journal has no lines"


@pytest.mark.parametrize("answer", [(1, "", "Failed to connect to bus"), (None, "", "FileNotFoundError: journalctl")])
def test_a_journal_that_does_not_answer_is_not_seen(pc, tmp_path, answer):
    pc.stand.answers[("journalctl", "-b", "-o", "cat", "--no-pager")] = answer
    assert fails(pc, tmp_path, NAMES[2], "NOT SEEN").startswith("journalctl failed: ")


def test_tgos_status_not_met_fails(pc, tmp_path):
    pc.stand.answers[(fsr.TGOS, "status", "--json")] = (1, json.dumps(status("not_met", "fail")), "")
    assert fails(pc, tmp_path, NAMES[3], "FAIL") == "exit 1, verdict not_met; not pass: PM-2 fail"


@pytest.mark.parametrize("rc", [1, 0])
def test_tgos_status_needs_both_exit_0_and_met(pc, tmp_path, rc):
    pc.stand.answers[(fsr.TGOS, "status", "--json")] = (rc, json.dumps(status("met" if rc else "met_on_virtual_tpm")), "")
    fails(pc, tmp_path, NAMES[3], "FAIL")


def test_the_workaround_on_the_command_line_fails(pc, tmp_path):
    write(pc.root, "proc/cmdline", CMDLINE + " amdgpu.runpm=0\n")
    assert "amdgpu.runpm=0 IS on the command line" in fails(pc, tmp_path, NAMES[4], "FAIL")


def test_a_missing_line_of_the_rule_fails(pc, tmp_path):
    pc.stand.answers[("journalctl", "-b", "-k", "-t", "tgos-gpu-runtime-pm", "-o", "cat", "--no-pager")] = (0, "", "")
    assert fails(pc, tmp_path, NAMES[4], "FAIL").startswith("the rule's line \"switched off for this boot\" is missing")


def test_a_card_left_to_power_down_fails(pc, tmp_path):
    write(pc.root, "sys/bus/pci/devices/0000:03:00.0/power/control", "auto\n")
    assert "power/control auto" in fails(pc, tmp_path, NAMES[4], "FAIL")


def test_no_amd_card_is_not_seen(pc, tmp_path):
    write(pc.root, "sys/bus/pci/devices/0000:03:00.0/vendor", "0x10de\n")
    assert fails(pc, tmp_path, NAMES[4], "NOT SEEN") == "no AMD display device"


def test_a_health_check_that_did_not_pass_fails(pc, tmp_path):
    pc.stand.answers[("journalctl", "-b", "-u", "greenboot-healthcheck.service", "-o", "cat", "--no-pager")] = (0, "ERROR greenboot > x\n", "")
    assert fails(pc, tmp_path, NAMES[5], "FAIL").startswith("no 'health-check passed' line")


def test_no_lines_of_the_health_check_are_not_seen(pc, tmp_path):
    pc.stand.answers[("journalctl", "-b", "-u", "greenboot-healthcheck.service", "-o", "cat", "--no-pager")] = (0, "\n", "")
    assert fails(pc, tmp_path, NAMES[5], "NOT SEEN").startswith("no journal lines of greenboot's health check in this start; "
                                                                 "GRUB's environment: saved_entry=ostree-1")


def test_a_fallback_fails_even_with_a_passing_check(pc, tmp_path):
    pc.stand.answers[("journalctl", "-b", "-u", "greenboot-healthcheck.service", "-o", "cat", "--no-pager")] = (
        0, "WARN  greenboot > GRUB kernel fallback detected\nINFO  greenboot > greenboot health-check passed.\n", "")
    assert fails(pc, tmp_path, NAMES[5], "FAIL").startswith("passed; WARN greenboot > GRUB kernel fallback detected")


@pytest.mark.parametrize("change", [{"up_to_date": False}, {"key_file": {"state": "missing", "path": "x", "note": ""}}, {"key_file": None}])
def test_boot_entries_that_are_not_current_fail(pc, tmp_path, change):
    st = json.loads(pc.stand.answers[(fsr.TGOS, "bootentries", "status", "--json")][1]) | change
    pc.stand.answers[(fsr.TGOS, "bootentries", "status", "--json")] = (0, json.dumps(st), "")
    fails(pc, tmp_path, NAMES[6], "FAIL")


def test_boot_entries_status_that_exits_1_fails(pc, tmp_path):
    pc.stand.answers[(fsr.TGOS, "bootentries", "status", "--json")] = (1, pc.stand.answers[(fsr.TGOS, "bootentries", "status", "--json")][1], "")
    fails(pc, tmp_path, NAMES[6], "FAIL")


def test_an_event_log_larger_than_the_log_area_fails(pc, tmp_path):
    write(pc.root, "sys/firmware/acpi/tables/TPM2", tpm2_table(laml=54507))
    assert "0 bytes left" in fails(pc, tmp_path, NAMES[7], "FAIL")


@pytest.mark.parametrize("table", [tpm2_table()[:64], tpm2_table(length=64), b"TCPA" + tpm2_table()[4:]])
def test_a_tpm2_table_without_a_log_area_is_not_seen(pc, tmp_path, table):
    write(pc.root, "sys/firmware/acpi/tables/TPM2", table)
    assert fails(pc, tmp_path, NAMES[7], "NOT SEEN") == ("event log 54,507 bytes; the ACPI TPM2 table names no log area (or could not be "
                                                         "read)")


def test_laml_and_lasa_are_read_where_linux_reads_them():
    assert fsr.laml(tpm2_table(laml=0x40000)) == (0x40000, 0x7E000000)
    assert fsr.laml(None) is None and fsr.laml(b"") is None


def test_failed_units_fail(pc, tmp_path):
    pc.stand.answers[("systemctl", "--failed", "--plain", "--no-legend", "--no-pager")] = (
        0, "tgos-x.service loaded failed failed X\nfoo.mount loaded failed failed Y\n", "")
    assert fails(pc, tmp_path, NAMES[8], "FAIL").startswith("failed units: tgos-x.service, foo.mount;")


def test_failed_units_that_cannot_be_asked_are_not_seen(pc, tmp_path):
    pc.stand.answers[("systemctl", "--failed", "--plain", "--no-legend", "--no-pager")] = (1, "", "Failed to connect to bus: Host is down\nmore")
    assert fails(pc, tmp_path, NAMES[8], "NOT SEEN") == ("systemctl --failed did not answer (exit 1; Failed to connect to bus: Host is "
                                                         "down); Startup finished in 13.8s (firmware) + 3.1s (loader) + 21.6s "
                                                         "(userspace) = 38.5s")


def deps(*ds):
    return (0, json.dumps({"deployments": list(ds)}), "")


def test_a_running_version_that_is_not_the_default_fails(pc, tmp_path):
    pc.stand.answers[("rpm-ostree", "status", "--json")] = deps(deployment("45.20261207-tgos.0.1.9", NEW_DIGEST),
                                                                deployment("45.20261207-tgos.0.1.8", OLD_DIGEST, booted=True))
    assert "not the default entry" in fails(pc, tmp_path, NAMES[0], "FAIL")


@pytest.mark.parametrize("other", ["45.20261207-tgos.0.1.8", "45.20261207-tgos.0.1.9", "41.20250101.0", None])
def test_no_change_to_a_newer_version_is_not_seen(pc, tmp_path, other):
    ds = [deployment("45.20261207-tgos.0.1.8", NEW_DIGEST, booted=True)] + ([deployment(other, OLD_DIGEST)] if other else [])
    pc.stand.answers[("rpm-ostree", "status", "--json")] = deps(*ds)
    assert fails(pc, tmp_path, NAMES[0], "NOT SEEN").endswith("No change to a newer TGOS version is seen in the boot entries")


def test_a_loaded_update_is_named_and_does_not_count_as_an_entry(pc, tmp_path):
    pc.stand.answers[("rpm-ostree", "status", "--json")] = deps(deployment("45.20261220-tgos.0.1.9", "sha256:" + "ab" * 32, staged=True),
                                                                deployment("45.20261207-tgos.0.1.8", NEW_DIGEST, booted=True),
                                                                deployment("45.20261125-tgos.0.1.7", OLD_DIGEST))
    rc, out = run(pc, tmp_path)
    assert rc == 0 and row(out, NAMES[0])[2].endswith("loaded 45.20261220-tgos.0.1.9 (sha256:abababababab...)")


def test_rpm_ostree_without_an_answer_is_not_seen(pc, tmp_path):
    pc.stand.answers[("rpm-ostree", "status", "--json")] = (1, "", "error: Couldn't start daemon")
    rc, out = run(pc, tmp_path, "first")
    assert rc == 1 and row(out, NAMES[0]) == [NAMES[0], "NOT SEEN", "rpm-ostree status --json gave no deployments (exit 1; error: "
                                                                     "Couldn't start daemon)"]
    assert (out / "report.md").read_text().startswith("# First start of TGOS unknown on a real PC")


# --- how it is run ------------------------------------------------------------------------------------------------------------------
def test_a_folder_with_files_is_refused(pc, tmp_path):
    (tmp_path / "out").mkdir()
    (tmp_path / "out" / "keep.txt").write_text("x")
    rc, _ = run(pc, tmp_path)
    assert rc == 2 and [p.name for p in (tmp_path / "out").iterdir()] == ["keep.txt"]


def test_an_empty_folder_is_taken(pc, tmp_path):
    (tmp_path / "out").mkdir()
    assert run(pc, tmp_path)[0] == 0


def test_the_folder_is_the_runners_only(pc, tmp_path):
    _, out = run(pc, tmp_path)
    assert out.stat().st_mode & 0o777 == 0o700


def test_the_default_folder_names_the_version_and_the_day(pc, tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    assert fsr.main([], pc=pc, when=1_800_000_312) == 0
    assert (tmp_path / "first-start-0.1.8-2027-01-15" / "report.md").is_file()


def test_it_needs_root(monkeypatch, capsys):
    monkeypatch.setattr(fsr.os, "geteuid", lambda: 1000)
    assert fsr.main([]) == 2 and "must run as root" in capsys.readouterr().err


@pytest.mark.parametrize("argv", [["a", "b"], ["--help"]])
def test_usage(argv, capsys):
    assert fsr.main(argv) == 2 and "usage: sudo python3 -I tools/first-start-report.py [OUTDIR]" in capsys.readouterr().err


def test_generic_host_names_are_not_replaced(pc, tmp_path):
    write(pc.root, "proc/sys/kernel/hostname", "bazzite\n")
    _, out = run(pc, tmp_path)
    assert "ghcr.io/mattgrass2001-bit/tgos:stable" in (out / "raw/versions.txt").read_text()
    assert fsr.names(pc) == [USER2, USER, "jp"]
