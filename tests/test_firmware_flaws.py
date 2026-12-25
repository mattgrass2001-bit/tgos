"""Known firmware flaws that `tgos status`, the dashboard and the Windows pre-check name (D-048): the pre-boot DMA flaw of boards
(src/tgos/status/boardinfo.py), ROCA in an Infineon TPM's endorsement certificate (src/tgos/status/ekroca.py), TPM-Fail in ST's TPM
firmware and faulTPM on AMD fTPMs (src/tgos/status/tpminfo.py).

No real TPM, board or Windows is used: the TPM is a fake that answers the commands as the TPM 2.0 Library (Part 3) says, and the board is
a set of files like /sys/class/dmi/id.
"""
from __future__ import annotations

import datetime as dt
import json
import os
import random
import re
import struct
import types
from pathlib import Path

import pytest

from tgos.status import boardinfo as B
from tgos.status import ekroca as R
from tgos.status import tpminfo as T


@pytest.fixture(autouse=True)
def _never_this_computers_processor(monkeypatch):
    """No test reads the real /proc/cpuinfo: read_linux() without `cpu` reads it, and on GitHub's AMD EPYC runners (Zen 2 or
    3) an AMD fTPM then got the faulTPM note. A path given to read_cpu() is still read."""
    real = T.read_cpu
    monkeypatch.setattr(T, "read_cpu", lambda path=None: None if path is None else real(path))

ROOT = Path(__file__).resolve().parents[1]


# =============================================================================================================================================
# a fake TPM: GetCapability, NV_ReadPublic and NV_Read
# =============================================================================================================================================
def props(maker: bytes, v1: int, v2: int, vendor: bytes = b"") -> dict[int, int]:
    vendor = vendor.ljust(16, b"\0")
    out = {0x105: int.from_bytes(maker.ljust(4, b"\0"), "big"), 0x10A: 0, 0x10B: v1, 0x10C: v2, 0x12C: 768}
    for i, p in enumerate(T.PT_VENDOR_STRINGS):
        out[p] = int.from_bytes(vendor[4 * i:4 * i + 4], "big")
    return out


# TPMA_NV (TPM 2.0 Library, Part 2, 13.4) as literals, so that a wrong constant in ekroca.py cannot hide behind the fake TPM (tester,
# finding 9): PPWRITE 0, OWNERWRITE 1, PPREAD 16, OWNERREAD 17, AUTHREAD 18, NO_DA 25, READLOCKED 28, WRITTEN 29; TPM_NT bits 4 to 7.
PPWRITE, OWNERWRITE, PPREAD, OWNERREAD, AUTHREAD, NO_DA, READLOCKED, WRITTEN = (1 << 0, 1 << 1, 1 << 16, 1 << 17, 1 << 18, 1 << 25,
                                                                               1 << 28, 1 << 29)
AUTHREAD_NO_DA = PPWRITE | PPREAD | OWNERREAD | AUTHREAD | NO_DA | WRITTEN       # an EK certificate index as the EK Credential Profile has it


class FakeTpm:
    def __init__(self, table: dict[int, int], nv: dict[int, bytes] | None = None, attrs: int = AUTHREAD_NO_DA, read_rc: int = 0):
        self.table, self.nv, self.attrs, self.read_rc, self.commands = table, nv or {}, attrs, read_rc, []

    @staticmethod
    def answer(tag: int, body: bytes, rc: int = 0) -> bytes:
        return struct.pack(">HII", tag, 10 + len(body), rc) + body

    def __call__(self, cmd: bytes) -> bytes:
        self.commands.append(cmd)
        tag, size, cc = struct.unpack_from(">HII", cmd)
        assert size == len(cmd)
        if cc == 0x17A:
            cap, first, count = struct.unpack_from(">III", cmd, 10)
            assert (tag, cap) == (0x8001, 6)
            got = [p for p in sorted(self.table) if first <= p < first + count][:8]
            body = struct.pack(">BII", 0, 6, len(got)) + b"".join(struct.pack(">II", p, self.table[p]) for p in got)
            return self.answer(0x8001, body)
        if cc == 0x169:
            assert tag == 0x8001 and size == 14
            (index,) = struct.unpack_from(">I", cmd, 10)
            if index not in self.nv:
                return self.answer(0x8001, b"", 0x18B)
            pub = struct.pack(">IHIHH", index, 0x000B, self.attrs, 0, len(self.nv[index]))
            return self.answer(0x8001, struct.pack(">H", len(pub)) + pub + struct.pack(">H", 34) + b"\0" * 34)
        if cc == 0x14E:
            assert tag == 0x8002
            auth_handle, index, auth_size = struct.unpack_from(">III", cmd, 10)
            assert auth_handle == index and auth_size == 9
            assert cmd[22:31] == bytes.fromhex("40000009" "0000" "01" "0000")        # TPM_RS_PW, no nonce, continueSession, empty password
            n, offset = struct.unpack_from(">HH", cmd, 31)
            assert len(cmd) == 35
            if self.read_rc:
                return self.answer(0x8002, b"", self.read_rc)
            data = self.nv[index][offset:offset + n]
            return self.answer(0x8002, struct.pack(">IH", 2 + len(data), len(data)) + data + bytes.fromhex("0000" "01" "0000"))
        raise AssertionError(f"unexpected command 0x{cc:x}")

    def codes(self) -> list[int]:
        return [struct.unpack_from(">I", c, 6)[0] for c in self.commands]


# =============================================================================================================================================
# ROCA
# =============================================================================================================================================
# The constants of the authors' detector (github.com/crocs-muni/roca, roca/detect.py, RocaFingerprinter.prints; MIT licence).
DETECTOR_PRINTS = [
    6, 30, 126, 1026, 5658, 107286, 199410, 8388606, 536870910, 2147483646, 67109890, 2199023255550, 8796093022206, 140737488355326,
    5310023542746834, 576460752303423486, 1455791217086302986, 147573952589676412926, 20052041432995567486, 6041388139249378920330,
    207530445072488465666, 9671406556917033397649406, 618970019642690137449562110, 79228162521181866724264247298,
    2535301200456458802993406410750, 1760368345969468176824550810518, 50079290986288516948354744811034,
    473022961816146413042658758988474, 10384593717069655257060992658440190, 144390480366845522447407333004847678774,
    2722258935367507707706996859454145691646, 174224571863520493293247799005065324265470, 696898287454081973172991196020261297061886,
    713623846352979940529142984724747568191373310, 1800793591454480341970779146165214289059119882,
    126304807362733370595828809000324029340048915994, 11692013098647223345629478661730264157247460343806,
    187072209578355573530071658587684226515959365500926]


def roca_modulus(bits: int = 2048, seed: int = 1) -> int:
    """A modulus of ROCA's form: both factors are k*M + (65537^a mod M), M the product of the primes 3 to 167 (Nemec et al. 2017). The
    factors need not be prime for the fingerprint, which looks only at the residues."""
    rng, m = random.Random(seed), 1
    for p in R.PRIMES:
        m *= p
    def factor() -> int:
        k = rng.getrandbits(bits // 2 - m.bit_length())
        f = k * m + pow(65537, rng.randrange(1, 10 ** 6), m)
        return f if f % 2 else f + m                    # m is odd: adding it makes f odd and keeps the residues
    return factor() * factor()


def test_the_subgroups_are_the_detectors_constants():
    assert list(R.MASKS) == DETECTOR_PRINTS and len(R.PRIMES) == 38


def test_a_modulus_of_rocas_form_has_the_fingerprint_and_others_do_not():
    assert all(R.fingerprint(roca_modulus(seed=s)) for s in range(20))
    rng = random.Random(7)
    assert not any(R.fingerprint(rng.getrandbits(2048) | 1 | (1 << 2047)) for _ in range(3000))
    from cryptography.hazmat.primitives.asymmetric import rsa
    assert not R.fingerprint(rsa.generate_private_key(public_exponent=65537, key_size=2048).public_key().public_numbers().n)
    assert not R.fingerprint(0) and not R.fingerprint(1)
    n = roca_modulus()
    assert not R.fingerprint(n + 2)                     # one residue off: no longer the fingerprint (mutation guard)


def certificate(n: int | None = None, ecc: bool = False) -> bytes:
    """An endorsement certificate whose subject key has the modulus n (any n: the issuer signs it), or an ECC key."""
    from cryptography import x509
    from cryptography.hazmat.primitives import hashes, serialization
    from cryptography.hazmat.primitives.asymmetric import ec, rsa
    from cryptography.x509.oid import NameOID
    issuer_key = ec.generate_private_key(ec.SECP256R1())
    if ecc:
        subject = ec.generate_private_key(ec.SECP256R1()).public_key()
    else:
        subject = rsa.RSAPublicNumbers(65537, n).public_key() if n else rsa.generate_private_key(public_exponent=65537,
                                                                                                    key_size=2048).public_key()
    name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "test EK CA")])
    cert = (x509.CertificateBuilder().subject_name(x509.Name([])).issuer_name(name).public_key(subject)
            .serial_number(12345).not_valid_before(dt.datetime(2015, 1, 1)).not_valid_after(dt.datetime(2035, 1, 1))
            .add_extension(x509.SubjectAlternativeName([x509.DirectoryName(name)]), critical=True)
            .sign(issuer_key, hashes.SHA256()))
    return cert.public_bytes(serialization.Encoding.DER)


def test_the_modulus_is_read_from_the_certificate():
    n = roca_modulus()
    der = certificate(n)
    assert R.rsa_modulus(der) == n and R.rsa_modulus(der + b"\xff" * 300) == n          # NV padding after the certificate
    assert R.rsa_modulus(certificate(ecc=True)) is None
    for bad in (b"", b"\x30", der[:40], b"\x04\x03abc", der[:-1]):
        with pytest.raises(T.TpmInfoError):
            R.rsa_modulus(bad)


def ifx(cert: bytes | None, **kw) -> tuple[T.TpmInfo, FakeTpm]:
    tpm = FakeTpm(props(b"IFX", (7 << 16) | 85, 0x00020800, b"SLB9670"), {R.EK_CERT_INDEX: cert} if cert is not None else {}, **kw)
    return T.read_linux("none", send=tpm, cpu=("GenuineIntel", 6, 0)), tpm


def test_an_infineon_tpm_whose_certificate_has_the_fingerprint_gets_a_warning():
    der = certificate(roca_modulus())
    i, tpm = ifx(der)
    (n,) = i.notes
    assert (n.id, n.level, i.status) == ("ROCA", "warn", "warn")
    assert "CVE-2017-15361" in n.text and R.CVE in n.sources
    assert "TGOS will go on showing this warning" in n.text and "firmware update or a replacement" not in n.text   # tester, finding 6
    assert tpm.codes() == [0x17A, 0x169, 0x17A] + [0x14E] * -(-len(der) // 768)       # read in parts of TPM_PT_NV_BUFFER_MAX
    assert str(roca_modulus())[:20] not in json.dumps(i.to_dict()) and der.hex()[:40] not in json.dumps(i.to_dict())


def test_an_infineon_tpm_with_a_good_key_gets_an_information_note():
    i, _ = ifx(certificate())
    (n,) = i.notes
    assert (n.id, n.level, i.status) == ("ROCA", "info", "info") and "does not have the ROCA weakness" in n.text


@pytest.mark.parametrize("attrs, why", [
    (AUTHREAD_NO_DA & ~NO_DA, "outside the lockout counter"),          # a refused read could count towards a lockout
    (AUTHREAD_NO_DA & ~AUTHREAD, "outside the lockout counter"),       # only the owner could read it
    (AUTHREAD_NO_DA | READLOCKED, "locked for reading"),
    (AUTHREAD_NO_DA & ~WRITTEN, "never written"),
    (AUTHREAD_NO_DA | (1 << 4), "not an ordinary index"), (AUTHREAD_NO_DA | (8 << 4), "not an ordinary index"),
])
def test_the_certificate_is_read_only_when_a_refusal_cannot_count_towards_a_lockout(attrs, why):
    i, tpm = ifx(certificate(), attrs=attrs)
    (n,) = i.notes
    assert (n.id, n.level) == ("ROCA", "info") and n.text.startswith("Not tested") and why in n.text
    assert 0x14E not in tpm.codes()                                               # no NV_Read was sent


def test_without_a_certificate_or_with_an_error_the_note_says_not_tested():
    i, tpm = ifx(None)
    assert i.notes[0].text.startswith("Not tested") and "stores no RSA endorsement certificate" in i.notes[0].text
    assert tpm.codes() == [0x17A, 0x169]
    i, _ = ifx(certificate(), read_rc=0x922)
    assert i.notes[0].level == "info" and "0x922" in i.notes[0].text
    i, _ = ifx(b"\x30\x82\x00\x10" + b"\0" * 16)
    assert i.notes[0].level == "info" and "could not be read" in i.notes[0].text
    i, _ = ifx(certificate(ecc=True))
    assert "not an RSA key" in i.notes[0].text


def test_only_a_separate_infineon_chip_is_tested():
    for maker, vendor in ((b"AMD", b""), (b"INTC", b""), (b"NTC", b""), (b"STM", b"")):
        tpm = FakeTpm(props(maker, 1 << 16, 0, vendor), {R.EK_CERT_INDEX: certificate(roca_modulus())})
        i = T.read_linux("none", send=tpm, cpu=("GenuineIntel", 6, 0))
        assert "ROCA" not in [n.id for n in i.notes] and tpm.codes() == [0x17A]
    tpm = FakeTpm(props(b"IFX", 7 << 16, 0), {R.EK_CERT_INDEX: certificate(roca_modulus())})
    assert T.read_linux("qemu", send=tpm, cpu=None).kind == "virtual" and tpm.codes() == [0x17A]


def test_a_tpm_that_answers_nv_read_public_oddly_is_not_trusted():
    for answer in (b"", struct.pack(">HII", 0x8001, 12, 0) + b"\0\0", struct.pack(">HII", 0x8001, 40, 0) + b"\0" * 30):
        assert "could not be read" in R.note(lambda cmd, a=answer: a).text
    with pytest.raises(T.TpmInfoError):
        R.nv_public(lambda cmd: FakeTpm.answer(0x8001, struct.pack(">H", 16) + struct.pack(">IHIHH", 0x01C00003, 11, 0, 0, 5) + b"\0\0"))


def test_nv_buffer_max_falls_back_to_512():
    assert R.nv_buffer_max(FakeTpm({0x12C: 1024})) == 1024 and R.nv_buffer_max(FakeTpm({0x12C: 4096})) == 4096
    assert R.nv_buffer_max(FakeTpm({})) == 512 and R.nv_buffer_max(FakeTpm({0x12C: 3})) == 512
    assert R.nv_buffer_max(FakeTpm({0x12C: 4097})) == 512 and R.nv_buffer_max(lambda cmd: b"") == 512


def test_the_lockout_guard_constants_are_the_specifications():
    assert (R.TPMA_NV_AUTHREAD, R.TPMA_NV_NO_DA, R.TPMA_NV_READLOCKED, R.TPMA_NV_WRITTEN) == (0x00040000, 0x02000000, 0x10000000,
                                                                                               0x20000000)
    assert (R.EK_CERT_INDEX, R.TPM_RS_PW, R.TPM_CC_NV_READ_PUBLIC, R.TPM_CC_NV_READ, R.PT_NV_BUFFER_MAX) == (0x01C00002, 0x40000009,
                                                                                                           0x169, 0x14E, 0x12C)


class OddTpm(FakeTpm):
    """A fake TPM whose answer to one command is replaced."""

    def __init__(self, cert: bytes, cc: int, answer, **kw):
        super().__init__(props(b"IFX", 7 << 16, 0), {R.EK_CERT_INDEX: cert}, **kw)
        self.cc, self.odd = cc, answer

    def __call__(self, cmd: bytes) -> bytes:
        good = super().__call__(cmd)
        return self.odd(good) if struct.unpack_from(">I", cmd, 6)[0] == self.cc else good


@pytest.mark.parametrize("cc, odd, words", [
    (0x169, lambda g: FakeTpm.answer(0x8001, b"", 0x08B), "stores no RSA endorsement certificate"),       # TPM_RC_HANDLE without number
    (0x169, lambda g: FakeTpm.answer(0x8001, b"", 0x101), "0x101"),                                       # TPM_RC_FAILURE: not "no certificate"
    (0x169, lambda g: FakeTpm.answer(0x8001, b"", 0x28B), "0x28b"),                                       # TPM_RC_HANDLE for handle 2
    (0x169, lambda g: struct.pack(">HII", 0x8002, len(g), 0) + g[10:], "unexpected tag"),
    (0x14E, lambda g: struct.pack(">HII", 0x8001, len(g), 0) + g[10:], "unexpected tag"),
    (0x14E, lambda g: g[:14] + struct.pack(">H", struct.unpack_from(">H", g, 14)[0] - 1) + g[16:], "does not fit"),   # fewer bytes than asked
    (0x14E, lambda g: g[:10] + struct.pack(">I", 2) + g[14:], "does not fit"),                            # parameterSize too small
    (0x14E, lambda g: g[:10] + struct.pack(">I", 60000) + g[14:], "does not fit"),                        # parameterSize past the end
    (0x14E, lambda g: struct.pack(">HII", 0x8002, 12, 0) + b"\0\0", "too short"),
])
def test_odd_answers_to_the_certificate_read(cc, odd, words):
    tpm = OddTpm(certificate(roca_modulus()), cc, odd)
    i = T.read_linux("none", send=tpm, cpu=("GenuineIntel", 6, 0))
    (n,) = i.notes
    assert (n.id, n.level) == ("ROCA", "info") and n.text.startswith("Not tested") and words in n.text, n.text


def test_a_certificate_larger_than_4096_bytes_is_not_read():
    i, tpm = ifx(certificate() + b"\0" * 4000)
    assert "holds" in i.notes[0].text and 0x14E not in tpm.codes()


def test_any_exception_on_the_way_gives_not_tested():
    def boom(cmd: bytes) -> bytes:
        if struct.unpack_from(">I", cmd, 6)[0] == 0x14E:
            raise ValueError("odd driver")
        return FakeTpm(props(b"IFX", 7 << 16, 0), {R.EK_CERT_INDEX: certificate()})(cmd)
    n = R.note(boom)
    assert (n.level, n.id) == ("info", "ROCA") and "ValueError: odd driver" in n.text


# =============================================================================================================================================
# TPM-Fail (ST) and faulTPM (AMD)
# =============================================================================================================================================
def ids(i: T.TpmInfo) -> list[str]:
    return [n.id for n in i.notes]


ST_PAGE = {   # ST's table, as https://www.st.com/content/st_com/en/campaigns/tpm-update.html gives it (affected -> fixed)
    "ST33TPHF2ESPI": {"71.0": "71.16", "71.4": "71.16", "71.12": "71.16", "73.0": "73.20", "73.4": "73.20", "73.8": "73.64"},
    "ST33TPHF2EI2C": {"73.5": "73.21", "73.9": "73.65"},
    "ST33TPHF20SPI": {"74.0": "74.20", "74.4": "74.20", "74.8": "74.64", "74.16": "74.64"},
    "ST33TPHF20I2C": {"74.5": "74.21", "74.9": "74.65"},
}


def st(a: int, b: int, maker: bytes = b"STM") -> T.TpmInfo:
    return T.read_linux("none", send=FakeTpm(props(maker, (a << 16) | b, (17568 << 16) | 4452)), cpu=("GenuineIntel", 6, 0))


def test_st_firmware_on_sts_list_gets_a_warning_with_the_fixed_version():
    listed = {k: v for table in ST_PAGE.values() for k, v in table.items()}
    assert {f"{a}.{b}": v for (a, b), v in T.ST_TPM_FAIL.items()} == listed
    for version, fixed in listed.items():
        a, b = map(int, version.split("."))
        i = st(a, b)
        (n,) = i.notes
        assert (n.id, n.level) == ("ST-TPM-FAIL", "warn") and f"{version} as needing its update to {fixed}" in n.text
        assert "CVE-2019-16863" in n.text and T.ST_UPDATE in n.sources
        assert i.firmware == f"{a}.{b}.17568.4452"


@pytest.mark.parametrize("a, b", [(73, 20), (73, 64), (71, 16), (74, 65), (73, 1), (75, 0), (73, 40)])
def test_fixed_or_unlisted_st_firmware_gets_no_note(a, b):
    assert ids(st(a, b)) == []


def test_the_st_list_is_only_for_st():
    assert ids(st(73, 4, b"IFX")) == ["ROCA"] and ids(st(73, 4, b"NTC")) == [] and ids(st(73, 4, b"INTC")) == []


# The kernel's ranges (arch/x86/kernel/cpu/amd.c, bsp_init_amd, v6.12), and the processors of faulTPM's Table 2.
@pytest.mark.parametrize("family, model, gen", [
    (0x17, 0x01, 1), (0x17, 0x08, 1), (0x17, 0x18, 1), (0x17, 0x2F, 1), (0x17, 0x50, 1), (0x17, 0x5F, 1),
    (0x17, 0x30, 2), (0x17, 0x4F, 2), (0x17, 0x60, 2), (0x17, 0x71, 2), (0x17, 0x7F, 2), (0x17, 0x90, 2), (0x17, 0x91, 2), (0x17, 0xA0, 2),
    (0x17, 0x92, None), (0x17, 0x80, None), (0x17, 0xB0, None),
    (0x19, 0x00, 3), (0x19, 0x21, 3), (0x19, 0x44, 3), (0x19, 0x50, 3), (0x19, 0x5F, 3),
    (0x19, 0x10, 4), (0x19, 0x61, 4), (0x19, 0x74, 4), (0x19, 0xAF, 4), (0x19, 0xB0, None),
    (0x1A, 0x00, 5), (0x1A, 0x44, 5), (0x1A, 0x30, None), (0x15, 0x30, None), (6, 0xAD, None),
    (0x17, 0xAF, 2), (0x19, 0x0F, 3), (0x19, 0x1F, 4), (0x19, 0x20, 3), (0x19, 0x60, 4), (0x1A, 0x2F, 5), (0x1A, 0x3F, None),
    (0x1A, 0x40, 5), (0x1A, 0x4F, 5), (0x1A, 0x50, None), (0x1A, 0x60, 5), (0x1A, 0x7F, 5), (0x1A, 0x80, None)])
def test_the_zen_generation_follows_the_kernel(family, model, gen):
    assert T.zen(family, model) == gen


def amd(cpu, virt="none") -> T.TpmInfo:
    return T.read_linux(virt, send=FakeTpm(props(b"AMD", 0x00060000, 0x00250006)), cpu=cpu)


@pytest.mark.parametrize("cpu, which", [(("AuthenticAMD", 23, 113), "Zen 2"),     # Ryzen 5 3600, faulTPM Table 2
                                         (("AuthenticAMD", 25, 33), "Zen 3"),      # Ryzen 5 5600X
                                         (("AuthenticAMD", 25, 80), "Zen 3"),      # Ryzen 5 5600H
                                         (("AuthenticAMD", 23, 8), "Zen 1 or Zen+"),
                                         (("AuthenticAMD", 23, 144), "Zen 2")])    # Steam Deck (Van Gogh)
def test_an_amd_ftpm_of_zen_1_to_3_gets_the_faultpm_note(cpu, which):
    i = amd(cpu)
    (n,) = i.notes
    assert (n.id, n.level, i.status) == ("FAULTPM", "info", "info") and f"This processor is a {which} " in n.text
    assert "No firmware update fixes it" in n.text and T.FAULTPM in n.sources


@pytest.mark.parametrize("cpu", [("AuthenticAMD", 25, 97), ("AuthenticAMD", 26, 68), ("GenuineIntel", 23, 113), None,
                                 ("AuthenticAMD", 21, 48)])
def test_no_faultpm_note_for_zen_4_and_5_or_an_unknown_processor(cpu, monkeypatch):
    monkeypatch.setattr(T, "read_cpu", lambda *a, **k: None)   # cpu=None reads /proc/cpuinfo: GitHub's AMD EPYC runners are Zen 2 or 3
    i = amd(cpu)
    assert i.read and not i.error and ids(i) == []                                # tester, finding 10: not an error that hides a note


def test_no_faultpm_note_in_a_vm_or_for_another_tpm():
    assert ids(amd(("AuthenticAMD", 23, 113), virt="kvm")) == ["VIRTUAL"]
    i = T.read_linux("none", send=FakeTpm(props(b"MSFT", 1, 2, b"Pluton.TPM.A")), cpu=("AuthenticAMD", 25, 80))
    assert ids(i) == ["PLUTON"]


def test_the_processor_is_read_from_cpuinfo(tmp_path):
    f = tmp_path / "cpuinfo"
    f.write_text("processor\t: 0\nvendor_id\t: AuthenticAMD\ncpu family\t: 25\nmodel\t\t: 33\nmodel name\t: AMD Ryzen 5 5600X\n\n"
                 "processor\t: 1\nvendor_id\t: GenuineIntel\ncpu family\t: 6\nmodel\t\t: 1\n")
    assert T.read_cpu(str(f)) == ("AuthenticAMD", 25, 33)
    f.write_text("processor\t: 0\nvendor_id\t: AuthenticAMD\n")
    assert T.read_cpu(str(f)) is None and T.read_cpu(str(tmp_path / "missing")) is None


def test_the_faultpm_note_says_no_more_than_the_paper():
    text = T.faultpm_note(2).text
    assert "two to three hours" in text and "less than 200 USD" in text and "in hand" in text
    assert "complete internal state" in text and "TGOS concludes, which the paper does not test" in text   # tester, finding 3
    for word in ("remote", "any PC", "guarantee", "banned"):
        assert word not in text


# =============================================================================================================================================
# the board and the pre-boot DMA flaw
# =============================================================================================================================================
def board(vendor: str, name: str, date: str = "06/12/2024", version: str = "1801", pci=(), acpi=None, virt="none") -> B.BoardInfo:
    return B.describe({"board_vendor": vendor, "board_name": name, "bios_version": version, "bios_date": date}, list(pci),
                      acpi if acpi is not None else {"DMAR": None, "IVRS": None}, virt)


ASUS, GIGABYTE, MSI, ASROCK = "ASUSTeK COMPUTER INC.", "Gigabyte Technology Co., Ltd.", "Micro-Star International Co., Ltd.", "ASRock"


def test_the_pci_ids_are_those_of_pci_ids():
    lines = (ROOT / "evidence/firmware-flaws/pci-ids-extract.txt").read_text().splitlines()
    names = {int(m[1], 16): m[2] for m in (re.match(r"\t([0-9a-f]{4})  (\S+) ", ln) for ln in lines) if m}
    assert {k: names[k] for k in B.PCH} == B.PCH
    assert set(names) - set(B.PCH) == {0x7A8A}                                     # W790's line, not used (see the module)
    assert set(B.PCH.values()) == {c for series in B.INTEL.values() for c in series}


@pytest.mark.parametrize("name, chipset", [
    ("ROG STRIX Z790-E GAMING WIFI", "Z790"), ("PRIME B760M-A WIFI D4", "B760"), ("TUF GAMING B650-PLUS WIFI", "B650"),
    ("ROG STRIX B650E-F GAMING WIFI", "B650E"), ("ROG CROSSHAIR X670E HERO", "X670E"), ("X870E AORUS MASTER", "X870E"),
    ("B650 AORUS ELITE AX", "B650"), ("A620M GAMING X", "A620"), ("A620A-ITX", "A620A"), ("TRX50 AERO D", "TRX50"),
    ("MAG Z790 TOMAHAWK WIFI (MS-7D91)", "Z790"), ("MAG B660M MORTAR WIFI DDR4 (MS-7D42)", "B660"), ("Z690 Taichi", "Z690"),
    ("B860M Pro RS", "B860"), ("Pro WS W790-ACE", "W790"), ("Z790I EDGE WIFI", "Z790"), ("PRO Z690-A DDR4(MS-7D25)", "Z690"),
    ("ROG MAXIMUS XIII HERO", ""), ("MS-7C02", ""), ("To be filled by O.E.M.", ""), ("B550 AORUS ELITE", "B550"),
    ("Z790 and B760 combo", ""), ("X99-A", ""), ("TRX40 DESIGNARE", ""),
    ("Pro WS W790E-SAGE SE", "W790"), ("B450A PRO MAX", "B450"), ("MAG X670E TOMAHAWK WIFI (MS-7E12)", "X670E"),   # tester, finding 2
    ("AZ790 X", ""), ("Z7900", ""), ("1Z790", ""), ("z790 lower case", "Z790"), ("H610E-IM", "H610")])
def test_the_chipset_in_a_boards_name(name, chipset):
    assert B.chipset_from_name(name) == chipset


def test_an_old_bios_on_a_listed_board_gets_a_warning():
    i = board(ASUS, "ROG STRIX Z790-E GAMING WIFI", "06/12/2024")
    (n,) = i.notes
    assert (n.id, n.level, i.status) == ("PREBOOT-DMA", "warn", "warn")
    assert "ASUS lists boards with the Z790 chipset" in n.text and "CVE-2025-11901" in n.text
    assert "from 2024-06-12, before the flaw was found in 2025, so it cannot have the fix" in n.text
    assert "VAN:Restriction" in n.text and B.CERT in n.sources and B.RIOT in n.sources
    assert i.text == "ASUSTeK COMPUTER INC. ROG STRIX Z790-E GAMING WIFI, chipset Z790, BIOS 1801 from 2024-06-12"


@pytest.mark.parametrize("date, level", [("12/31/2024", "warn"), ("01/01/2025", "info"), ("12/17/2025", "info"), ("03/02/2026", "info"),
                                         ("", "info"), ("2024-01-01", "info"), ("13/01/2024", "info"), ("06/12/99", "warn"),
                                         ("06/12/19", "info")])   # SMBIOS: two-digit years are 19yy; 1919 is no date
def test_only_a_bios_from_before_2025_is_known_to_lack_the_fix(date, level):
    (n,) = board(GIGABYTE, "B650 AORUS ELITE AX", date).notes
    assert n.level == level
    if level == "info":
        assert "name no BIOS versions, so TGOS cannot tell" in n.text and "no newer BIOS" in n.text


@pytest.mark.parametrize("vendor, chipset, listed", [
    (ASUS, "Z490", True), (ASUS, "H470", False), (ASUS, "W790", True), (ASUS, "H610", False), (ASUS, "Z890", False),
    (GIGABYTE, "Z890", True), (GIGABYTE, "H610", True), (GIGABYTE, "Z590", False), (GIGABYTE, "B840", True), (GIGABYTE, "X670E", True),
    (GIGABYTE, "B550", False), (GIGABYTE, "A620A", True), (GIGABYTE, "X570", False),
    (MSI, "H610", True), (MSI, "H770", True), (MSI, "Z590", False), (MSI, "Z890", False), (MSI, "B650", False), (MSI, "W790", False),
    (ASROCK, "H510", True), (ASROCK, "W880", True), (ASROCK, "Z490", False), (ASROCK, "B650", False),
    ("ASRockRack", "Z790", True), ("ASRockRack", "W680", True), ("ASRockRack", "Z490", False),           # tester, finding 7
    ("Dell Inc.", "Z790", False), ("LENOVO", "B760", False)])
def test_the_makers_lists(vendor, chipset, listed):
    notes = board(vendor, f"{chipset} BOARD", "01/01/2023").notes
    assert [n.id for n in notes] == (["PREBOOT-DMA"] if listed else [])


def test_each_makers_whole_list_is_the_sources():
    """Tester, finding 9: the lists, as CERT VU#382314 (ASUS), GIGABYTE's advisory 2338, TWCERT (MSI), ASRock's and ASRock Rack's
    security pages give them."""
    def chips(adv):
        return sorted(B.ADVISORIES[adv].chipsets)
    assert chips("asus") == sorted("Z490 W480 B460 H410 Z590 B560 H510 Z690 B660 W680 Z790 B760 W790".split())
    assert chips("gigabyte") == sorted(("Z890 W880 Q870 B860 H810 Z790 B760 Z690 Q670 B660 H610 W790 X870E X870 B850 B840 X670 B650 A620 "
                                        "A620A TRX50 X670E B650E").split())
    assert chips("msi") == sorted("H610 B660 H670 Q670 Z690 W680 B760 H770 Z790".split())
    i500, rest = "H510 B560 H570 Q570 Z590 W580".split(), "H610 B660 H670 Q670 Z690 W680 B760 H770 Z790 H810 B860 Q870 Z890 W880".split()
    assert chips("asrock") == chips("asrockrack") == sorted(i500 + rest)
    assert B.ADVISORIES["asrock"].pending == B.ADVISORIES["asrockrack"].pending == frozenset(i500)
    assert B.ADVISORIES["gigabyte"].pending == {"TRX50"} and dict(B.ADVISORIES["gigabyte"].counted) == {"X670E": "X670", "B650E": "B650"}
    assert {a.cve for a in B.ADVISORIES.values()} == {"CVE-2025-11901", "CVE-2025-14302", "CVE-2025-14303", "CVE-2025-14304"}


def test_what_the_maker_asks_to_set_is_named_in_both_notes():
    for date in ("01/01/2024", "01/01/2026"):
        assert '"IOMMU DMA Protection" to "Enable with Full Protection"' in board(ASUS, "PRIME Z790-P", date).notes[0].text
        assert '"Pre-boot DMA Protection" option' in board(ASROCK, "Z790 Taichi", date).notes[0].text
        assert "pre-boot DMA protection if firmware setup has such a setting" in board(MSI, "PRO Z790-P", date).notes[0].text
    assert "The advisories that TGOS uses name no BIOS versions" in board(ASUS, "PRIME Z790-P", "01/01/2026").notes[0].text


def test_gigabytes_x670e_is_counted_by_tgos_not_named_by_gigabyte():
    text = board(GIGABYTE, "X670E AORUS MASTER", "01/01/2024").notes[0].text
    assert "GIGABYTE lists its X670 boards (TGOS counts X670E boards among them; GIGABYTE does not name X670E)" in text
    assert "lists boards with the X870E chipset" in board(GIGABYTE, "X870E AORUS MASTER", "01/01/2024").notes[0].text


def test_updates_that_were_not_out_yet_are_named():
    assert "update for H510 boards was not out yet" in board(ASROCK, "H510M-HDV", "01/01/2025").notes[0].text
    assert "update for TRX50 boards was not out yet" in board(GIGABYTE, "TRX50 AERO D", "01/01/2025").notes[0].text
    assert "not out yet" not in board(ASROCK, "Z690 Taichi", "01/01/2025").notes[0].text


def test_the_pci_id_of_the_chipset_wins_over_the_name():
    i = board(ASUS, "ROG MAXIMUS XIII HERO", pci=[(0x8086, 0x4385), (0x1022, 0x790E)])
    assert (i.chipset, i.chipset_from) == ("Z590", "PCI id") and i.notes[0].level == "warn"
    i = board(ASUS, "PRIME Z790-P", pci=[(0x8086, 0x7A86)])                     # the name says Z790, the chipset is a B660
    assert (i.chipset, i.chipset_from) == ("B660", "PCI id")
    i = board(ASUS, "PRIME Z790-P", pci=[(0x8086, 0x7A86), (0x8086, 0x4385)])  # two chipsets (Windows remembers old devices): the name
    assert (i.chipset, i.chipset_from) == ("Z790", "board name")
    i = board(ASUS, "PRIME Z790-P", pci=[(0x10DE, 0x7A04)])                     # another vendor's device with the same number
    assert (i.chipset, i.chipset_from) == ("Z790", "board name")


def test_a_listed_maker_without_a_known_chipset_gets_a_hint_and_others_get_nothing():
    (n,) = board(MSI, "MS-7C02").notes
    assert (n.level, n.id) == ("info", "PREBOOT-DMA") and "if this is a desktop board, compare it" in n.text
    assert board("Dell Inc.", "0XYZ12").notes == [] and board("Valve", "Jupiter").notes == []


def test_a_laptop_gets_no_hint():                                                 # tester, finding 8
    def laptop(chassis: str) -> B.BoardInfo:
        return B.describe({"board_vendor": ASUS, "board_name": "GA402RJ", "bios_version": "1", "bios_date": "01/01/2023",
                           "chassis_type": chassis}, [], {}, "none")
    assert laptop("10\n").notes == [] and laptop("31").notes == [] and laptop("9").notes == []
    assert [n.id for n in laptop("3").notes] == ["PREBOOT-DMA"] and [n.id for n in laptop("x").notes] == ["PREBOOT-DMA"]


def test_windows_remembers_old_devices_so_there_the_name_wins():                # tester, finding 1
    def win(name: str, pci) -> B.BoardInfo:
        return B.describe({"board_vendor": ASUS, "board_name": name, "bios_version": "1", "bios_date": "01/01/2024"}, pci, {}, "none",
                          pci_current=False)
    i = win("ROG CROSSHAIR X670E HERO", [(0x8086, 0x4385)])                      # a Windows install moved from a Z590 board
    assert (i.chipset, i.chipset_from, i.notes) == ("X670E", "board name", [])
    i = win("ROG MAXIMUS XIII HERO", [(0x8086, 0x4385)])                         # nothing to disagree with: the id is used
    assert (i.chipset, i.chipset_from) == ("Z590", "PCI id")
    i = win("ROG STRIX Z590-E GAMING", [(0x8086, 0x4385)])
    assert (i.chipset, i.chipset_from) == ("Z590", "PCI id")


def test_a_virtual_machine_gets_no_note_and_a_container_says_so():
    i = board(ASUS, "ROG STRIX Z790-E GAMING WIFI", virt="kvm")
    assert i.notes == [] and "inside a virtual machine: kvm" in i.text
    i = board(ASUS, "ROG STRIX Z790-E GAMING WIFI", virt="docker")
    assert [n.id for n in i.notes] == ["PREBOOT-DMA"] and "(seen from a container: docker)" in i.text


def dmar(flags: int) -> bytes:
    return b"DMAR" + struct.pack("<I", 48) + b"\0" * 28 + bytes([38, flags]) + b"\0" * 10


def ivrs(info: int) -> bytes:
    return b"IVRS" + struct.pack("<I", 48) + b"\0" * 28 + struct.pack("<I", info) + b"\0" * 8


@pytest.mark.parametrize("acpi, state, words", [
    ({"DMAR": dmar(0x05), "IVRS": None}, "on", "ACPI DMAR flag set"), ({"DMAR": dmar(0x03), "IVRS": None}, "off", "DMAR flag not set"),
    ({"DMAR": None, "IVRS": ivrs(0x2)}, "on", "IVRS flag set"), ({"DMAR": None, "IVRS": ivrs(0x1)}, "off", "IVRS flag not set"),
    ({"DMAR": b"DMAR" + b"\0" * 30, "IVRS": None}, "", "malformed"), ({"DMAR": b"XXXX" + b"\0" * 60, "IVRS": None}, "", "malformed"),
    ({"DMAR": "the ACPI tables need root", "IVRS": "the ACPI tables need root"}, "", "need root"),
    ({"DMAR": None, "IVRS": None}, "", "no IOMMU table"), ({}, "", "no IOMMU table")])
def test_the_kernel_dma_protection_flag(acpi, state, words):
    i = board("Dell Inc.", "X", acpi=acpi)
    assert i.dma_protection == state and words in i.dma_protection_text
    assert [n.id for n in i.notes] == (["DMA-PROTECTION"] if state == "off" else [])


def test_the_dma_protection_note_does_not_promise_protection_on_a_flawed_board():
    text = board("Dell Inc.", "X", acpi={"DMAR": dmar(0), "IVRS": None}).notes[0].text
    assert "only after its BIOS update" in text and "adds that protection" not in text


def test_the_flag_never_hides_the_flaw():
    i = board(ASUS, "PRIME Z790-P", acpi={"DMAR": dmar(0x04), "IVRS": None})
    assert i.dma_protection == "on" and [n.level for n in i.notes] == ["warn"]


def test_odd_strings_from_the_firmware_are_cleaned():
    i = B.describe({"board_vendor": "ASUSTeK\x00 COMPUTER INC.\x1b[31m", "board_name": "Z790 " + "X" * 500, "bios_version": None,
                    "bios_date": 5}, None, None, "none")
    assert "\x1b" not in i.text and "\x00" not in i.text and len(i.name) <= 64 and "BIOS of unknown version" in i.text
    assert i.notes and i.notes[0].level == "info"                                    # no date: not known to be old


def sysfs(tmp_path: Path, dmi: dict, bridges=(), tables=None) -> dict:
    d, p, a = tmp_path / "dmi", tmp_path / "pci", tmp_path / "acpi"
    for x in (d, p, a):
        x.mkdir()
    for k, v in dmi.items():
        (d / k).write_text(v + "\n")
    (d / "board_serial").write_text("SERIAL-MUST-NOT-BE-READ\n")
    (d / "product_uuid").write_text("UUID-MUST-NOT-BE-READ\n")
    for i, (cls, ven, dev) in enumerate(bridges):
        dev_dir = p / f"0000:00:{i:02x}.0"
        dev_dir.mkdir()
        (dev_dir / "class").write_text(f"0x{cls:06x}\n")
        (dev_dir / "vendor").write_text(f"0x{ven:04x}\n")
        (dev_dir / "device").write_text(f"0x{dev:04x}\n")
    for sig, data in (tables or {}).items():
        (a / sig).write_bytes(data)
    return {"dmi_root": str(d), "pci_root": str(p), "acpi_root": str(a)}


def test_reading_it_on_linux(tmp_path, monkeypatch):
    roots = sysfs(tmp_path, {"board_vendor": ASUS, "board_name": "ROG MAXIMUS XIII HERO", "bios_version": "1601", "bios_date": "03/04/2021"},
                  [(0x060100, 0x8086, 0x4385), (0x030000, 0x8086, 0x7A04), (0x060400, 0x8086, 0x7A84)], {"DMAR": dmar(0x05)})
    opened = []
    real = B._read
    monkeypatch.setattr(B, "_read", lambda path, limit=256: opened.append(path) or real(path, limit))
    i = B.read_linux("none", **roots)
    assert i.read and i.chipset == "Z590" and i.dma_protection == "on" and i.notes[0].level == "warn"
    assert not any("serial" in p or "uuid" in p for p in opened)                     # nothing that identifies the PC
    lines = B.text_lines(i)
    assert lines[0] == "This PC's board: ASUSTeK COMPUTER INC. ROG MAXIMUS XIII HERO, chipset Z590, BIOS 1601 from 2021-03-04"
    assert lines[1].startswith("  Kernel DMA Protection: the firmware says that it offers it") and lines[2].startswith("  [WARN] ASUS")


def test_reading_it_on_linux_never_raises(tmp_path, monkeypatch):
    assert B.read_linux("none", dmi_root=str(tmp_path / "none")).error.startswith("no board data")
    roots = sysfs(tmp_path, {"board_vendor": ASUS})
    monkeypatch.setattr(B, "describe", lambda *a, **k: 1 / 0)
    i = B.read_linux("none", **roots)
    assert not i.read and "ZeroDivisionError" in i.error and B.text_lines(i)[0].startswith("This PC's board: not read")


def test_a_table_that_needs_root(tmp_path, monkeypatch):
    real_open = open
    def fake_open(path, *a, **k):
        if str(path).endswith("DMAR"):
            raise PermissionError(13, "Permission denied")
        return real_open(path, *a, **k)
    monkeypatch.setattr("builtins.open", fake_open)
    t = B.acpi_tables(str(tmp_path))
    assert t == {"DMAR": "the ACPI tables need root", "IVRS": None}


# =============================================================================================================================================
# tgos status, the dashboard, the Windows pre-check
# =============================================================================================================================================
def test_tgos_status_shows_the_board_and_keeps_its_exit_code(monkeypatch, capsys):
    from tgos import cli
    from tgos.policy.checks import EvalContext
    from tgos.status import collectors
    monkeypatch.setattr(os, "geteuid", lambda: 0)
    monkeypatch.setattr(collectors, "collect_local_measured_boot",
                        lambda *a, **k: types.SimpleNamespace(measured=None, context=EvalContext(mode="local", log_bound=False)))
    monkeypatch.setattr(cli, "_load_last_attestation", lambda: (None, ""))
    monkeypatch.setattr(T, "read_linux", lambda virt: T.TpmInfo(error="no /dev/tpmrm0"))
    monkeypatch.setattr(B, "read_linux", lambda virt: B.BoardInfo(error="no board data"))
    rc_without = cli.main(["status", "--json"])
    assert json.loads(capsys.readouterr().out)["board"]["read"] is False
    monkeypatch.setattr(B, "read_linux", lambda virt: board(ASUS, "PRIME Z790-P", "01/01/2023"))
    assert cli.main(["status", "--json"]) == rc_without                            # the board never changes the exit code
    doc = json.loads(capsys.readouterr().out)
    assert [n["id"] for n in doc["board"]["notes"]] == ["PREBOOT-DMA"] and all(c["id"] != "PREBOOT-DMA" for c in doc["checks"])
    assert cli.main(["status"]) == rc_without
    out = capsys.readouterr().out
    assert "This PC's board: ASUSTeK COMPUTER INC. PRIME Z790-P, chipset Z790, BIOS 1801 from 2023-01-01" in out
    assert "[WARN] ASUS lists boards with the Z790 chipset" in out


def test_the_dashboard_shows_the_board_and_checks_every_field():
    from tgos.dashboard.model import BoardView, Inputs, build_board, build_model
    assert build_board(None) == BoardView() and build_board({"checks": []}).text.startswith("Not reported")
    assert build_board({"board": {"read": False, "error": "x"}}).text == "Not read: x"
    v = build_board({"board": board(ASUS, "PRIME Z790-P", "01/01/2023", acpi={"DMAR": dmar(4), "IVRS": None}).to_dict()})
    assert v.read and v.status == "warn" and v.notes[0]["id"] == "PREBOOT-DMA" and "offers it" in v.dma_protection
    for odd in (5, "https://a.example/", {"a": 1}, ["javascript:alert(1)"]):
        assert build_board({"board": {"read": True, "notes": [{"level": "warn", "text": "t", "sources": odd}]}}).notes[0]["sources"] == []
    assert build_board({"board": {"read": True, "text": 7, "dma_protection_text": ["x"], "notes": "x"}}) == \
        BoardView(True, "info", "a board", "", [])
    import inspect
    m = build_model(Inputs(status={"board": board(GIGABYTE, "B650 AORUS ELITE AX", "01/01/2026").to_dict()}))
    assert m.board.read and m.board.status == "info"
    assert "board" in inspect.signature(type(m)).parameters


def test_the_windows_precheck_names_the_board_and_keeps_its_exit_status(monkeypatch, capsys):
    from test_check_windows_pc import facts, pc
    plain = facts()
    warn = facts(board_info=board(ASUS, "ROG STRIX Z790-E GAMING WIFI", "06/12/2024", acpi={"DMAR": dmar(0), "IVRS": None}).to_dict())
    lines = [x for x in pc.assess(warn) if x[1] in ("Board", "Board firmware", "Kernel DMA Protection")]
    assert [(k, w) for k, w, _ in lines] == [("INFO", "Board"), ("INFO", "Kernel DMA Protection"), ("INFO", "Board firmware"),
                                             ("INFO", "Kernel DMA Protection")]
    assert [x for x in pc.assess(warn) if x[0] == pc.FIX] == [x for x in pc.assess(plain) if x[0] == pc.FIX]
    assert ("INFO", "Board", "not read: x") in pc.assess(facts(board_info=B.BoardInfo(error="x").to_dict()))
    no_tpm = pc.assess(facts(tpm_version=None, board_info=warn["board_info"]))
    assert [w for _, w, _ in no_tpm][:4] == ["Firmware mode", "Disks", "Board", "Kernel DMA Protection"]     # shown even without a TPM
    monkeypatch.setattr(pc.sys, "platform", "win32")
    for f in (plain, warn):
        monkeypatch.setattr(pc, "collect", lambda f=f: f)
        assert pc.main(["--no-games"]) == 0
    out = capsys.readouterr().out
    assert out.count("older than the fix for the pre-boot DMA flaw") == 1


def test_the_windows_closing_sentences():
    from test_check_windows_pc import pc
    roca_ok = {"notes": [{"id": "ROCA", "level": "info", "text": "fine"}]}
    roca_bad = {"notes": [{"id": "ROCA", "level": "warn", "text": "bad"}]}
    assert pc.closing({"tpm_info": roca_ok}) == [] and len(pc.closing({"tpm_info": roca_bad})) == 1
    assert len(pc.closing({"tpm_info": {"notes": [{"id": "ST-TPM-FAIL", "level": "warn"}]}})) == 1
    assert pc.closing({"tpm_info": {"notes": [{"id": "FAULTPM", "level": "info"}]}}) == []
    info_only = board(GIGABYTE, "B650 AORUS ELITE AX", "01/01/2026").to_dict()
    assert pc.closing({"board_info": info_only}) == [] and pc.closing({"tpm_info": "x", "board_info": 5}) == []
    labels = [w for _, w, _ in pc.assess_tpm(ifx(certificate(roca_modulus()))[0].to_dict())]
    assert labels == ["TPM type", "TPM key"]


@pytest.mark.parametrize("vendor, ident, cpu", [
    ("AuthenticAMD", "AMD64 Family 23 Model 113 Stepping 0", ("AuthenticAMD", 23, 113)),
    ("GenuineIntel", "Intel64 Family 6 Model 183 Stepping 1", ("GenuineIntel", 6, 183)),
    (None, "AMD64 Family 23 Model 113 Stepping 0", None), ("AuthenticAMD", "odd", None), ("AuthenticAMD", None, None)])
def test_the_windows_processor_strings(vendor, ident, cpu):
    from test_check_windows_pc import pc
    assert pc.cpu_id(vendor, ident) == cpu


def test_the_windows_precheck_reads_the_board_through_windows_own_functions():
    text = (ROOT / "tools/check-windows-pc.py").read_text(encoding="utf-8")
    for needle in ("BaseBoardManufacturer", "BaseBoardProduct", "BIOSVersion", "BIOSReleaseDate", r"Enum\\PCI", "GetSystemFirmwareTable",
                   "boardinfo.describe(", "tpminfo.with_roca(", "cpu=cpu", "pci_current=False", 'cpu[0] == "GenuineIntel"'):
        assert needle in text, needle
    assert "Serial" not in text and "UUID" not in text


def test_asrock_rack_is_named_as_itself():
    assert board("ASRockRack", "W680D4U", "01/01/2024", pci=[(0x8086, 0x7A88)]).notes[0].text.startswith("ASRock Rack lists")
    assert board("ASRock", "Z790 Taichi", "01/01/2024").notes[0].text.startswith("ASRock lists")


def test_the_windows_pci_ids_and_registry_values(monkeypatch):
    """A stand-in for winreg: the subkeys of Enum\\PCI as Windows names them."""
    from test_check_windows_pc import pc
    keys = ["VEN_8086&DEV_7A04&SUBSYS_86941043&REV_11", "VEN_10DE&DEV_2684&SUBSYS_16F110DE&REV_A1", "ROOT_HUB30", "ven_8086&dev_4385&x"]

    class Key:
        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

    def enum_key(k, i):
        if i >= len(keys):
            raise OSError("no more")
        return keys[i]

    fake = types.SimpleNamespace(HKEY_LOCAL_MACHINE=1, KEY_READ=0, OpenKey=lambda *a: Key(), EnumKey=enum_key,
                                 QueryValueEx=lambda k, name: ({"BaseBoardProduct": "PRIME Z790-P", "BIOSVersion": 5}[name], 1))
    monkeypatch.setitem(__import__("sys").modules, "winreg", fake)
    assert pc.pci_ids() == [(0x8086, 0x7A04), (0x10DE, 0x2684), (0x8086, 0x4385)]
    reg = pc.registry()
    assert reg("x", "BaseBoardProduct") == "PRIME Z790-P" and reg("x", "BIOSVersion") is None
    fake.OpenKey = lambda *a: (_ for _ in ()).throw(OSError("denied"))
    assert pc.pci_ids() == [] and reg("x", "BaseBoardProduct") is None


def test_every_note_that_asks_for_a_change_in_firmware_warns_about_bitlocker_once_at_its_end():
    """As every advice of the checks does since E-134 (tests/test_firmware_advice.py), and since D-446 also a note that asks for a firmware update."""
    from tgos.policy import checks
    assert T.BITLOCKER_NOTE == checks.BITLOCKER_NOTE
    notes = []
    for vendor, name in ((ASUS, "PRIME Z790-P"), (GIGABYTE, "X670E AORUS MASTER"), (MSI, "PRO Z790-P"), (ASROCK, "Z790 Taichi"),
                         (MSI, "MS-7C02"), ("Dell Inc.", "X")):
        for date in ("01/01/2024", "01/01/2026"):
            notes += board(vendor, name, date, acpi={"DMAR": dmar(0), "IVRS": None}).notes
    notes += amd(("AuthenticAMD", 23, 113)).notes + st(73, 4).notes + ifx(certificate(roca_modulus()))[0].notes
    named = [n for n in notes if "firmware setup" in n.text.lower() or "Get the TPM firmware update" in n.text]
    assert len(named) >= 10                                      # PREBOOT-DMA (ASUS, MSI), every DMA-PROTECTION note and ST's update
    for n in named:
        assert n.text.endswith(T.BITLOCKER_NOTE) and n.text.lower().count("bitlocker") == 1, n.text
    assert all("bitlocker" not in n.text.lower() for n in notes if n not in named)
