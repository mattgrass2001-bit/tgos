"""Microsoft's 2023 Secure Boot certificates in the firmware's KEK and db (src/tgos/status/sbcerts.py, D-080): shown by `tgos status`, the
dashboard and the Windows pre-check, never counted. The certificates in tests/fixtures/secureboot-certs/ are Microsoft's own files
(evidence/secureboot-certs/fetch-2026-12-15.txt: byte-identical in Microsoft's PKI repository and in microsoft/secureboot_objects)."""
from __future__ import annotations

import hashlib
import json
import os
import platform
import struct
import sys
import types
from pathlib import Path

import pytest

from tgos.eventlog import tcg, uefi
from tgos.status import boardinfo as B
from tgos.status import sbcerts as S
from tgos.status import tpminfo as T

ROOT = Path(__file__).resolve().parents[1]
DER = {c.id: (ROOT / "tests/fixtures/secureboot-certs" / f"{c.id}.der").read_bytes() for c in S.CERTS}
X509 = uefi.guid_bytes(uefi.EFI_CERT_X509_GUID)
SHA256 = uefi.guid_bytes(uefi.EFI_CERT_SHA256_GUID)
MS = uefi.guid_bytes(uefi.MICROSOFT_OWNER_GUID)
OEM_CERT = b"\x30\x0a" + bytes(range(10))                 # a certificate of the PC's maker: anything that is not Microsoft's
ALL_KEK, ALL_DB = ("kek-2011", "kek-2023"), ("windows-2011", "windows-2023", "uefi-2011", "uefi-2023", "option-rom-2023")
OLD_KEK, OLD_DB = ("kek-2011",), ("windows-2011", "uefi-2011")


@pytest.fixture(autouse=True)
def _x86_64(monkeypatch):
    """read_linux() compares dbx only on 64-bit x86 PCs (platform.machine()): the tests must not depend on the machine they run on."""
    monkeypatch.setattr(platform, "machine", lambda: "x86_64")


def esl(*items, pad: int = 0) -> bytes:
    """One EFI_SIGNATURE_LIST per item: a certificate id, or DER bytes."""
    out = b""
    for item in items:
        data = (DER[item] if isinstance(item, str) else item) + bytes(pad)
        out += X509 + struct.pack("<III", 28 + 16 + len(data), 0, 16 + len(data)) + MS + data
    return out


def hashes(*digests: bytes) -> bytes:
    return SHA256 + struct.pack("<III", 28 + 48 * len(digests), 0, 48) + b"".join(MS + d for d in digests)


def pc(kek=ALL_KEK, db=ALL_DB, pk=True, sb="on", virt="none", kek_extra=(OEM_CERT,), db_extra=()) -> S.SecureBootCerts:
    return S.describe({"PK": esl(OEM_CERT) if pk else None, "KEK": esl(*kek_extra, *kek) or None, "db": esl(*db, *db_extra) or None}, sb,
                      virt)


def ids(info: S.SecureBootCerts) -> list[str]:
    return [n.id for n in info.notes]


# =============================================================================================================================================
# the certificates
# =============================================================================================================================================
def test_the_table_is_microsofts_files():
    from cryptography import x509
    for c in S.CERTS:
        assert hashlib.sha256(DER[c.id]).hexdigest() == c.cert_sha256
        cert = x509.load_der_x509_certificate(DER[c.id])
        assert cert.subject.rfc4514_string().startswith(f"CN={c.name},O=Microsoft Corporation")
        assert str(c.year) in c.name
    assert [c.store for c in S.CERTS].count("KEK") == 2 and len({c.cert_sha256 for c in S.CERTS}) == 7


def test_the_three_microsoft_db_certificates_agree_with_the_well_known_keys():
    """data/wellknown-keys/ pins the same files by their certificate hash (it is the Secure Boot policy's list, not changed here)."""
    index = json.loads((ROOT / "data/wellknown-keys/index.json").read_text())
    pinned = {k["name"]: k["cert_sha256"] for k in index["keys"] if k["name"].startswith("Microsoft")}
    for c in S.CERTS:
        if c.name in pinned:
            assert pinned[c.name] == c.cert_sha256
    assert len([c for c in S.CERTS if c.name in pinned]) == 3


# =============================================================================================================================================
# what the lists say
# =============================================================================================================================================
def test_a_firmware_with_all_of_microsofts_2023_certificates_gets_no_note():
    i = pc()
    assert i.read and i.kek == list(ALL_KEK) and i.db == list(ALL_DB) and i.kek_other == 1 and i.missing == [] and i.notes == []
    assert i.text == "the firmware holds Microsoft's 2023 certificates" and i.status == "info"


def test_a_firmware_with_only_the_2011_certificates():
    i = pc(kek=OLD_KEK, db=OLD_DB)
    assert i.missing == ["kek-2023", "windows-2023", "uefi-2023", "option-rom-2023"]
    assert i.text.startswith("the firmware lacks 4 of Microsoft's 2023 certificates: Microsoft Corporation KEK 2K CA 2023, Windows UEFI CA")
    assert ids(i) == ["UEFI-CA-2023", "WINDOWS-CA-2023", "OPTION-ROM-CA-2023", "KEK-2023"] and i.status == "warn"
    levels = {n.id: n.level for n in i.notes}
    assert levels == {"UEFI-CA-2023": "warn", "WINDOWS-CA-2023": "info", "OPTION-ROM-CA-2023": "info", "KEK-2023": "warn"}
    uefi_note = i.notes[0].text
    assert "TGOS's shim carries signatures under both" in uefi_note and "starts today" in uefi_note and "may not start" in uefi_note
    assert "`fwupdmgr update`" in uefi_note and S.MS_SIGNING in i.notes[0].sources


@pytest.mark.parametrize("missing", ["uefi-2023", "windows-2023", "option-rom-2023"])
def test_each_db_certificate_alone(missing):
    note = {"uefi-2023": "UEFI-CA-2023", "windows-2023": "WINDOWS-CA-2023", "option-rom-2023": "OPTION-ROM-CA-2023"}[missing]
    i = pc(db=[x for x in ALL_DB if x != missing])
    assert i.missing == [missing] and ids(i) == [note]
    assert i.status == ("warn" if missing == "uefi-2023" else "info")


def test_the_2023_kek_alone():
    i = pc(kek=OLD_KEK)
    assert i.missing == ["kek-2023"] and ids(i) == ["KEK-2023"] and "Platform Key" in i.notes[0].text


def test_a_db_without_microsofts_certificates_for_other_systems():
    i = pc(db=("windows-2011", "windows-2023"))
    assert ids(i)[0] == "THIRD-PARTY-CA" and "UEFI-CA-2023" not in ids(i) and i.notes[0].level == "warn"
    assert "Allow Microsoft 3rd Party UEFI CA" in i.notes[0].text


def test_a_kek_without_a_microsoft_key_is_the_owners_choice():
    i = pc(kek=(), kek_extra=(OEM_CERT, OEM_CERT + b"x"))
    assert "KEK-MICROSOFT" in ids(i) and "KEK-2023" not in ids(i) and i.missing == ["kek-2023"]
    assert {n.id: n.level for n in i.notes}["KEK-MICROSOFT"] == "info"


def test_a_certificate_in_the_wrong_list_does_not_count():
    i = pc(kek=OLD_KEK, db=ALL_DB + ("kek-2023",))
    assert "kek-2023" in i.db and i.missing == ["kek-2023"] and ids(i) == ["KEK-2023"]


def test_setup_mode():
    i = pc(kek=(), db=(), pk=False, sb="off", kek_extra=())
    assert i.keys == "none" and i.text == "the firmware has no Secure Boot keys (setup mode)" and ids(i) == ["NO-KEYS"]
    assert S.text_lines(i)[1:3] == ["  KEK: empty", "  db: empty"]


def test_the_advice_to_restore_the_factory_keys_says_what_that_can_do_to_windows():
    for i in (pc(kek=(), db=(), pk=False, sb="off", kek_extra=()), pc(pk=False, sb="off")):                  # no keys at all, and no Platform Key only
        said = next(n.text for n in i.notes if n.id == "NO-KEYS")
        assert "Restore the factory keys" in said and "may lack Windows UEFI CA 2023" in said and "turn Secure Boot off to start it" in said, said


def test_secure_boot_off_is_said_only_with_another_note():
    assert ids(pc(sb="off")) == [] and pc(sb="off").text.endswith("(Secure Boot is off)")
    assert ids(pc(db=OLD_DB, sb="off"))[-1] == "SECURE-BOOT-OFF"
    assert pc(sb="maybe").secure_boot == ""


def test_padding_after_a_certificate_is_ignored_but_a_changed_byte_is_not():
    padded = S.describe({"PK": esl(OEM_CERT), "KEK": esl(*ALL_KEK, pad=7), "db": esl(*ALL_DB, pad=1)}, "on")
    assert padded.kek == list(ALL_KEK) and padded.db == list(ALL_DB)
    changed = bytearray(DER["uefi-2023"])
    changed[-1] ^= 1
    i = S.describe({"PK": esl(OEM_CERT), "KEK": esl(*ALL_KEK), "db": esl("windows-2023", "uefi-2011", "option-rom-2023", bytes(changed))}, "on")
    assert "uefi-2023" not in i.db and i.db_other == 1 and "UEFI-CA-2023" in ids(i)


def test_a_hash_entry_with_a_certificates_digest_is_not_the_certificate():
    digest = hashlib.sha256(DER["uefi-2023"]).digest()
    i = S.describe({"PK": esl(OEM_CERT), "KEK": esl(*ALL_KEK), "db": esl("uefi-2011") + hashes(digest, bytes(32))}, "on")
    assert i.db == ["uefi-2011"] and i.db_other == 2


@pytest.mark.parametrize("data, cut", [
    (b"\x30\x03abcXYZ", b"\x30\x03abc"), (b"\x30\x81\x02ab\x00", b"\x30\x81\x02ab"), (b"\x30\x82\x00\x01a\x00\x00", b"\x30\x82\x00\x01a"),
    (b"\x30\x83\x00\x00\x01a\x00", b"\x30\x83\x00\x00\x01a"), (b"\x30\x84\x00\x00\x00\x01a", None), (b"\x31\x01a\x00", None),
    (b"\x30\x05ab", None), (b"\x30\x82\x01", None), (b"", None), (b"\x30", None)])
def test_the_der_length(data, cut):
    assert S.der_certificate(data) == (cut if cut is not None else data)


def test_a_list_that_cannot_be_read():
    i = S.describe({"PK": esl(OEM_CERT), "KEK": b"\x01" * 30, "db": esl(*ALL_DB)}, "on")
    assert i.kek_error.startswith("its signature lists cannot be read") and i.kek == [] and i.missing == []
    assert "KEK-2023" not in ids(i) and i.text == "the firmware's Secure Boot lists are incomplete or could not be read"
    assert S.text_lines(i)[1].startswith("  KEK: not read: its signature lists cannot be read")
    j = S.describe({"PK": "need root", "KEK": "the firmware's variables need root", "db": "the firmware's variables need root"}, "")
    assert j.read and j.text == "KEK and db could not be read" and j.keys == "" and j.notes == []


def test_more_entries_than_tgos_reads_is_an_error_not_a_crash():
    many = hashes(*[bytes([i % 256, i // 256]) + bytes(30) for i in range(uefi.MAX_SIGNATURE_ENTRIES + 1)])
    i = S.describe({"PK": esl(OEM_CERT), "KEK": esl(*ALL_KEK), "db": many}, "on")
    assert i.db_error and i.db == [] and i.notes == []


@pytest.mark.parametrize("odd", [5, ["x"], {"a": 1}, 3.5, True])
def test_odd_values_never_raise(odd):
    i = S.describe({"PK": odd, "KEK": odd, "db": odd}, odd, odd if isinstance(odd, str) else None)
    assert i.read and S.text_lines(i)


def test_a_virtual_machine_gets_no_note_and_a_container_says_so():
    vm = pc(db=OLD_DB, virt="kvm")
    assert vm.notes == [] and vm.text.endswith("(inside a virtual machine: kvm; these are the virtual machine's lists)")
    ct = pc(db=OLD_DB, virt="podman")
    assert ids(ct) == ["UEFI-CA-2023", "WINDOWS-CA-2023", "OPTION-ROM-CA-2023"] and "seen from a container: podman" in ct.text


def test_every_advice_to_change_the_firmware_warns_about_bitlocker_once_at_its_end():
    notes = pc(kek=OLD_KEK, db=OLD_DB).notes + pc(db=("windows-2011",)).notes + pc(kek=(), db=(), pk=False, sb="off", kek_extra=()).notes
    change = [n for n in notes if n.id in ("UEFI-CA-2023", "KEK-2023", "THIRD-PARTY-CA", "NO-KEYS")]
    assert len(change) == 4
    for n in change:
        assert n.text.endswith(T.BITLOCKER_NOTE) and n.text.lower().count("bitlocker") == 1, n.text
    assert all("bitlocker" not in n.text.lower() for n in notes if n not in change)


def test_every_source_is_https():
    notes = pc(kek=OLD_KEK, db=OLD_DB, sb="off").notes + pc(db=("windows-2011",)).notes + pc(kek=(), kek_extra=(OEM_CERT,)).notes
    assert all(u.startswith("https://") for n in notes for u in n.sources)


# =============================================================================================================================================
# reading it on Linux
# =============================================================================================================================================
def efivars(tmp_path: Path, **values) -> str:
    root = tmp_path / "efivars"
    root.mkdir()
    for name, data in values.items():
        guid = uefi.EFI_IMAGE_SECURITY_DATABASE if name == "db" else uefi.EFI_GLOBAL_VARIABLE
        (root / f"{name}-{guid}").write_bytes(b"\x27\x00\x00\x00" + data)
    return str(root)


def test_reading_it_on_linux(tmp_path):
    root = efivars(tmp_path, PK=esl(OEM_CERT), KEK=esl(OEM_CERT, *OLD_KEK), db=esl(*OLD_DB), SecureBoot=b"\x01")
    i = S.read_linux("none", root)
    assert i.read and i.secure_boot == "on" and i.keys == "set" and i.kek == ["kek-2011"] and i.db == list(OLD_DB)
    lines = S.text_lines(i)
    assert lines[0].startswith("Secure Boot certificates: the firmware lacks 4 of Microsoft's 2023 certificates")
    assert lines[0].endswith("; its dbx (the list of revoked boot programs) is empty")       # no dbx variable: nothing is revoked
    assert lines[1] == "  KEK: Microsoft Corporation KEK CA 2011, and 1 other entry"
    assert lines[2] == "  db: Microsoft Windows Production PCA 2011, Microsoft Corporation UEFI CA 2011"
    assert lines[3] == "  dbx: empty"
    assert lines[4].startswith("  [WARN] The firmware's db does not hold Microsoft UEFI CA 2023.")
    assert ids(i)[-1] == "DBX-OLD"


def test_reading_it_on_linux_in_setup_mode_and_with_secure_boot_off(tmp_path):
    i = S.read_linux("none", efivars(tmp_path, SecureBoot=b"\x00", db=b""))
    assert i.read and i.keys == "none" and i.secure_boot == "off" and ids(i) == ["NO-KEYS"]


def test_reading_it_on_linux_never_raises(tmp_path, monkeypatch):
    assert S.read_linux("none", str(tmp_path / "none")).error.startswith("this PC did not start in UEFI mode")
    root = efivars(tmp_path, db=esl(*ALL_DB), SecureBoot=b"\x01")
    monkeypatch.setattr(S, "describe", lambda *a, **k: 1 / 0)
    i = S.read_linux("none", root)
    assert not i.read and "ZeroDivisionError" in i.error and S.text_lines(i)[0].startswith("Secure Boot certificates: not read")


def test_a_variable_that_needs_root_or_is_too_large(tmp_path, monkeypatch):
    root = efivars(tmp_path, PK=esl(OEM_CERT), KEK=b"\x00" * (S.MAX_VARIABLE + 1), db=esl(*ALL_DB), SecureBoot=b"\x01")
    real_open = open

    def fake_open(path, *a, **k):
        if os.path.basename(str(path)).startswith("db-"):
            raise PermissionError(13, "Permission denied")
        return real_open(path, *a, **k)
    monkeypatch.setattr("builtins.open", fake_open)
    i = S.read_linux("none", root)
    assert i.db_error == "the firmware's variables need root" and i.kek_error == f"larger than {S.MAX_VARIABLE} bytes"


def test_a_variable_of_exactly_the_largest_size_is_read(tmp_path):
    body = esl(*ALL_KEK)
    body += hashes(*[bytes(32)] * ((S.MAX_VARIABLE - len(body) - 28) // 48))
    body += bytes(S.MAX_VARIABLE - len(body))
    assert len(body) == S.MAX_VARIABLE
    path = tmp_path / "v"
    path.write_bytes(b"\x27\x00\x00\x00" + body)
    assert S.read_variable(str(path)) == body


def test_only_the_four_lists_and_the_secure_boot_switches_are_opened(tmp_path, monkeypatch):
    root = efivars(tmp_path, PK=esl(OEM_CERT), KEK=esl(*ALL_KEK), db=esl(*ALL_DB), SecureBoot=b"\x01", dbx=b"\x00" * 64)
    opened = []
    real_open = open
    monkeypatch.setattr("builtins.open", lambda path, *a, **k: opened.append(os.path.basename(str(path)).split("-")[0]) or real_open(path, *a, **k))
    S.read_linux("none", root)
    assert sorted(opened) == ["KEK", "PK", "SecureBoot", "SetupMode", "db", "dbx", "fw_platform_size"]


# =============================================================================================================================================
# tgos status, the dashboard, the Windows pre-check
# =============================================================================================================================================
def test_tgos_status_shows_the_certificates_and_keeps_its_exit_code(monkeypatch, capsys):
    from tgos import cli
    from tgos.policy.checks import EvalContext
    from tgos.status import collectors
    monkeypatch.setattr(os, "geteuid", lambda: 0)
    monkeypatch.setattr(collectors, "collect_local_measured_boot",
                        lambda *a, **k: types.SimpleNamespace(measured=None, context=EvalContext(mode="local", log_bound=False)))
    monkeypatch.setattr(cli, "_load_last_attestation", lambda: (None, ""))
    monkeypatch.setattr(T, "read_linux", lambda virt: T.TpmInfo(error="no /dev/tpmrm0"))
    monkeypatch.setattr(B, "read_linux", lambda virt: B.BoardInfo(error="no board data"))
    monkeypatch.setattr(S, "read_linux", lambda virt: S.SecureBootCerts(error="this PC did not start in UEFI mode"))
    rc_without = cli.main(["status", "--json"])
    assert json.loads(capsys.readouterr().out)["secure_boot_certs"]["read"] is False
    monkeypatch.setattr(S, "read_linux", lambda virt: pc(kek=OLD_KEK, db=OLD_DB))
    assert cli.main(["status", "--json"]) == rc_without                            # the certificates never change the exit code
    doc = json.loads(capsys.readouterr().out)
    assert [n["id"] for n in doc["secure_boot_certs"]["notes"]] == ["UEFI-CA-2023", "WINDOWS-CA-2023", "OPTION-ROM-CA-2023", "KEK-2023"]
    assert all(c["id"] not in ("UEFI-CA-2023", "KEK-2023") for c in doc["checks"])
    assert cli.main(["status"]) == rc_without
    out = capsys.readouterr().out
    assert "Secure Boot certificates: the firmware lacks 4 of Microsoft's 2023 certificates" in out
    assert "  KEK: Microsoft Corporation KEK CA 2011, and 1 other entry" in out and "[WARN] The firmware's KEK does not hold" in out


def test_the_dashboard_shows_the_certificates_and_checks_every_field():
    from tgos.dashboard.model import Inputs, SbCertsView, build_model, build_secure_boot_certs
    assert build_secure_boot_certs(None) == SbCertsView() and build_secure_boot_certs({"checks": []}).text.startswith("Not reported")
    assert build_secure_boot_certs({"secure_boot_certs": {"read": False, "error": "x"}}).text == "Not read: x"
    v = build_secure_boot_certs({"secure_boot_certs": pc(kek=OLD_KEK, db=OLD_DB).to_dict()})
    assert v.read and v.status == "warn" and [n["id"] for n in v.notes][0] == "UEFI-CA-2023"
    assert v.lines == ["KEK: Microsoft Corporation KEK CA 2011, and 1 other entry",
                       "db: Microsoft Windows Production PCA 2011, Microsoft Corporation UEFI CA 2011"]
    odd = build_secure_boot_certs({"secure_boot_certs": {"read": True, "text": 7, "kek": ["<b>x</b>", {}, "kek-2023"], "kek_other": True,
                                                         "db": "uefi-2023", "db_other": 10**30, "db_error": ["x"], "notes": "x"}})
    assert odd == SbCertsView(True, "info", "Secure Boot certificates", ["KEK: Microsoft Corporation KEK 2K CA 2023", "db: empty"], [])
    for src in (5, "https://a.example/", ["javascript:alert(1)"]):
        block = {"read": True, "notes": [{"level": "warn", "text": "t", "sources": src}]}
        assert build_secure_boot_certs({"secure_boot_certs": block}).notes[0]["sources"] == []
    m = build_model(Inputs(status={"secure_boot_certs": pc().to_dict()}))
    assert m.secure_boot_certs.read and m.secure_boot_certs.status == "info"
    assert "secure_boot_certs" in json.dumps(__import__("dataclasses").asdict(m))


def test_the_dashboard_draws_the_card():
    text = (ROOT / "src/tgos/dashboard/app.py").read_text(encoding="utf-8")
    assert 'info_card("Secure Boot certificates", sc.status, sc.text, sc.lines, sc.notes, sc.note)' in text


def _with_lists(kek: bytes, db: bytes, secure_boot: bytes | None = None):
    """The lab log with other KEK and db contents (and SecureBoot); facts() gives the TPM the values of the changed log."""
    from test_check_windows_pc import events, facts, with_data
    evs = []
    for e in events():
        if e.pcr == 7 and e.type == tcg.EV_EFI_VARIABLE_DRIVER_CONFIG:
            chars = struct.unpack_from("<Q", e.data, 16)[0]
            name = e.data[32:32 + 2 * chars].decode("utf-16-le")
            body = {"KEK": kek, "db": db, "SecureBoot": secure_boot}.get(name)
            if body is not None:
                e = with_data(e, e.data[:16] + struct.pack("<QQ", chars, len(body)) + e.data[32:32 + 2 * chars] + body)
        evs.append(e)
    return facts(evs)


def test_the_windows_precheck_reads_the_certificates_from_the_log():
    from test_check_windows_pc import facts, pc as check
    lab = [t for k, w, t in check.assess(facts()) if w == "Secure Boot certificates"]
    assert lab[:4] == ["the firmware holds Microsoft's 2023 certificates (at this start of the PC)",
                       "KEK: Microsoft Corporation KEK CA 2011, Microsoft Corporation KEK 2K CA 2023, and 1 other entry",
                       "db: Microsoft Windows Production PCA 2011, Windows UEFI CA 2023, Microsoft Corporation UEFI CA 2011, Microsoft UEFI CA 2023, "
                       "Microsoft Option ROM UEFI CA 2023",
                       "dbx: all 291 of Microsoft's revocations for 64-bit x86 PCs (its list as of 2026-12-01); all of its 154 optional ones"] \
        and len(lab) == 4
    old = _with_lists(esl(*OLD_KEK), esl(*OLD_DB))
    lines = [(k, t) for k, w, t in check.assess(old) if w == "Secure Boot certificates"]
    assert all(k == check.INFO for k, _ in lines) and len(lines) == 8
    assert lines[4][1].startswith("The firmware's db does not hold Microsoft UEFI CA 2023.")
    fixes = lambda f: [x for x in check.assess(f) if x[0] == check.FIX]  # noqa: E731
    assert fixes(old) == fixes(facts()) == []                                   # never a FIX: the exit status stays
    assert any("2023 Secure Boot certificates" in s for s in check.closing(old)) and check.closing(facts()) == []


def test_the_windows_precheck_names_windows_own_update():
    from test_check_windows_pc import facts, pc as check
    for update, words in (({"status": "Updated", "error": 0}, "has written the 2023 certificates and its new boot manager (UEFICA2023Status: Updated). ("),
                          ({"status": "InProgress", "error": 0x80070057}, "count from a later start on (UEFICA2023Status: InProgress) (error 0x80070057)."),
                          ({"status": "NotStarted"}, "has not started its update"),
                          ({"status": "x" * 100 + "\n", "error": True}, "(UEFICA2023Status: " + "x" * 40 + ").")):
        lines = [t for k, w, t in check.assess(facts(sb_update=update)) if w == "Secure Boot certificates"]
        assert words in lines[-1] and "5068202" in lines[-1] and "x" * 41 not in lines[-1] and "Restart" not in lines[-1]
    for update in (None, {}, {"status": None}, {"status": ""}, {"status": 5}, "Updated"):
        assert len([1 for k, w, t in check.assess(facts(sb_update=update)) if w == "Secure Boot certificates"]) == 4


def test_the_windows_precheck_without_a_usable_log_says_nothing_about_them():
    from test_check_windows_pc import facts, pc as check
    for f in (facts(log=b""), facts(log=b"\x00" * 7), facts(pcrs={}), facts(tpm_version=None)):
        lines = check.assess(f)
        assert "sb_certs" not in f and not any(w == "Secure Boot certificates" for _, w, _ in lines) and check.closing(f) == []


def test_the_windows_registry_values_by_type(monkeypatch):
    from test_check_windows_pc import pc as check
    values = {"UEFICA2023Status": "Updated", "UEFICA2023Error": 0, "Odd": b"\x01"}

    class Key:
        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False
    fake = types.SimpleNamespace(HKEY_LOCAL_MACHINE=1, KEY_READ=2, OpenKey=lambda *a: Key(),
                                 QueryValueEx=lambda k, name: (values[name], 1) if name in values else (_ for _ in ()).throw(OSError()))
    monkeypatch.setitem(sys.modules, "winreg", fake)
    text, number = check.registry(), check.registry(int)
    assert text(check.SERVICING, "UEFICA2023Status") == "Updated" and number(check.SERVICING, "UEFICA2023Error") == 0
    assert text(check.SERVICING, "UEFICA2023Error") is None and number(check.SERVICING, "UEFICA2023Status") is None
    assert text(check.SERVICING, "Odd") is None and number(check.SERVICING, "Missing") is None
    source = (ROOT / "tools/check-windows-pc.py").read_text(encoding="utf-8")
    assert r'"SYSTEM\CurrentControlSet\Control\SecureBoot\Servicing"' in source.replace("\\\\", "\\")


# =============================================================================================================================================
# after the review (evidence/secureboot-certs/review/REPORT.md)
# =============================================================================================================================================
def test_tgos_shim_carries_a_signature_under_each_certificate():
    """The claim in the UEFI-CA-2023 note: Fedora 45's shim-x64 16.1-7 (TGOS's shim, tests/fixtures/shim) is signed twice."""
    import gzip
    from cryptography.hazmat.primitives.serialization import pkcs7
    raw = gzip.decompress((ROOT / "tests/fixtures/shim/fedora-45-shim-x64-16.1-7.shimx64.efi.gz").read_bytes())
    pe = struct.unpack_from("<I", raw, 0x3C)[0]
    off, size = struct.unpack_from("<II", raw, pe + 24 + (112 if struct.unpack_from("<H", raw, pe + 24)[0] == 0x20B else 96) + 8 * 4)
    issuers, pos = [], off
    while pos < off + size:
        length = struct.unpack_from("<I", raw, pos)[0]
        certs = pkcs7.load_der_pkcs7_certificates(raw[pos + 8:pos + length])
        issuers.append({c.issuer.rfc4514_string().split(",")[0] for c in certs})
        pos += (length + 7) & ~7
    assert len(issuers) == 2
    assert "CN=Microsoft Corporation UEFI CA 2011" in issuers[0] and "CN=Microsoft UEFI CA 2023" in issuers[1]


def test_a_certificate_in_a_list_of_another_type_does_not_count():
    rsa = uefi.guid_bytes(uefi.EFI_CERT_RSA2048_GUID)
    data = DER["uefi-2023"]
    other_type = rsa + struct.pack("<III", 28 + 16 + len(data), 0, 16 + len(data)) + MS + data
    i = S.describe({"PK": esl(OEM_CERT), "KEK": esl(*ALL_KEK), "db": esl("uefi-2011") + other_type}, "on")
    assert "uefi-2023" not in i.db and i.db_other == 1


def test_an_empty_list_is_not_judged():
    i = pc(db=())
    assert i.missing == [] and ids(i) == [] and i.text == "the firmware's Secure Boot lists are incomplete or could not be read"
    j = pc(kek=(), kek_extra=())
    assert j.missing == [] and ids(j) == []


def test_setup_mode_is_claimed_only_when_the_firmware_says_so_or_pk_is_empty_with_secure_boot_off():
    empty = {"PK": None, "KEK": None, "db": None}
    assert S.describe(empty, "on").keys == "" and ids(S.describe(empty, "on")) == []            # Secure Boot on: PK cannot be empty
    assert S.describe(empty, "").keys == ""                                                    # unknown: no claim
    assert S.describe(empty, "off").keys == "none" and S.describe(empty, "on", setup_mode=True).keys == "none"
    assert S.describe(empty, "off", setup_mode=False).keys == ""
    assert S.describe({"PK": "not read", "KEK": None, "db": None}, "off").keys == ""
    assert S.describe({"PK": esl(OEM_CERT), "KEK": None, "db": None}, "off", setup_mode=True).keys == "set"
    i = S.describe({"PK": None, "KEK": esl(*OLD_KEK), "db": esl(*OLD_DB)}, "off", setup_mode=True)
    assert i.text.endswith("(setup mode: no Platform Key)") and ids(i)[0] == "NO-KEYS" and "has no Platform Key" in i.notes[0].text
    assert "UEFI-CA-2023" in ids(i) and "SECURE-BOOT-OFF" not in ids(i)


def test_reading_setup_mode_and_an_empty_efivarfs_on_linux(tmp_path):
    i = S.read_linux("none", efivars(tmp_path, SecureBoot=b"\x01", SetupMode=b"\x01"))
    assert i.keys == "none"
    (tmp_path / "e2").mkdir()
    assert S.read_linux("none", str(tmp_path / "e2")).error.endswith("efivarfs is empty or not mounted")


def test_a_variable_file_of_only_its_attributes_is_empty(tmp_path):
    path = tmp_path / "v"
    path.write_bytes(b"\x07\x00\x00\x00")
    assert S.read_variable(str(path)) is None


def test_a_certificate_twice_is_named_once_and_not_counted_as_another_entry():
    i = S.describe({"PK": esl(OEM_CERT), "KEK": esl(*ALL_KEK, "kek-2023"), "db": esl(*ALL_DB, "uefi-2023")}, "on")
    assert i.kek == list(ALL_KEK) and i.kek_other == 0 and i.db == list(ALL_DB) and i.db_other == 0


def test_the_dashboard_shortens_and_refuses_odd_fields():
    from tgos.dashboard.model import build_secure_boot_certs
    long = build_secure_boot_certs({"secure_boot_certs": {"read": True, "text": "t" * 5000, "db_error": "e" * 5000}})
    assert len(long.text) <= 300 and all(len(line) <= 310 for line in long.lines)
    assert build_secure_boot_certs({"secure_boot_certs": {"read": True, "db": ["uefi-2023"], "db_other": -3}}).lines[1] == \
        "db: Microsoft UEFI CA 2023"
    assert not build_secure_boot_certs({"secure_boot_certs": {"read": 1, "text": "x"}}).read


def test_the_windows_closing_sentence_is_only_for_the_two_warnings():
    from test_check_windows_pc import pc as check
    for note in ({"id": "THIRD-PARTY-CA", "level": "warn"}, {"id": "WINDOWS-CA-2023", "level": "info"}, {"id": "UEFI-CA-2023", "level": "info"}):
        assert check.closing({"sb_certs": {"notes": [note]}}) == []
    warn = {"sb_certs": {"notes": [{"id": "KEK-2023", "level": "warn"}]}}
    assert "keep Windows up to date" in check.closing(warn)[0]
    assert "Restart, not Shut down" in check.closing(warn | {"sb_update": {"status": "Updated"}})[0]


def test_the_windows_precheck_ignores_a_list_whose_entry_does_not_match_its_digest():
    import dataclasses
    from test_check_windows_pc import events, facts, pc as check
    evs = []
    for e in events():
        if e.pcr == 7 and e.type == tcg.EV_EFI_VARIABLE_DRIVER_CONFIG and "db".encode("utf-16-le") == e.data[32:36] and \
                struct.unpack_from("<Q", e.data, 16)[0] == 2:
            e = dataclasses.replace(e, data=e.data[:-16] + bytes(16))          # the text changed, the digest not
        evs.append(e)
    lines = [t for k, w, t in check.assess(facts(evs)) if w == "Secure Boot certificates"]
    assert lines[2] == "db: not read: not in the measurement log of this start"


def test_the_windows_precheck_with_secure_boot_off_and_old_lists():
    from test_check_windows_pc import pc as check
    f = _with_lists(esl(*OLD_KEK), esl(*OLD_DB), secure_boot=b"\x00")
    lines = [t for k, w, t in check.assess(f) if w == "Secure Boot certificates"]
    assert lines[0].startswith("the firmware lacks 4 of Microsoft's 2023 certificates") and "(Secure Boot is off)" in lines[0]
    assert any(t.startswith("Secure Boot is off, so the firmware does not check") for t in lines)


def test_the_restart_hint_only_when_windows_says_updated_but_the_log_lacks_them():
    from test_check_windows_pc import pc as check
    for status, hint in (("Updated", True), ("InProgress", False), ("NotStarted", False)):
        f = _with_lists(esl(*OLD_KEK), esl(*OLD_DB))
        f["sb_update"] = {"status": status, "error": 0}
        last = [t for k, w, t in check.assess(f) if w == "Secure Boot certificates"][-1]
        assert ("restart (Restart, not Shut down)" in last) is hint
        assert ("Restart, not Shut down" in check.closing(f)[0]) is hint
