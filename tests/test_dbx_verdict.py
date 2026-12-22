"""The verdict refuses a boot on which a program that Microsoft revoked in dbx ran, whatever the PC's own dbx holds (D-078, E-155).

Microsoft's list for 64-bit x86 PCs is src/tgos/status/dbxlist.py (D-081): `X64`, the 291 Authenticode SHA-256 hashes that its signed dbx
updates carry, and `X64_OPTIONAL`, the 154 it marks optional. Both count for the verdict. Every PCR 2 and PCR 4 measurement whose SHA-256
digest is on either list makes K-1 fail (and MB-2 on a GRUB boot), on the local path (`tgos status`) and in the remote verifier, with a
detail that names the digest, the list's date and its source. The verifier's own copy of the list is the one that counts.

Genuine data: tests/vectors/fc45-generic (re-measured for the protected command line by test_cmdline_semantics.log_for), tgos-dev-protected
(appraised by the REAL Verifier with a simulated TPM whose PCRs are the replay of the log under test: test_bootpath_r4.honest), fc45-mokmanager
and fc45-uki. Only the digests of single events are changed. All of it is UNIT: no real PC and no firmware ran a revoked program here.

Tests named test_control_* pass on the code before the change too (dev 76dd150); every other test fails there
(evidence/dbx-verifier/tests-on-old-code.txt). The independent review's tests are in tests/test_dbx_verdict_review.py.
"""
from __future__ import annotations

import dataclasses
import hashlib
import importlib.util
import json
import struct
from pathlib import Path

import pytest

import test_cmdline_semantics as cs
import test_ima_seal as S
from pm2_support import enforcement_ok
from test_bootpath_r4 import honest, vfy  # noqa: F401  (module fixture: SimTPM + the real Verifier)
from tgos.eventlog import tcg
from tgos.evidence import REQUIRED_BOUND_PCRS
from tgos.policy import measured
from tgos.policy.checks import FAIL, PASS, EvalContext, RuntimeState, eac_v2_verdict, evaluate
from tgos.policy.wellknown import ShimAllowlist, WellKnownKeys
from tgos.status import dbxlist

ROOT = Path(__file__).resolve().parents[1]
FIXTURE = ROOT / "tests/fixtures/secureboot-dbx/dbx_info_msft_latest.json"
WK = WellKnownKeys.load()
PROT = "tgos-dev-protected"
SHIM = "9d5c8223265f3119cbc44155abbb58717e998338f41a4edeacb4b0b94357821f"     # Fedora 45 shim-x64 16.1-7 (allowlisted)
MM = "e451b44e33891cbefa0fc09ce602f3b9a692c42933744779f34b134a9c91846c"       # its MokManager (allowlisted)
GRUB_83 = "f29ae65741d350a1d73be8230dbfda62c6c63bcb00992f9b36931340ab5448be"  # Fedora 45 grub2-efi-x64 2.12-83 (allowlisted)
# On Microsoft's list (dbx_info_msft_latest.json at commit 81b51ff):
X64_SHIM = "80b4d96931bf0d02fd91a61e19d14f1da452e66db2408ca8604d411f92659f0a"  # shim.efi, UEFI CA 2011, added 2018-04-01
X64_OTHER = "f52f83a3fa9cfbd6920f722824dbe4034534d25b8507246b3b957dac6e1bce7a"  # another of 2018-04-01
OPT_GRUB = "7eac80a915c84cd4afec638904d94eb168a8557951a4d539b0713028552b6b8c"  # Canonical grubx64.efi, isOptional, 2020-07-01
OPT_BOOTMGR = dbxlist.X64_OPTIONAL["2023-05-01"][0]                            # a Windows boot manager under PCA 2011, isOptional
REVOKED = {"X64": (X64_SHIM, "2018-04-01"), "X64_OPTIONAL": (OPT_GRUB, "2020-07-01")}
PHRASE = "revoked by Microsoft's dbx list"         # measured.P_REVOKED; a literal, so that the tests also run on the old code
EV_APP, EV_DRIVER, EV_BLOB = tcg.EV_EFI_BOOT_SERVICES_APPLICATION, 0x80000004, 0x80000008
GEN_DRIVER, GEN_SHIM, GEN_GRUB, GEN_KERNEL = 14, 31, 37, 103            # fc45-generic: PCR 2 option ROM, shim, GRUB 2.12-81, kernel
PROT_KERNEL = 89                                                        # tgos-dev-protected: the kernel's PCR 4 event
# the genuine protected boots the remote tests read, with their kernel's PCR 4 event (review RV18-5: 0.1.8's too)
PROTECTED_BOOTS = [(PROT, PROT_KERNEL), ("tgos-0.1.8-protected", 97)]


# --- log surgery and appraisal -------------------------------------------------------------------------------------------------------------
def record(pcr: int, etype: int, data: bytes, sha256_hex: str) -> bytes:
    """A TCG_PCR_EVENT2 whose SHA-256 digest is `sha256_hex` (an image's Authenticode hash), as firmware or shim measure an image."""
    d = bytes.fromhex(sha256_hex)
    return (struct.pack("<III", pcr, etype, 2) + struct.pack("<H", 0x0004) + hashlib.sha1(d).digest()
            + struct.pack("<H", 0x000B) + d + struct.pack("<I", len(data)) + data)


def event(raw: bytes, index: int) -> tcg.Event:
    return next(e for e in tcg.parse(raw).events if e.index == index)


def redigest(raw: bytes, index: int, sha256_hex: str, etype: int | None = None) -> bytes:
    """Event `index` with another SHA-256 digest (and, if given, another logged type); its data and its place stay."""
    e = event(raw, index)
    return S.rewrite(raw, replace={index: record(e.pcr, e.type if etype is None else etype, e.data, sha256_hex)})


def protected_log() -> bytes:
    """fc45-generic with GRUB's PCR 8 measurements redone for TGOS's protected command line: a clean, honest protected boot."""
    return cs.log_for(cs.STOCK_ARGV + cs.PROTECTED)


def appraise(raw: bytes, mode: str = "local", virt: str = "none", wk=WK, mok=None):
    """evaluate() as `tgos status` runs it ('local': the log bound to the local TPM, the honest enforcement facts) or with a remote
    context whose TPM was proven physical ('remote'). Returns (checks by id, verdict)."""
    mok = cs.MOK if mok is None else mok
    mb = measured.interpret(tcg.parse(raw), bound_pcrs=set(REQUIRED_BOUND_PCRS), shims=wk.shims)
    common = dict(log_bound=True, mok_binding=measured.bind_mok_variables(mb, mok), mok_variables=mok, boot_seal="ok")
    ctx = (EvalContext(mode="remote", tpm_trust="physical", ek_ok=True, ak_bound=True, quote_ok=True, **common)
           if mode == "remote" else EvalContext(mode="local", **common))
    facts = enforcement_ok(mb.kernel_cmdline.raw) if mode == "local" and mb.kernel_cmdline else {}
    checks = evaluate(mb, RuntimeState(**dict(cs.CLEAN_RUNTIME, **facts, virtualization=virt)), wk, ctx)
    return {c.id: c for c in checks}, eac_v2_verdict(checks)


def names_the_revocation(detail: str, digest: str, table: str, added: str) -> None:
    assert PHRASE in detail and digest in detail, detail
    assert table in detail and f"added {added}" in detail, detail
    assert f"as of {dbxlist.LIST_DATE}" in detail and dbxlist.SOURCE in detail, detail


def with_table(monkeypatch, extra: dict[str, tuple[str, str]] | None = None, empty: bool = False) -> None:
    """The appraiser's copy of Microsoft's list with `extra` added (a newer list), or empty. raising=False: on the old code the name does
    not exist and setting it changes nothing, so the assertions that follow fail there."""
    table = {} if empty else dict(getattr(measured, "DBX_REVOKED", {}))
    table.update(extra or {})
    monkeypatch.setattr(measured, "DBX_REVOKED", table, raising=False)


def verdict(res: dict) -> dict:
    return res["verdicts"]["eac_linux_v2_platform_requirements"]


# =============================================================================================================================================
# 1. The list and the allowlists cannot contradict each other silently
# =============================================================================================================================================
def _allowlisted() -> dict[str, str]:
    out = {}
    for name in ("shim-allowlist.json", "grub-allowlist.json"):
        for e in json.loads((ROOT / "data/reference" / name).read_text())["entries"]:
            out[e["authenticode_sha256"].lower()] = f"{name} {e.get('distro')} {e.get('version')}"
            out.update({m["authenticode_sha256"].lower(): f"{name} MokManager" for m in e.get("mokmanager", [])})
    return out


def test_control_no_allowlisted_build_is_on_either_of_microsofts_lists():
    """Every shim, MokManager and GRUB that data/reference allows, against both tables. A list refresh that revokes one fails here, and so
    does an allowlist entry added for a revoked build."""
    listed = _allowlisted()
    revoked = {h for t in (dbxlist.X64, dbxlist.X64_OPTIONAL) for hs in t.values() for h in hs}
    assert len(listed) >= 16 and SHIM in listed and MM in listed and GRUB_83 in listed
    assert len(revoked) == 445 and {X64_SHIM, X64_OTHER, OPT_GRUB, OPT_BOOTMGR} <= revoked
    assert not {h: listed[h] for h in listed if h in revoked}


def _generator():
    spec = importlib.util.spec_from_file_location("gen_dbx_list_d078", ROOT / "tools/gen-dbx-list.py")
    gen = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(gen)
    return gen


@pytest.mark.parametrize("digest, where", [(SHIM, "shim-allowlist.json"), (MM, "shim-allowlist.json"),
                                           (GRUB_83, "grub-allowlist.json")], ids=["shim", "mokmanager", "grub"])
@pytest.mark.parametrize("optional", [False, True], ids=["required", "optional"])
def test_the_generator_refuses_a_list_that_revokes_an_allowlisted_build(digest, where, optional):
    """tools/gen-dbx-list.py stops, naming the digest and the allowlist, when a refreshed list revokes an allowlisted build: a maintainer
    removes the entry from the allowlist on purpose first."""
    gen = _generator()
    doc = json.loads(FIXTURE.read_bytes())
    entry = {"authenticodeHash": digest.upper(), "hashType": "SHA256", "flatHash": "", "filename": "x.efi", "description": "",
             "companyName": "test", "dateOfAddition": "2027-01-01", "signingAuthority": "CN = Microsoft Corporation UEFI CA 2011"}
    if optional:
        entry["isOptional"] = "true"
    doc["images"]["x64"].append(entry)
    raw = json.dumps(doc).encode()
    gen.JSON_SHA256 = hashlib.sha256(raw).hexdigest()
    with pytest.raises(SystemExit) as stop:
        gen.render(raw)
    assert digest in str(stop.value) and where in str(stop.value), stop.value


def test_the_verdicts_table_is_both_of_microsofts_lists():
    """measured.DBX_REVOKED: all 445 Authenticode hashes, in lower case, each with its table and the date Microsoft added it."""
    table = measured.DBX_REVOKED
    want = {h: ("X64", d) for d, hs in dbxlist.X64.items() for h in hs}
    want.update({h: ("X64_OPTIONAL", d) for d, hs in dbxlist.X64_OPTIONAL.items() for h in hs})
    assert table == want and len(table) == 445
    assert table[X64_SHIM] == ("X64", "2018-04-01") and table[OPT_GRUB] == ("X64_OPTIONAL", "2020-07-01")


# =============================================================================================================================================
# 2. Local and remote verdicts: a revoked program in the kernel's place is never accepted, on a physical or a virtual TPM
# =============================================================================================================================================
@pytest.mark.parametrize("mode, virt, state", [("local", "none", "met"), ("local", "kvm", "met_on_virtual_tpm"),
                                               ("remote", "none", "met")])
def test_control_the_honest_protected_boot_keeps_its_verdict(mode, virt, state):
    c, v = appraise(protected_log(), mode, virt)
    assert v["state"] == state and c["K-1"].status == PASS, (v, c["K-1"].detail)


@pytest.mark.parametrize("table", ["X64", "X64_OPTIONAL"])
@pytest.mark.parametrize("mode, virt", [("local", "none"), ("local", "kvm"), ("remote", "none")])
def test_a_revoked_program_in_the_kernels_place_is_not_met(mode, virt, table):
    """GRUB had shim verify an image whose Authenticode hash Microsoft revoked, and started it as the kernel. On these logs K-1 passed
    before D-078 and the verdict was met (met_on_virtual_tpm in a VM). On a real boot shim would also log the 'db' CA that verified such
    an image (every entry of Microsoft's list that names a signer names UEFI CA 2011 or PCA 2011) after its SbatLevel, and K-1 refused
    that already (wrong_role in checks.py, audit finding SB-2; independent review, record item 2). The logs here carry no such
    authority: the test pins the digest rule on its own."""
    digest, added = REVOKED[table]
    c, v = appraise(redigest(protected_log(), GEN_KERNEL, digest), mode, virt)
    assert c["K-1"].status == FAIL and c["MB-2"].status == FAIL, c["K-1"].detail
    assert v["state"] == "not_met" and "K-1" in v["failing"], v
    names_the_revocation(c["K-1"].detail, digest, table, added)
    assert f"PCR 4 #{GEN_KERNEL}" in c["K-1"].detail
    ev = c["K-1"].evidence["dbx_list"]
    assert ev["date"] == dbxlist.LIST_DATE and ev["source"] == dbxlist.SOURCE and ev["entries"] == 445
    assert ev["revoked"] == [{"pcr": 4, "event": GEN_KERNEL, "sha256": digest, "list": table, "added": added, "events": 1}]
    assert "dbx" in c["K-1"].remediation and "dbx" in c["MB-2"].remediation, c["K-1"].remediation


def test_a_pass_names_the_list_it_was_judged_against():
    c, v = appraise(protected_log())
    assert v["state"] == "met"
    assert f"Microsoft's dbx list for 64-bit x86 PCs (as of {dbxlist.LIST_DATE})" in c["K-1"].detail, c["K-1"].detail
    assert c["K-1"].evidence["dbx_list"] == {"date": dbxlist.LIST_DATE, "source": dbxlist.SOURCE, "entries": 445, "revoked": [],
                                             "revoked_digests": 0, "revoked_events": 0}


# =============================================================================================================================================
# 3. Every place in PCR 2 and PCR 4, whatever the event's logged type
# =============================================================================================================================================
def _wk(shims=None, extra_grub: str | None = None):
    wk = WellKnownKeys(WK.keys, shims or WK.shims)
    grubs = measured.grub_allowlist()
    if extra_grub:      # e.g. an administrator's /etc/tgos/grub-allowlist.d entry for a build that Microsoft revoked
        grubs = measured.GrubAllowlist(list(grubs.builds) + [measured.GrubBuild(
            extra_grub, "Canonical", "test", "grub2-signed", "revoked", ("canonical",), "/etc/tgos/grub-allowlist.d/x.json")])
    wk.grubs = grubs
    return wk


def _shims(shim: str = SHIM, mokmanager: str | None = None) -> ShimAllowlist:
    """The Fedora 45 shim 16.1-7 entry with another digest (an allowlist entry that Microsoft revoked later) or another MokManager."""
    fedora = WK.shims.match(SHIM)
    return ShimAllowlist([dataclasses.replace(fedora, authenticode_sha256=shim,
                                              mokmanager=(mokmanager,) if mokmanager else fedora.mokmanager)])


def test_an_allowlisted_shim_that_microsoft_revoked_later_fails():
    """The first stage is on the appraiser's shim allowlist and on Microsoft's list (as if a list refresh revoked it): before D-078, K-1
    passed and the verdict was met."""
    wk = _wk(_shims(shim=X64_SHIM))
    raw = redigest(protected_log(), GEN_SHIM, X64_SHIM)
    c, v = appraise(raw, wk=wk)
    assert c["K-1"].status == FAIL and v["state"] == "not_met", (v, c["K-1"].detail)
    names_the_revocation(c["K-1"].detail, X64_SHIM, "X64", "2018-04-01")
    assert "allowlist" in c["K-1"].detail and "out of date" in c["K-1"].detail, c["K-1"].detail


def test_an_allowlisted_grub_that_microsoft_revoked_fails():
    """A GRUB build that a local allowlist file lists (e.g. /etc/tgos/grub-allowlist.d) but Microsoft revoked (optional list)."""
    raw = redigest(protected_log(), GEN_GRUB, OPT_GRUB)
    c, v = appraise(raw, wk=_wk(extra_grub=OPT_GRUB))
    assert c["K-1"].status == FAIL and c["MB-2"].status == FAIL and v["state"] == "not_met", (v, c["K-1"].detail)
    names_the_revocation(c["K-1"].detail, OPT_GRUB, "X64_OPTIONAL", "2020-07-01")
    assert "out of date" in c["K-1"].detail


def test_an_allowlisted_mokmanager_that_microsoft_revoked_fails():
    raw = S.raw_log("fc45-mokmanager")
    mok = {n: (S.VEC / "fc45-mokmanager" / "mok" / n).read_bytes() for n in S.MOK_NAMES}
    wk = _wk(_shims(mokmanager=X64_OTHER))
    control, _ = appraise(redigest(raw, 37, hashlib.sha256(b"a MokManager build nobody revoked").hexdigest()), wk=_wk(
        _shims(mokmanager=hashlib.sha256(b"a MokManager build nobody revoked").hexdigest())), mok=mok)
    assert control["K-1"].status == PASS, control["K-1"].detail
    c, _ = appraise(redigest(raw, 37, X64_OTHER), wk=wk, mok=mok)
    assert c["K-1"].status == FAIL, c["K-1"].detail
    names_the_revocation(c["K-1"].detail, X64_OTHER, "X64", "2018-04-01")


def test_a_windows_boot_manager_before_shim_is_named_as_revoked():
    """Dual boot: a Windows boot manager signed under PCA 2011 (on the optional list) ran and returned to the firmware, which then started
    TGOS. K-1 failed before D-078 too (applications before shim, FF3-6); now the reason names the revocation as well."""
    raw = protected_log()
    calling = next(e.index for e in tcg.parse(raw).events if e.pcr == 4 and e.type == tcg.EV_EFI_ACTION)
    bootmgr = record(4, EV_APP, b"", OPT_BOOTMGR)
    ret = S.tcg_event(4, tcg.EV_EFI_ACTION, b"Returning from EFI Application from Boot Option")
    call = S.tcg_event(4, tcg.EV_EFI_ACTION, b"Calling EFI Application from Boot Option")
    c, v = appraise(S.rewrite(raw, insert_before={calling + 1: bootmgr + ret + call}))
    assert c["K-1"].status == FAIL and v["state"] == "not_met"
    names_the_revocation(c["K-1"].detail, OPT_BOOTMGR, "X64_OPTIONAL", "2023-05-01")
    assert measured.P_PRESHIM in c["K-1"].detail


@pytest.mark.parametrize("case", ["PCR 2 option ROM driver", "PCR 2 relabelled as a firmware blob",
                                  "kernel relabelled as a driver", "application after the kernel", "UKI started by shim"])
def test_every_pcr2_and_pcr4_measurement_is_looked_up_by_its_digest(case):
    """Event types are not covered by the digest, so the lookup reads every PCR 2 and PCR 4 extension. A revoked driver ran with the
    firmware's rights before the boot path."""
    raw, where = protected_log(), GEN_KERNEL
    if case == "PCR 2 option ROM driver":
        raw, where = redigest(raw, GEN_DRIVER, X64_SHIM), GEN_DRIVER
    elif case == "PCR 2 relabelled as a firmware blob":
        raw, where = redigest(raw, GEN_DRIVER, X64_SHIM, etype=EV_BLOB), GEN_DRIVER
    elif case == "kernel relabelled as a driver":
        raw = redigest(raw, GEN_KERNEL, X64_SHIM, etype=EV_DRIVER)
    elif case == "application after the kernel":
        where = len(tcg.parse(raw).events) + 1
        raw += record(4, EV_APP, b"", X64_SHIM)
    else:
        raw, where = redigest(S.raw_log("fc45-uki"), 37, X64_SHIM), 37
    c, v = appraise(raw)
    assert c["K-1"].status == FAIL and v["state"] == "not_met", c["K-1"].detail
    names_the_revocation(c["K-1"].detail, X64_SHIM, "X64", "2018-04-01")
    pcr = 2 if case.startswith("PCR 2") else 4
    assert f"PCR {pcr} #{where}" in c["K-1"].detail, c["K-1"].detail


def test_control_an_ev_no_action_record_is_not_a_measurement():
    """EV_NO_ACTION records are never extended into a PCR (replay skips them), so a revoked digest in one says nothing about the boot."""
    raw = protected_log()
    c, v = appraise(raw + record(4, tcg.EV_NO_ACTION, b"", X64_SHIM))
    assert v["state"] == "met" and c["K-1"].status == PASS, c["K-1"].detail


# =============================================================================================================================================
# 4. The remote verifier: the real Verifier, a virtual TPM anchor, and the verifier's own copy of the list
# =============================================================================================================================================
@pytest.mark.parametrize("vector,kernel", PROTECTED_BOOTS)
def test_control_the_genuine_protected_vector_is_met_on_virtual_tpm_remotely(vfy, vector, kernel):  # noqa: F811
    apps = [e.index for e in tcg.parse(S.raw_log(vector)).events if e.pcr == 4 and e.type == EV_APP]
    assert apps[-1] == kernel, apps          # the last image loaded before ExitBootServices: the kernel GRUB started
    res = honest(vfy, vector, S.raw_log(vector))
    assert verdict(res)["state"] == "met_on_virtual_tpm" and S.by_id(res)["K-1"]["status"] == PASS


@pytest.mark.parametrize("vector,kernel", PROTECTED_BOOTS)
@pytest.mark.parametrize("table", ["X64", "X64_OPTIONAL"])
def test_the_verifier_refuses_a_revoked_program_on_a_virtual_tpm(vfy, table, vector, kernel):  # noqa: F811
    """KI-42 stays: a virtual TPM never gives met. And a revoked program never gives met_on_virtual_tpm either."""
    digest, added = REVOKED[table]
    res = honest(vfy, vector, redigest(S.raw_log(vector), kernel, digest))
    c = S.by_id(res)
    assert verdict(res)["state"] == "not_met" and c["K-1"]["status"] == FAIL and c["MB-2"]["status"] == FAIL, verdict(res)
    names_the_revocation(c["K-1"]["detail"], digest, table, added)
    assert c["K-1"]["evidence"]["dbx_list"]["revoked"] == [
        {"pcr": 4, "event": kernel, "sha256": digest, "list": table, "added": added, "events": 1}]


@pytest.mark.parametrize("vector", [v for v, _ in PROTECTED_BOOTS])
def test_the_verifiers_own_list_counts(vfy, monkeypatch, vector):  # noqa: F811
    """The agent sends evidence, never a list. A verifier whose copy of the list is newer (here: one that revokes the allowlisted GRUB
    2.12-83) refuses the same honest evidence, and its signed result names the list it used; whatever the attester reports changes nothing."""
    genuine = honest(vfy, vector, S.raw_log(vector))
    assert S.by_id(genuine)["K-1"]["evidence"]["dbx_list"]["date"] == dbxlist.LIST_DATE
    with_table(monkeypatch, {GRUB_83: ("X64", "2027-01-01")})
    res = honest(vfy, vector, S.raw_log(vector))
    c = S.by_id(res)
    assert verdict(res)["state"] == "not_met" and c["K-1"]["status"] == FAIL, verdict(res)
    names_the_revocation(c["K-1"]["detail"], GRUB_83, "X64", "2027-01-01")
    assert "out of date" in c["K-1"]["detail"]


def test_an_empty_list_fails_closed(monkeypatch):
    """An appraiser without the list cannot tell a revoked program from another: K-1 fails, with the reason."""
    with_table(monkeypatch, empty=True)
    c, v = appraise(protected_log())
    assert c["K-1"].status == FAIL and v["state"] == "not_met", c["K-1"].detail
    assert "dbx list" in c["K-1"].detail and "cannot be checked" in c["K-1"].detail
