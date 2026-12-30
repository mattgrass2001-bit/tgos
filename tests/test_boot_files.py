"""K-10: a TGOS Protected Gaming Mode boot runs the kernel and the initrd of a published TGOS release (roadmap task 6,
threat-model R10, D-106, E-211).

data/reference/boot-files.json names, per release and image variant, the kernel's Authenticode digest (PCR 4), the kernel
file's SHA-256 and the initrd's SHA-256 (both PCR 9, measured by GRUB). K-10 counts in the verdict; on a start without the mark
of Protected Gaming Mode it is unknown (D-330; n/a until then). Only digests that replay binds are read: PCR 4's kernel and
PCR 9's sequence of extensions; PCR 9's labels and event types are not.

Genuine data: tests/vectors/tgos-dev-protected (a TGOS dev build in Protected Gaming Mode on the base of 0.1.6 and 0.1.7,
kernel 7.3.5-ogc3.1) and tests/vectors/tgos-0.1.8-protected (0.1.8's kernel 7.3.6-ogc4.1; a copy of the release run's
evidence/M5/0.1.8/handoff-8c/vectors-7.3.6/tgos-dev-protected). Both
are lab VMs (OVMF + swtpm), so all of this is UNIT/VIRTUAL. The list's digests were read from the published images and
their Bazzite bases with tools/bootfiles.py (evidence/fixes/boot-files/). Of the first 47 tests (sections 1 to 6), those
named test_control_* pass on the code before the change too (dev 8054a83); every other one fails there
(evidence/fixes/boot-files/tests-on-8054a83.txt). Section 7 and the tests after it came with the independent review's fixes
(evidence/fixes/boot-files/review/REPORT.md); planted faults: evidence/fixes/boot-files/planted-faults.txt.
"""
from __future__ import annotations

import dataclasses
import gzip
import hashlib
import json
import re
import shutil
import struct
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

import test_cmdline_semantics as cs
import test_ima_seal as S
from pm2_support import enforcement_ok
from test_bootpath_r4 import honest, vfy  # noqa: F401  (module fixture: SimTPM + the real Verifier)
from tgos.eventlog import tcg
from tgos.evidence import REQUIRED_BOUND_PCRS
from tgos.policy import measured
from tgos.policy.checks import FAIL, PASS, UNKNOWN, EvalContext, RuntimeState, eac_v2_verdict, evaluate
from tgos.policy.wellknown import WellKnownKeys

pytestmark = pytest.mark.real_boot_files

ROOT = Path(__file__).resolve().parents[1]
VEC = ROOT / "tests" / "vectors"
LIST = ROOT / "data" / "reference" / "boot-files.json"
ENTRIES = len(json.loads(LIST.read_text())["entries"])                 # a new base whose kernel is listed adds none (D-571)
NEWEST = max((release for entry in json.loads((ROOT / "data/reference/boot-files.json").read_text())["entries"] for release in entry["releases"]), key=lambda r: [int(n) for n in r.split(".")])
PROT = "tgos-dev-protected"
V018 = VEC / "tgos-0.1.8-protected"
WK = WellKnownKeys.load()
# tgos-dev-protected: PCR 9 #88 the kernel file, #93 the initrd; PCR 4 the kernel's Authenticode digest
KERNEL_EV, INITRD_EV = 88, 93
K735_FILE = "4da7444c0b19515b5e0ba302d59e73cc2be5fb491fe803451df4f9d296354016"
K735_AUTH = "ddc846e0eee958cee60d5db88b26d9cc153db6f9017c06bfb4df95387003e330"
INITRD_735 = "82821ce657efe784e5ee93ff4c9005b801cf3a0bf207921fd3791a588054fff8"
K735 = "7.3.5-ogc3.1.fc45.x86_64"
K736_FILE = "bdf8e89daa152f482a73aadff4878cf89fe05e6ceab6716de732fe0fe7381562"
K736_AUTH = "b063c38eeef0b2810fa029ae1002f33c88eee5c9763e0e4e722efeaa3532b3e2"
INITRD_736 = "25cacde12b1dd17406dd8765d910ce4db7485e4c606f6a37d937d1506b2f3553"
OTHER = hashlib.sha256(b"an initramfs built on this PC").hexdigest()
EV_IPL = 0x0D


# --- log surgery and appraisal ------------------------------------------------------------------------------------------
def raw(vec: Path = VEC / PROT) -> bytes:
    return (vec / "eventlog.bin").read_bytes()


def pcr9(pcr: int, digest_hex: str, data: bytes = b"(hd0,gpt3)/boot/ostree/x/initramfs.img\x00",
         etype: int = EV_IPL) -> bytes:
    """A PCR record whose SHA-256 digest is `digest_hex` (GRUB measures a file's SHA-256, the data is only a label)."""
    d = bytes.fromhex(digest_hex)
    return (struct.pack("<III", pcr, etype, 2) + struct.pack("<H", 0x0004) + hashlib.sha1(d).digest()
            + struct.pack("<H", 0x000B) + d + struct.pack("<I", len(data)) + data)


def event(log: bytes, index: int) -> tcg.Event:
    return next(e for e in tcg.parse(log).events if e.index == index)


def redigest(log: bytes, index: int, digest_hex: str, data: bytes | None = None, etype: int | None = None) -> bytes:
    e = event(log, index)
    return S.rewrite(log, replace={index: pcr9(e.pcr, digest_hex, e.data if data is None else data,
                                                e.type if etype is None else etype)})


def append(log: bytes, *records: bytes) -> bytes:
    return log + b"".join(records)


def local(log: bytes, vec: Path = VEC / PROT, wk=WK, bound=REQUIRED_BOUND_PCRS, mode: str = "local"):
    """evaluate() as `tgos status` runs it on that vector: log bound to the local TPM, its MOK variables, seal ok, the
    honest protected-mode enforcement facts. Returns (checks by id, verdict)."""
    mb = measured.interpret(tcg.parse(log), bound_pcrs=set(bound), shims=wk.shims)
    mv = {n: (vec / "mok" / n).read_bytes() for n in S.MOK_NAMES}
    ctx = EvalContext(mode=mode, log_bound=True, mok_binding=measured.bind_mok_variables(mb, mv), mok_variables=mv,
                      boot_seal="ok")
    facts = enforcement_ok(mb.kernel_cmdline.raw) if mb.kernel_cmdline else {}
    checks = evaluate(mb, RuntimeState(**dict(cs.CLEAN_RUNTIME, **facts)), wk, ctx)
    return {c.id: c for c in checks}, eac_v2_verdict(checks)


def k10(log: bytes, **kw):
    return local(log, **kw)[0]["K-10"]


@pytest.fixture
def wk_copy():
    """A WellKnownKeys of its own, so that a test's explicit list does not reach the others."""
    return WellKnownKeys.load()


def listed(wk, **changes):
    from tgos.policy import bootfiles
    data = json.loads(LIST.read_text())["entries"]
    wk.bootfiles = bootfiles.BootFilesList([dataclasses.replace(bootfiles._entry(e), **changes) for e in data],
                                           "test list")
    return wk


# =========================================================================================================================
# 1. The list
# =========================================================================================================================
def test_the_list_names_every_published_release_and_both_variants():
    from tgos.policy.bootfiles import BootFilesList
    lst = BootFilesList.load(LIST)
    assert not lst.skipped and len(lst) == ENTRIES, lst.skipped
    old, new, newest = "7.3.5-ogc3.1.fc45.x86_64", "7.3.6-ogc4.1.fc45.x86_64", "7.3.9-ogc1.1.fc45.x86_64"
    known = {(image, *e) for image in ("tgos", "tgos-nvidia")
             for e in ((old, ("0.1.6", "0.1.7")), (new, ("0.1.8",)), (new, ("0.1.9",)), (newest, ("0.1.10",)))}
    tested = json.loads((ROOT / "release/tested-images.json").read_text())
    later = lambda releases: bool(releases) and all(re.fullmatch(r"[0-9]+(\.[0-9]+){2}", r) and r not in tested for r in releases)
    out = [one for e in lst.entries if (one := (e.image, e.kernel_version, e.releases)) in known or not later(e.releases)]
    assert sorted(out) == sorted(known), "what is out stands above, once each; beside it only entries for a version that is not out yet"
    assert all(not e.withdrawn for e in lst.entries)
    for k in (old, new, newest):                                                   # one kernel; dracut ran per base, and since 0.1.9 per TGOS image
        same = [e for e in lst.entries if e.kernel_version == k]
        assert len({(e.vmlinuz_sha256, e.vmlinuz_authenticode_sha256) for e in same}) == 1
        assert len({e.initrd_sha256 for e in same}) == len(same)


def bases_without_a_listed_kernel(bases: str, kernels: list[dict], entries: list[dict], base_kernels: list[dict] = ()) -> list[str]:
    """Why the next build would stop: each base that lab/bases.sh pins, whose kernel neither the list of boot files holds for its image
    nor base-kernels.json names for it as the kernel of exactly that base (D-572).
    The kernel of a base is known from kernel-modules.json, which names the images its modules were read from (tools/kernelmodules.py).
    Only the version is compared, and each entry is looked at alone: that the file is the listed one, and a withdrawal that another
    entry holds for the same kernel, are judged by the tool when the base is taken and by the build (D-571)."""
    pinned = {m.group(2): m.group(1) for m in re.finditer(r"(DESKTOP|NVIDIA)_BASE=\"?(?:\$\{NVIDIA_BASE:-)?"
                                                           r"(ghcr\.io/ublue-os/[a-z-]+@sha256:[0-9a-f]{64})", bases)}
    problems = [] if len(pinned) == 2 else [f"lab/bases.sh pins {len(pinned)} bases, not two"]
    for ref, kind in pinned.items():
        image = "tgos" if kind == "DESKTOP" else "tgos-nvidia"
        read = [k["kernel_version"] for k in kernels if ref in k["sources"] and image in k["images"] and not k["withdrawn"]]
        if len(read) != 1:
            problems.append(f"{kind} {ref}: its kernel is not known ({len(read)} kernels in kernel-modules.json were read from it)")
        elif not (any(e["image"] == image and e["kernel_version"] == read[0] and not e["withdrawn"] for e in entries)
                  or any(k["image"] == image and k["kernel_version"] == read[0] and k["base"] == ref for k in base_kernels)):
            problems.append(f"{kind} {ref}: kernel {read[0]} is not in the list for {image}")
    return problems


def repository_base_kernels() -> list[dict]:
    path = LIST.with_name("base-kernels.json")
    return json.loads(path.read_text())["kernels"] if path.exists() else []


def test_the_kernels_of_the_bases_that_the_next_build_uses_are_listed():
    """lab/bases.sh is where the bases stand. A base whose kernel the list does not hold would stop the next build
    (own_initramfs_entries, then check_image_root), so a base change and its kernel land together. The base's own initramfs is
    not asked for: TGOS builds its own since 0.1.9, and the build names it (D-115, D-571)."""
    modules = json.loads((ROOT / "data/reference/kernel-modules.json").read_text())["kernels"]
    entries = json.loads(LIST.read_text())["entries"]
    bases = (ROOT / "lab/bases.sh").read_text()
    assert bases_without_a_listed_kernel(bases, modules, entries, repository_base_kernels()) == []
    kernel = next(k["kernel_version"] for k in modules if any("ublue-os/bazzite@" in s and s in bases for s in k["sources"]))
    others = [e for e in entries if e["kernel_version"] != kernel]
    assert [p.split(": ")[1] for p in bases_without_a_listed_kernel(bases, modules, others)] == [f"kernel {kernel} is not in the list for {i}"
                                                                                               for i in ("tgos", "tgos-nvidia")]
    # D-572: a kernel that no version of TGOS has had is enough when base-kernels.json names it for that edition and that very base
    pinned = dict(re.findall(r"(DESKTOP|NVIDIA)_BASE=\"?(?:\$\{NVIDIA_BASE:-)?(ghcr\.io/ublue-os/[a-z-]+@sha256:[0-9a-f]{64})", bases))
    named = [{"image": i, "kernel_version": kernel, "base": pinned[k]} for i, k in (("tgos", "DESKTOP"), ("tgos-nvidia", "NVIDIA"))]
    assert bases_without_a_listed_kernel(bases, modules, others, named) == []
    assert len(bases_without_a_listed_kernel(bases, modules, others, named[:1])) == 1
    assert len(bases_without_a_listed_kernel(bases, modules, others, [dict(n, base=n["base"][:-1] + "0") for n in named])) == 2
    assert len(bases_without_a_listed_kernel(bases, modules, others, [dict(n, kernel_version="7.0.0-other") for n in named])) == 2
    unread = [dict(k, sources=[s for s in k["sources"] if s not in bases]) for k in modules]
    assert all("its kernel is not known" in p for p in bases_without_a_listed_kernel(bases, unread, entries)) and len(
        bases_without_a_listed_kernel(bases, unread, entries)) == 2
    assert bases_without_a_listed_kernel("", modules, entries) == ["lab/bases.sh pins 0 bases, not two"]
    # and base-kernels.json names nothing else: a name that a try or an earlier base left would let a build stand on that kernel
    kinds = {"tgos": "DESKTOP", "tgos-nvidia": "NVIDIA"}
    for k in repository_base_kernels():
        assert k["base"] == pinned[kinds[k["image"]]], (k["image"], "names the kernel of a base that lab/bases.sh does not pin")
        assert any(m["kernel_version"] == k["kernel_version"] and k["base"] in m["sources"] for m in modules), k["kernel_version"]
        assert not any((e["image"], e["vmlinuz_sha256"]) == (k["image"], k["vmlinuz_sha256"]) for e in entries), (k["image"], "is listed: the name is left over")


def test_no_entry_gives_the_initramfs_of_a_base_as_a_version_of_tgos():
    """D-571. Since 0.1.9 TGOS builds its own initramfs (D-115). An entry with the initramfs of a Bazzite base would let K-10 take a
    start of that plain base for a version of TGOS, so the list holds none for a version after 0.1.8."""
    for e in json.loads(LIST.read_text())["entries"]:
        if not set(e["releases"]) <= {"0.1.6", "0.1.7", "0.1.8"}:
            assert e["records_state"] is True, (e["image"], e["releases"], "an initramfs that TGOS did not build")


def test_the_tool_finds_no_problem_in_the_list():
    r = subprocess.run([sys.executable, "-I", str(ROOT / "tools/bootfiles.py"), "verify"], capture_output=True, text=True)
    assert r.returncode == 0 and f"{ENTRIES} entries, 0 problems" in r.stdout, r.stdout + r.stderr


@pytest.mark.parametrize("change, why", [
    (lambda e: e.update(vmlinuz_sha256=e["vmlinuz_sha256"].upper()), "'vmlinuz_sha256' is not of the expected form"),
    (lambda e: e.update(vmlinuz_authenticode_sha256=""), "'vmlinuz_authenticode_sha256' is missing"),
    (lambda e: e.update(initrd=[]), "'initrd' must list"),
    (lambda e: e.update(initrd=[{"sha256": "00" * 31}]), "no lower-case hex SHA-256"),
    (lambda e: e.update(kernel_version="7.3.6 evil/../"), "'kernel_version' is not of the expected form"),
    (lambda e: e.update(withdrawn=7), "'withdrawn' is missing or not a short string"),
    (lambda e: e.update(releases="0.1.8"), "'releases' must be a list"),
], ids=["upper-case", "no-authenticode", "no-initrd", "short-initrd", "bad-version", "withdrawn-type", "releases-type"])
def test_a_bad_entry_is_skipped_and_named_and_the_others_count(tmp_path, change, why):
    from tgos.policy.bootfiles import BootFilesList
    data = json.loads(LIST.read_text())
    change(data["entries"][0])
    (tmp_path / "boot-files.json").write_text(json.dumps(data))
    lst = BootFilesList.load(tmp_path / "boot-files.json")
    assert len(lst) == ENTRIES - 1 and len(lst.skipped) == 1 and why in lst.skipped[0], lst.skipped


@pytest.mark.parametrize("content", [None, "not json", json.dumps({"format": "tgos-boot-files/2", "entries": []}),
                                     json.dumps({"format": "tgos-boot-files/1"}), json.dumps([1, 2])],
                         ids=["missing", "not-json", "other-format", "no-entries", "not-an-object"])
def test_a_list_that_cannot_be_read_lists_nothing_and_k10_fails(tmp_path, wk_copy, content):
    from tgos.policy.bootfiles import BootFilesList
    p = tmp_path / "boot-files.json"
    if content is not None:
        p.write_text(content)
    wk_copy.bootfiles = BootFilesList.load(p)
    assert len(wk_copy.bootfiles) == 0
    c, v = local(raw(), wk=wk_copy)
    assert c["K-10"].status == FAIL and "nothing passes" in c["K-10"].detail, c["K-10"].detail
    assert v["state"] == "not_met" and "K-10" in v["failing"]


# =========================================================================================================================
# 2. Genuine boots pass
# =========================================================================================================================
def test_the_genuine_protected_boot_of_the_0_1_7_base_passes():
    c, v = local(raw())
    k = c["K-10"]
    assert k.status == PASS and k.basis == "measured", k.detail
    assert k.evidence["matched"] == {"image": "tgos", "kernel_version": "7.3.5-ogc3.1.fc45.x86_64",
                                     "releases": ["0.1.6", "0.1.7"], "pins_deployment": False, "records_state": False,
                                     "report_refusal": {"from": "2027-01-21", "release": "0.1.9", "stable_since": "2026-12-22"}}, k.evidence
    assert k.evidence["kernel_authenticode_sha256"] == K735_AUTH and k.evidence["pcr9_kernel_event"] == KERNEL_EV
    assert k.evidence["pcr9_after_kernel"] == [INITRD_735]
    assert "K-10" not in v["failing"] + v["not_evaluated"] + v["unverified"], v


def test_the_genuine_protected_boot_of_0_1_8_passes():
    c, _ = local(raw(V018), vec=V018)
    k = c["K-10"]
    assert k.status == PASS, k.detail
    assert k.evidence["matched"]["kernel_version"] == "7.3.6-ogc4.1.fc45.x86_64" and "0.1.8" in k.evidence["matched"]["releases"]
    assert k.evidence["kernel_authenticode_sha256"] == K736_AUTH and k.evidence["pcr9_after_kernel"] == [INITRD_736]


def test_control_the_vectors_carry_the_published_digests():
    """The genuine logs hold exactly the digests that the published images' files have (the list's source): PCR 9's last
    two extensions are the kernel file and the initrd, and PCR 4's last application is the kernel's Authenticode digest."""
    for vec, auth, file_, initrd in ((VEC / PROT, K735_AUTH, K735_FILE, INITRD_735), (V018, K736_AUTH, K736_FILE, INITRD_736)):
        events = tcg.parse(raw(vec)).events
        pcr9_ = [e.digests["sha256"].hex() for e in events if e.pcr == 9 and e.type != tcg.EV_NO_ACTION]
        pcr4 = [e.digests["sha256"].hex() for e in events if e.pcr == 4 and e.type == tcg.EV_EFI_BOOT_SERVICES_APPLICATION]
        assert pcr9_[-2:] == [file_, initrd] and pcr4[-1] == auth, (vec, pcr9_[-2:], pcr4[-1:])


# =========================================================================================================================
# 3. What K-10 refuses (local appraisal; the remote verifier below)
# =========================================================================================================================
def test_an_exchanged_initrd_fails():
    """The roadmap's acceptance test: same kernel, another initrd (a dracut image with a hook of its own)."""
    c, v = local(redigest(raw(), INITRD_EV, OTHER))
    k = c["K-10"]
    assert k.status == FAIL and "exchanged or built on this PC" in k.detail and f"PCR 9 #{INITRD_EV}" in k.detail, k.detail
    assert "rpm-ostree initramfs --disable" in k.remediation
    assert v["state"] == "not_met" and v["failing"] == ["K-10"], v


def test_a_second_initrd_after_the_published_one_fails():
    """GRUB's `initrd a b` measures both; the second cpio can replace any file of the first."""
    k = k10(append(raw(), pcr9(9, OTHER)))
    assert k.status == FAIL and "1 more measurement(s) after the published initrd" in k.detail, k.detail


def test_an_initrd_before_the_published_one_fails():
    k = k10(S.rewrite(raw(), insert_before={INITRD_EV: pcr9(9, OTHER)}))
    assert k.status == FAIL and "is no initrd that boot-files.json" in k.detail, k.detail


def test_no_initrd_fails():
    k = k10(S.rewrite(raw(), replace={INITRD_EV: None}))
    assert k.status == FAIL and "no initrd after the kernel file" in k.detail, k.detail


def test_with_a_damaged_part_the_text_accuses_nobody_on_the_pc_itself_either(tmp_path, wk_copy):
    """D-467, point 2: that part may be the one for this start."""
    from tgos.policy import bootfiles
    log = redigest(raw(), INITRD_EV, OTHER)
    for broken, accuses in (([], True), ([{"image": "tgos"}], False)):
        data = json.loads(LIST.read_text())
        data["entries"] += broken
        path = tmp_path / "boot-files.json"
        path.write_text(json.dumps(data))
        wk_copy.bootfiles = bootfiles.BootFilesList.load(path)
        k = k10(log, wk=wk_copy)
        assert k.status == FAIL and k.evidence["cause"] == "not listed" and ("so this one was exchanged or built on this PC" in k.detail) == accuses, k.detail
        assert ("Otherwise the initrd was exchanged" in k.detail and "1 part(s) that cannot be read" in k.detail) == (not accuses), k.detail


@pytest.mark.parametrize("which", [0, 1])
def test_a_withdrawal_names_any_of_the_files_of_a_kernel_that_was_signed_again(wk_copy, which):
    """One kernel, two files. The entry that withdraws it has the digest of one of them, and a wrong one in the other place."""
    from tgos.policy import bootfiles
    entry = next(e for e in bootfiles.BootFilesList.load(LIST).entries if e.vmlinuz_sha256 == K735_FILE)
    files = sorted([K735_FILE, "0" * 64])
    both = [dataclasses.replace(entry, vmlinuz_sha256=f) for f in files]
    wk_copy.bootfiles = bootfiles.BootFilesList(both, "test list")
    assert k10(raw(), wk=wk_copy).status == PASS, "control"
    wk_copy.bootfiles = bootfiles.BootFilesList([*both, dataclasses.replace(entry, vmlinuz_authenticode_sha256="1" * 64, vmlinuz_sha256=files[which], kernel_version="x", withdrawn="a flaw")], "test list")
    k = k10(raw(), wk=wk_copy)
    assert k.status == FAIL and k.evidence["cause"] == "withdrawn" and "a flaw" in k.detail, k.detail


def test_the_kernel_file_measured_twice_fails():
    k = k10(append(raw(), pcr9(9, K735_FILE), pcr9(9, INITRD_735)))
    assert k.status == FAIL and "measured 2 times in PCR 9" in k.detail, k.detail


def test_a_kernel_file_that_is_not_the_published_one_fails():
    """PCR 4 names the published kernel but GRUB read another file (only possible with a forged log, which replay or
    the seal catch; K-10 does not rely on that)."""
    k = k10(redigest(raw(), KERNEL_EV, OTHER))
    assert k.status == FAIL and "holds no measurement of the kernel file" in k.detail, k.detail


def test_labels_and_event_types_of_pcr9_do_not_count():
    """Relabeling the genuine initrd measurement changes nothing; relabeling a foreign digest as the initrd passes
    nothing."""
    relabelled = redigest(raw(), INITRD_EV, INITRD_735, data=b"(hd0,gpt3)/boot/evil.img\x00", etype=0x80000001)
    assert k10(relabelled).status == PASS
    exchanged = redigest(raw(), INITRD_EV, OTHER, data=event(raw(), INITRD_EV).data)
    assert k10(exchanged).status == FAIL


def test_an_unbound_pcr9_proves_nothing():
    k = k10(raw(), bound=tuple(p for p in REQUIRED_BOUND_PCRS if p != 9))
    assert k.status == FAIL and "holds no measurement of the kernel file" in k.detail, k.detail


def test_a_kernel_no_release_shipped_fails_on_a_protected_boot():
    """Fedora's own kernel with TGOS's protected command line (fc45-generic re-measured): not a TGOS release's."""
    c, v = local(cs.log_for(cs.STOCK_ARGV + cs.PROTECTED), vec=VEC / "fc45-generic")
    assert c["K-10"].status == FAIL and "not the kernel of a published TGOS release" in c["K-10"].detail, c["K-10"].detail
    assert v["state"] == "not_met" and v["failing"] == ["K-10"], v


def test_any_start_without_the_mark_leaves_k10_unknown():
    """D-330 (tests/test_start_without_mark.py): nothing is compared without tgos.mode=protected, so the check knows nothing. Until then
    it was n/a, and the verdict could still be met."""
    c, v = local(cs.log_for(cs.STOCK_ARGV + [w for w in cs.PROTECTED if w != "tgos.mode=protected"]),
                 vec=VEC / "fc45-generic")
    assert c["K-10"].status == UNKNOWN and "K-10" not in v["failing"] and "K-10" in v["unverified"]


def test_a_withdrawn_kernel_fails(wk_copy):
    k = k10(raw(), wk=listed(wk_copy, withdrawn="CVE-2099-0001: lockdown bypass (test)"))
    assert k.status == FAIL and "was withdrawn: CVE-2099-0001" in k.detail, k.detail


def test_a_withdrawal_in_any_list_wins(wk_copy):
    """Review RB-2: the same entries once withdrawn and once not (a newer list and an older deployment's list): refused."""
    from tgos.policy import bootfiles
    good = [bootfiles._entry(e) for e in json.loads(LIST.read_text())["entries"]]
    bad = [dataclasses.replace(e, withdrawn="test") for e in good]
    for order in (bad + good, good + bad):
        wk_copy.bootfiles = bootfiles.BootFilesList(order, "test")
        k = k10(raw(), wk=wk_copy)
        assert k.status == FAIL and "was withdrawn: test" in k.detail, k.detail


def test_an_older_deployments_list_cannot_undo_a_withdrawal(tmp_path, monkeypatch):
    """Review RB-2 on an installed system: the booted (older) deployment's list still names the kernel, the installed
    newer list withdrew it."""
    from tgos.policy import bootfiles
    data = json.loads(LIST.read_text())
    newer = dict(data, entries=[dict(e, withdrawn="CVE-2099-0002 (test)") if e["kernel_version"].startswith("7.3.5")
                                else e for e in data["entries"]])
    installed = tmp_path / "usr/lib/tgos/data/reference/boot-files.json"
    installed.parent.mkdir(parents=True)
    installed.write_text(json.dumps(newer))
    older = tmp_path / "ostree/deploy/default/deploy" / ("b" * 64 + ".0") / bootfiles.DEPLOYMENT_BOOT_FILES
    older.parent.mkdir(parents=True)
    older.write_text(LIST.read_text())
    monkeypatch.setattr(bootfiles, "DEFAULT_BOOT_FILES", installed)
    monkeypatch.setattr(bootfiles, "OSTREE_DEPLOY_ROOT", tmp_path / "ostree/deploy")
    (tmp_path / "ostree-booted").write_text("")
    monkeypatch.setattr(bootfiles, "OSTREE_BOOTED", tmp_path / "ostree-booted")
    wk = WellKnownKeys.load()
    monkeypatch.setattr(wk.shims, "source", "", raising=False)     # no list next to the shim allowlist: the default
    lst = bootfiles.boot_files_for(wk)
    assert "1 installed deployment list(s)" in lst.label, lst.label
    k = k10(raw(), wk=wk)
    assert k.status == FAIL and "was withdrawn: CVE-2099-0002" in k.detail, k.detail


def test_the_published_kernel_with_another_variants_initrd_passes_only_as_that_variant():
    """The NVIDIA image's initrd with the same kernel is a published pair too: K-10 names it, not the desktop image."""
    nvidia = next(e for e in json.loads(LIST.read_text())["entries"]
                  if e["image"] == "tgos-nvidia" and e["kernel_version"].startswith("7.3.5"))
    k = k10(redigest(raw(), INITRD_EV, nvidia["initrd"][0]["sha256"]))
    assert k.status == PASS and k.evidence["matched"]["image"] == "tgos-nvidia", k.detail


# --- a withdrawal that cannot be read (D-466, E-911) ------------------------------------------------------------------
def test_several_lists_name_each_damaged_part_once(tmp_path):
    """The running version's list and those of two other installed ones, which often have the same parts."""
    from tgos.policy.bootfiles import BootFilesList

    def damaged(name, *others):
        (tmp_path / name).mkdir()
        return list_with(tmp_path / name, lambda e: (e[4].update(vmlinuz_sha256="no digest"), [e.append(x) for x in others]))
    a, b, c = damaged("a"), damaged("b"), damaged("c", {"withdrawn": "a flaw (test)"})
    assert len(a.skipped) == 1 == len(c.unusable) and len(c.skipped) == 2
    u = BootFilesList.union([a, b, c])
    assert u.skipped == c.skipped and u.unusable == c.unusable


def list_with(tmp_path, change, name="boot-files.json"):
    """The published list after `change(entries)`, read as the program reads it. The start in raw() is 7.3.5's, entries 0 and 1."""
    from tgos.policy.bootfiles import BootFilesList
    data = json.loads(LIST.read_text())
    change(data["entries"])
    (tmp_path / name).write_text(json.dumps(data))
    return BootFilesList.load(tmp_path / name)


def withdrawn_beside(changes: dict):
    """One more entry with 7.3.5's kernel, that withdraws it, after these changes to it."""
    return lambda entries: entries.append({**entries[0], "withdrawn": "a flaw (test)", **changes})


@pytest.mark.parametrize("changes", [
    {"withdrawn": ["a flaw (test)"]}, {"withdrawn": True}, {"withdrawn": None}, {"withdrawn": "x" * 301}, {"withdrawn": {"why": "a flaw"}},
    {"initrd": []}, {"initrd": [{"sha256": "00" * 31}]}, {"kernel_version": ""}, {"vmlinuz_sha256": "?"}, {"image": 7}, {"releases": "0.1.6"},
    {"pins_deployment": "no"}, {"vmlinuz_authenticode_sha256": K735_AUTH.upper(), "x": 1}, {"vmlinuz_authenticode_sha256": f" {K735_AUTH} "},
    {"withdrawn": "", "Withdrawn": "a flaw"}, {"withdrawn": "", "withdrawal": "a flaw"}, {"withdrawn": "", "withrawn": "a flaw"},
    {"withdrawn": "", "withdrawn ": "a flaw"}, {"withdrawn": "", "kernel_withdrawn": "a flaw"}, {"withdrawn": "", "withdrawnreason_for_the_kernel": "a flaw"},
    {"withdrawn": "", "withrawn_since": "2027-01-01"}, {"withdrawn": "", "reason whitdrawn": "a flaw"},
    {"withdrawn": "", "initrd": [{"sha256": INITRD_735, "withdrawn": "a flaw"}]}, {"withdrawn": "", "notes": {"more": [{"Withdrawn": "a flaw"}]}}], ids=lambda c: " ".join(f"{k}={v}"[:30] for k, v in c.items()))
def test_a_withdrawal_that_cannot_be_read_refuses_its_kernel(tmp_path, wk_copy, changes):
    lst = wk_copy.bootfiles = list_with(tmp_path, withdrawn_beside(changes))
    assert len(lst) == ENTRIES and len(lst.skipped) == 1 and not lst.unusable
    assert set(lst.refused) == {K735_AUTH, *([] if changes.get("vmlinuz_sha256") else [K735_FILE]), *([] if "kernel_version" in changes else [K735])}
    c, v = local(raw(), wk=wk_copy)
    k = c["K-10"]
    assert k.status == FAIL and "cannot be read" in k.detail and f"entry {ENTRIES}" in k.detail and v["state"] == "not_met", k.detail
    assert k.evidence["cause"] == "list unreadable" and k.evidence["unreadable"] == lst.skipped and k.remediation.startswith("The start files were not compared: the list of")
    other = local(raw(V018), vec=V018, wk=wk_copy)[0]["K-10"]
    assert other.status == PASS and other.evidence["unreadable"] == lst.skipped          # another kernel, and the result still names it


@pytest.mark.parametrize("change", [
    withdrawn_beside({"vmlinuz_authenticode_sha256": K735_AUTH[:-1]}), withdrawn_beside({"vmlinuz_authenticode_sha256": None}),
    withdrawn_beside({"vmlinuz_authenticode_sha256": [K735_AUTH]}), lambda e: e.append("withdrawn"), lambda e: e.append(None),
    lambda e: e.append([]), lambda e: e.extend([e[0]] * 1000)],
    ids=["a digit is missing", "no kernel", "a list", "text", "null", "a list for an entry", "too many entries"])
def test_a_withdrawal_that_names_no_kernel_refuses_every_one(tmp_path, wk_copy, change):
    lst = wk_copy.bootfiles = list_with(tmp_path, change)
    assert lst.unusable and lst.skipped
    for vec in (VEC / PROT, V018):
        k = k10(raw(vec), vec=vec, wk=wk_copy)
        assert k.status == FAIL and "nothing passes until it is repaired" in k.detail, k.detail


@pytest.mark.parametrize("text", [
    lambda t: t.replace('"withdrawn": ""', '"withdrawn": "a flaw", "withdrawn": ""', 1), lambda t: t.replace('"entries":', '"withdrawn": ["7.3.5"], "entries":', 1),
    lambda t: t.replace('"entries":', '"withdrawals": ["7.3.5"], "entries":', 1), lambda t: t[:-20], lambda t: t.replace("tgos-boot-files/1", "tgos-boot-files/2"),
    lambda t: t.replace('"entries":', '"notes": {"withdrawn": ["7.3.5"]}, "entries":', 1), lambda t: "\ufeff" + t],
    ids=["two of the key", "outside the entries", "outside, another name", "cut off", "another format", "outside, in an object", "a mark before the first byte"])
def test_a_list_that_is_there_and_cannot_be_read_refuses_also_beside_a_good_one(tmp_path, wk_copy, text):
    """As the list of an installed version beside the running one's. Of two equal keys, most readers keep the last."""
    from tgos.policy.bootfiles import BootFilesList
    changed = text(LIST.read_text())
    assert changed != LIST.read_text()
    (tmp_path / "boot-files.json").write_text(changed)
    bad, good = BootFilesList.load(tmp_path / "boot-files.json"), BootFilesList.load(LIST)
    for lists in ([bad], [good, bad], [bad, good]):
        wk_copy.bootfiles = BootFilesList.union(lists)
        k = k10(raw(), wk=wk_copy)
        assert k.status == FAIL and "nothing passes" in k.detail and k.evidence["cause"] == "list unreadable" and k.remediation.startswith("The start files were not compared: "), k.detail


def test_a_refused_kernel_stays_refused_beside_a_list_that_names_it(tmp_path, wk_copy):
    """The withdrawal that cannot be read is in one version's list, the good entry in another's, in both orders."""
    from tgos.policy.bootfiles import BootFilesList
    bad, good = list_with(tmp_path, withdrawn_beside({"withdrawn": 7})), BootFilesList.load(LIST)
    for lists in ([bad, good], [good, bad]):
        wk_copy.bootfiles = BootFilesList.union(lists)
        k = k10(raw(), wk=wk_copy)
        assert k.status == FAIL and k.evidence["cause"] == "list unreadable" and "entry" in k.detail, k.detail
        assert k10(raw(V018), vec=V018, wk=wk_copy).status == PASS


@pytest.mark.parametrize("cause, withdrawn", [("withdrawn", "a flaw (test)"), ("list unreadable", 7)])
@pytest.mark.parametrize("wrong", [{"vmlinuz_authenticode_sha256": "0" + K735_AUTH[1:]}, {"vmlinuz_sha256": "0" + K735_FILE[1:]},
                                   {"vmlinuz_authenticode_sha256": K735_FILE, "vmlinuz_sha256": K735_AUTH},
                                   {"vmlinuz_authenticode_sha256": "0" + K735_AUTH[1:], "vmlinuz_sha256": "0" + K735_FILE[1:]}],
                         ids=["Authenticode", "the file's", "swapped", "both"])
def test_a_withdrawal_with_one_wrong_digest_of_the_kernel_counts(tmp_path, wk_copy, wrong, cause, withdrawn):
    """A kernel has one digest of each kind. With a digit wrong in one, or the two swapped, the entry would withdraw a kernel that does not exist. With one
    wrong in both, the version still says which kernel is meant."""
    wk_copy.bootfiles = list_with(tmp_path, withdrawn_beside({"withdrawn": withdrawn, **wrong}))
    k = k10(raw(), wk=wk_copy)
    assert k.status == FAIL and k.evidence["cause"] == cause, k.detail
    assert k10(raw(V018), vec=V018, wk=wk_copy).status == PASS
    r = subprocess.run([sys.executable, "-I", str(ROOT / "tools" / "bootfiles.py"), "--file", str(tmp_path / "boot-files.json"), "verify"],
                       capture_output=True, text=True)
    assert r.returncode != 0 and ("is listed with 2 different " in r.stderr) == (cause == "withdrawn"), r.stderr


def tool(*args) -> subprocess.CompletedProcess:
    return subprocess.run([sys.executable, "-I", *map(str, args)], capture_output=True, text=True)


@pytest.mark.parametrize("change, said", [
    (lambda e: e[0].update(status="withdrawn"), "the unknown key 'status'"), (lambda e: e[0]["initrd"][0].update(note=""), "the unknown key 'note'"),
    (lambda e: e.append({**e[0], "vmlinuz_sha256": "1" * 64, "vmlinuz_authenticode_sha256": "2" * 64, "withdrawn": "a flaw"}), "listed with 2 different Authenticode digests"),
    (lambda e: e.append({**e[0], "kernel_version": "7.3.99-test.fc45.x86_64", "vmlinuz_authenticode_sha256": "2" * 64, "withdrawn": "a flaw"}),
     f"the kernel file {K735_FILE[:16]}... is listed with 2 different Authenticode digests")],
    ids=["in an entry", "in an initrd", "a kernel that nobody has", "a file with two digests"])
def test_verify_names_what_the_programs_read_past(tmp_path, change, said):
    """A program ignores a key that it does not know, because the list of a later version may have it. Before a list is published it is a mistake."""
    list_with(tmp_path, change)
    r = tool(ROOT / "tools/bootfiles.py", "--file", tmp_path / "boot-files.json", "verify")
    assert r.returncode == 1 and said in r.stderr, r.stderr
    (tmp_path / "boot-files.json").write_text(LIST.read_text().replace('"entries":', '"blocked": [], "entries":', 1))
    assert "the unknown key 'blocked'" in tool(ROOT / "tools/bootfiles.py", "--file", tmp_path / "boot-files.json", "verify").stderr
    assert tool(ROOT / "tools/bootfiles.py", "verify").returncode == 0


@pytest.mark.parametrize("where, key", [("entry", "status"), ("list", "blocked")])
def test_verify_names_the_same_in_the_list_of_deployments(tmp_path, where, key):
    d = json.loads((ROOT / "data/reference/deployments.json").read_text())
    (d["entries"][0] if where == "entry" else d)[key] = "x"
    (tmp_path / "deployments.json").write_text(json.dumps(d))
    r = tool(ROOT / "tools/deployments.py", "--file", tmp_path / "deployments.json", "verify")
    assert r.returncode == 1 and f"the unknown key '{key}'" in r.stderr, r.stderr
    assert tool(ROOT / "tools/deployments.py", "verify").returncode == 0


def test_no_tool_writes_a_list_again_that_has_a_key_twice(tmp_path):
    """Of two values the tool would keep the last, and the withdrawal would be gone from a list that is good again."""
    twice = '"withdrawn": "a flaw", "withdrawn": ""'
    kernel = {"kernel_version": "7.3.5-x", "images": ["tgos"], "releases": ["0.1.6"], "modules": {"1" * 64: "a.ko"}, "withdrawn": ""}
    lists = {"bootfiles": (LIST.read_text(), ("--image", "tgos", "--release", "0.9.0", "--base", "x", "--root", fake_root(tmp_path / "root")[0])),
             "deployments": (json.dumps({"format": "tgos-deployments/1", "entries": [{"image": "tgos", "cfs_sha256": "1" * 64, "releases": ["0.2.0"], "withdrawn": ""}]}),
                             ("--image", "tgos", "--release", "0.9.0", "--cfs-sha256", "2" * 64)),
             "kernelmodules": (json.dumps({"format": "tgos-kernel-modules/1", "kernels": [kernel]}), ("--kernel", "7.3.5-x", "--reason", "another flaw"))}
    for name, (text, args) in lists.items():
        path = tmp_path / f"{name}.json"
        path.write_text(text.replace('"withdrawn": ""', twice, 1))
        before = path.read_text()
        assert twice in before
        r = tool(ROOT / f"tools/{name}.py", *(("withdraw", "--list", path) if name == "kernelmodules" else ("--file", path, "add")), *args)
        assert r.returncode != 0 and "duplicate JSON key 'withdrawn'" in r.stderr + r.stdout and path.read_text() == before, (name, r.stderr[-400:])


def test_the_pcs_own_entry_cannot_be_read_and_the_pc_is_not_accused(tmp_path, wk_copy):
    """It withdraws nothing, so no other entry is refused. Only the text and the advice are about the list."""
    wk_copy.bootfiles = list_with(tmp_path, lambda e: [x.update(image=3) for x in e if x["kernel_version"].startswith("7.3.5")])
    assert not wk_copy.bootfiles.refused and not wk_copy.bootfiles.unusable
    for mode in ("local", "remote"):
        k = k10(raw(), wk=wk_copy, mode=mode)
        assert k.status == FAIL and k.evidence["cause"] == "not listed" and "'image' is missing" in k.detail, k.detail
        assert "exchanged or built on this PC" not in k.detail
        assert k.remediation.startswith("The list of published" if mode == "local" else "The verifier's list of published") and "it may be the one for this start" in k.remediation
        assert ("Whoever runs the verifier" in k.remediation) == (mode == "remote")
    assert k10(raw(V018), vec=V018, wk=wk_copy).status == PASS


def test_without_any_entry_the_advice_is_about_the_list(tmp_path, wk_copy):
    from tgos.policy.bootfiles import BootFilesList
    (tmp_path / "empty.json").write_text('{"format": "tgos-boot-files/1", "entries": []}')
    for path in (tmp_path / "none.json", tmp_path / "empty.json"):
        wk_copy.bootfiles = BootFilesList.load(path)
        for mode in ("local", "remote"):
            k = k10(raw(), wk=wk_copy, mode=mode)
            assert k.status == FAIL and k.evidence["cause"] == "list unreadable", k.detail
            assert k.remediation.startswith("The start files were not compared: the " + ("list" if mode == "local" else "verifier's list")), k.remediation


def test_another_reason_than_the_list_keeps_its_own_advice(wk_copy, monkeypatch):
    """A log that the TPM does not confirm shows nothing about the list, whatever it says."""
    k = k10(redigest(raw(), INITRD_EV, OTHER), bound=set(REQUIRED_BOUND_PCRS) - {9})
    assert k.status != PASS and k.evidence["cause"] == "" and "list" not in k.remediation, (k.detail, k.remediation)


def test_what_is_there_and_cannot_be_read_is_not_overlooked(tmp_path, monkeypatch):
    """The list of an installed version that is a directory, or a link to nothing. Only what does not exist is no list."""
    from tgos.policy import bootfiles
    deploy = tmp_path / "ostree/deploy"
    paths = [deploy / "default/deploy" / (c * 64 + ".0") / bootfiles.DEPLOYMENT_BOOT_FILES for c in "abcd"]
    for p in paths:
        p.parent.mkdir(parents=True)
    (deploy / "default/deploy" / ("a" * 64 + ".0.origin")).write_text("[origin]\n")           # ostree's own file beside a version is no version
    paths[0].write_text(LIST.read_text())
    paths[1].mkdir()
    paths[2].symlink_to("nothing.json")
    (tmp_path / "ostree-booted").write_text("")
    monkeypatch.setattr(bootfiles, "OSTREE_DEPLOY_ROOT", deploy)
    monkeypatch.setattr(bootfiles, "OSTREE_BOOTED", tmp_path / "ostree-booted")
    assert bootfiles.local_boot_files_sources() == paths[:3]
    for p, there in zip(paths, (False, True, True, False)):
        assert bool(bootfiles.BootFilesList.load(p).unusable) == there, p
    wk = WellKnownKeys.load()
    monkeypatch.setattr(wk.shims, "source", "", raising=False)
    k = k10(raw(), wk=wk)
    assert k.status == FAIL and k.evidence["cause"] == "list unreadable" and k.remediation.startswith("The start files were not compared: "), k.detail


def test_without_the_running_versions_own_list_the_others_do_not_speak_for_it(tmp_path, monkeypatch):
    """They would say that the initrd was exchanged, or pass a kernel that the missing list withdraws."""
    from tgos.policy import bootfiles
    older = tmp_path / "ostree/deploy/default/deploy" / ("b" * 64 + ".0") / bootfiles.DEPLOYMENT_BOOT_FILES
    older.parent.mkdir(parents=True)
    older.write_text(LIST.read_text())
    (tmp_path / "ostree-booted").write_text("")
    for name, value in (("DEFAULT_BOOT_FILES", tmp_path / "gone.json"), ("OSTREE_DEPLOY_ROOT", tmp_path / "ostree/deploy"), ("OSTREE_BOOTED", tmp_path / "ostree-booted")):
        monkeypatch.setattr(bootfiles, name, value)
    wk = WellKnownKeys.load()
    monkeypatch.setattr(wk.shims, "source", "", raising=False)
    for log in (raw(), redigest(raw(), INITRD_EV, OTHER)):
        k = k10(log, wk=wk)
        assert k.status == FAIL and k.evidence["cause"] == "list unreadable" and "gone.json: missing" in k.detail and "exchanged" not in k.detail, k.detail


def own_lists(tmp_path: Path, shims: str) -> tuple[Path, list[WellKnownKeys]]:
    """A verifier's own folder of lists, with its shim allowlist whole, missing or a link to nothing, and its keys as each way of loading them gives them."""
    folder = tmp_path / shims / "reference"
    folder.mkdir(parents=True)
    if shims == "whole":
        (folder / "shim-allowlist.json").write_bytes((ROOT / "data/reference/shim-allowlist.json").read_bytes())
    elif shims == "a link to nothing":
        (folder / "shim-allowlist.json").symlink_to("nothing.json")
    shutil.copytree(ROOT / "data/wellknown-keys", folder.parent / "wellknown-keys")
    return folder, [WellKnownKeys.load(folder.parent / "wellknown-keys"), WellKnownKeys.load(shim_allowlist=folder / "shim-allowlist.json")]


@pytest.mark.parametrize("shims", ["whole", "missing", "a link to nothing"])
@pytest.mark.parametrize("name", ["boot-files.json", "deployments.json", "kernel-modules.json", "grub-allowlist.json", "kernel-fixes.json"])
def test_a_verifiers_own_list_is_never_replaced_by_the_default_one(tmp_path, monkeypatch, name, shims):
    """In its own folder of lists, whatever state its shim allowlist is in: a whole list counts, and a link to nothing lists nothing."""
    from tgos.policy import bootfiles, deployment, kernelfixes, kernelmodules
    monkeypatch.setattr(kernelfixes.KernelFixes, "load", classmethod(lambda cls, path: cls({}, problem=str(path) if path.exists() else f"{path} (missing)")))
    read = {"boot-files.json": bootfiles.boot_files_for, "deployments.json": deployment.deployments_for, "kernel-modules.json": kernelmodules.kernel_modules_for,
            "grub-allowlist.json": measured.grub_allowlist_for,
            "kernel-fixes.json": lambda wk: SimpleNamespace(source=kernelfixes.kernel_fixes_for(wk).problem)}[name]
    default, (folder, loaded) = ROOT / "data/reference" / name, own_lists(tmp_path, shims)
    for wk in loaded:
        assert read(wk).source.startswith(str(default)), "control: no list there"
    (folder / name).write_bytes(default.read_bytes())
    for wk in loaded:
        assert read(wk).source == str(folder / name)
    (folder / name).unlink()
    (folder / name).symlink_to("nothing.json")
    for wk in loaded:
        assert read(wk).source.startswith(str(folder / name) + " ("), read(wk).source


@pytest.mark.parametrize("shims", ["whole", "missing", "a link to nothing"])
def test_a_withdrawal_in_a_verifiers_own_list_counts(tmp_path, shims):
    """The published list still names the version. The verifier's own one withdraws it, and its shim allowlist is not whole."""
    folder, loaded = own_lists(tmp_path, shims)
    for wk in loaded:
        assert k10(raw(), wk=wk).status == PASS, "control: the published list"
    d = json.loads(LIST.read_text())
    for e in d["entries"]:
        e["withdrawn"] = "a flaw (test)"
    (folder / "boot-files.json").write_text(json.dumps(d))
    for wk in loaded:
        k = k10(raw(), wk=wk)
        assert k.status == FAIL and k.evidence["cause"] == "withdrawn", k.detail


NAMES = ["boot-files.json", "deployments.json", "kernel-modules.json", "grub-allowlist.json", "kernel-fixes.json"]


@pytest.mark.parametrize("away", ["the list", "the folder", "the folder behind a link"])
def test_an_own_list_that_goes_away_while_the_verifier_runs_is_missing(tmp_path, away):
    """Copied by removing it first, or on a disk that is unmounted: the lists of the package do not take its place, and the withdrawal in it stays
    in force. Found by a second review; it was so before D-466 too."""
    from tgos.policy.deployment import deployments_for
    from tgos.policy.kernelfixes import kernel_fixes_for
    from tgos.policy.kernelmodules import kernel_modules_for
    folder = tmp_path / "op/reference"
    shutil.copytree(ROOT / "data/reference", tmp_path / "disk/reference" if "link" in away else folder)
    shutil.copytree(ROOT / "data/wellknown-keys", tmp_path / "op/wellknown-keys")
    if "link" in away:
        folder.symlink_to(tmp_path / "disk/reference")
    lst = json.loads(LIST.read_text())
    for e in lst["entries"]:
        e["withdrawn"] = "a flaw (test)"
    (folder / "boot-files.json").write_text(json.dumps(lst))
    wk = WellKnownKeys.load(tmp_path / "op/wellknown-keys")
    assert k10(raw(), wk=wk).evidence["cause"] == "withdrawn", "control"
    whole = WellKnownKeys.load(tmp_path / "op/wellknown-keys")
    if away == "the list":
        for name in NAMES:
            (folder / name).rename(folder / f"{name}.old")
    else:
        (tmp_path / "disk" if "link" in away else folder).rename(tmp_path / "away")
    for keys in (wk, whole):                    # one that has judged before, and one that has not
        for mode in ("remote", "local"):
            c, v = local(raw(), wk=keys, mode=mode)
            assert c["K-10"].status == c["K-1"].status == FAIL and v["state"] == "not_met" and c["K-10"].evidence["cause"] == "list unreadable", c["K-10"].detail
            assert c["K-12"].status != PASS and kernel_fixes_for(keys).problem == "it is missing" and not (deployments_for(keys).entries or kernel_modules_for(keys).kernels)
    if away == "the list":                      # and back again
        for name in NAMES:
            (folder / f"{name}.old").rename(folder / name)
        assert k10(raw(), wk=wk).evidence["cause"] == "withdrawn"


@pytest.mark.parametrize("asked", [True, False], ids=["a PC asks during the outage", "no PC asks"])
def test_after_an_outage_of_its_folder_the_verifier_judges_as_before(tmp_path, asked):
    """The folder never had three of the lists, so the installed version's count for them. While nobody can look into it they are missing, as its own are; once it
    is back, they are the installed version's again. Otherwise each PC would be refused until somebody restarts the verifier."""
    op = tmp_path / "op"
    shutil.copytree(ROOT / "data/reference", op / "reference")
    shutil.copytree(ROOT / "data/wellknown-keys", op / "wellknown-keys")
    for name in ("grub-allowlist.json", "deployments.json", "kernel-modules.json"):
        (op / "reference" / name).unlink()
    wk = WellKnownKeys.load(op / "wellknown-keys")
    before = {i: c.status for i, c in local(raw(), wk=wk, mode="remote")[0].items()}
    assert before["K-1"] == before["K-10"] == PASS
    (op / "reference").rename(tmp_path / "away")
    (op / "reference").symlink_to(tmp_path / "not mounted")
    if asked:
        c, v = local(raw(), wk=wk, mode="remote")
        assert c["K-1"].status == c["K-10"].status == FAIL and v["state"] == "not_met"
    (op / "reference").unlink()
    (tmp_path / "away").rename(op / "reference")
    assert {i: c.status for i, c in local(raw(), wk=wk, mode="remote")[0].items()} == before
    (op / "reference/boot-files.json").unlink()                         # one that it had stays the one that counts
    assert k10(raw(), wk=wk, mode="remote").evidence["cause"] == "list unreadable"


def test_a_folder_of_lists_that_is_a_link_to_nothing_has_no_whole_list(tmp_path):
    """The disk is not mounted when the verifier starts: the operator's lists are missing, and nobody else's are used."""
    from tgos.policy.bootfiles import boot_files_for
    from tgos.policy.deployment import deployments_for
    from tgos.policy.kernelfixes import kernel_fixes_for
    from tgos.policy.kernelmodules import kernel_modules_for
    shutil.copytree(ROOT / "data/wellknown-keys", tmp_path / "wellknown-keys")
    wk = WellKnownKeys.load(tmp_path / "wellknown-keys")
    assert wk.shims.builds and boot_files_for(wk).entries, "control: no such folder"
    (tmp_path / "reference").symlink_to(tmp_path / "disk/reference")
    wk = WellKnownKeys.load(tmp_path / "wellknown-keys")
    assert not wk.shims.builds and k10(raw(), wk=wk).evidence["cause"] == "list unreadable"
    assert not (measured.grub_allowlist_for(wk) or deployments_for(wk).entries or kernel_modules_for(wk).kernels) and kernel_fixes_for(wk).problem == "it is missing"


@pytest.mark.parametrize("named", [".", "keys", "op/../op/wellknown-keys", "op/wellknown-keys/"])
def test_the_lists_are_found_however_the_folder_of_keys_is_named(tmp_path, monkeypatch, named):
    from tgos.policy.bootfiles import boot_files_for
    for name in ("reference", "wellknown-keys"):
        shutil.copytree(ROOT / "data" / name, tmp_path / "op" / name)
    (tmp_path / "keys").symlink_to("op/wellknown-keys")
    monkeypatch.chdir(tmp_path / "op/wellknown-keys" if named == "." else tmp_path)
    wk = WellKnownKeys.load(Path(named))
    monkeypatch.chdir(tmp_path)
    assert Path(boot_files_for(wk).source).samefile(tmp_path / "op/reference/boot-files.json") and Path(wk.shims.source).samefile(tmp_path / "op/reference/shim-allowlist.json")
    assert set(wk.own_lists) == set(NAMES)


def test_the_lists_beside_a_link_to_the_folder_of_keys_come_first(tmp_path):
    """The operator keeps the lists, and takes the keys from the installed package."""
    from tgos.policy.bootfiles import boot_files_for
    for folder in ("package", "op"):
        shutil.copytree(ROOT / "data/reference", tmp_path / folder / "reference")
    shutil.copytree(ROOT / "data/wellknown-keys", tmp_path / "package/wellknown-keys")
    (tmp_path / "op/wellknown-keys").symlink_to("../package/wellknown-keys")
    wk = WellKnownKeys.load(tmp_path / "op/wellknown-keys")
    assert Path(boot_files_for(wk).source) == tmp_path / "op/reference/boot-files.json" and Path(wk.shims.source).parent == tmp_path / "op/reference"


def test_the_earliest_day_of_any_installed_list_counts_for_an_initrd_too(tmp_path):
    """D-331's day, as the one of a GRUB build (D-332): the running version's own list, first in the union, had the last word."""
    from tgos.policy.bootfiles import BootFilesList

    def dated(day: str) -> BootFilesList:
        (tmp_path / day).mkdir(exist_ok=True)
        return list_with(tmp_path / day, lambda e: [x.update(report_refusal={**x["report_refusal"], "from": day}) for x in e if x.get("report_refusal")])
    early, late = dated("2027-02-01"), dated("2027-03-01")
    for lists, day in (([late], "2027-03-01"), ([early], "2027-02-01"), ([late, early], "2027-02-01"), ([early, late], "2027-02-01")):
        wk = WellKnownKeys.load()
        wk.bootfiles = BootFilesList.union(lists)
        k = k10(raw(), wk=wk)
        assert k.status == PASS and k.evidence["matched"]["report_refusal"]["from"] == day


def test_keys_without_a_folder_of_lists_use_the_shim_allowlists(tmp_path):
    """A caller that puts `wk` together itself: the lists beside its shim allowlist count, as they always did."""
    from tgos.policy.bootfiles import boot_files_for
    from tgos.policy.wellknown import ShimAllowlist
    folder, _ = own_lists(tmp_path, "whole")
    (folder / "boot-files.json").write_bytes(LIST.read_bytes())
    default = WellKnownKeys.load()
    for wk in (WellKnownKeys(default.keys, ShimAllowlist.load(folder / "shim-allowlist.json")), default):
        wk.shims = ShimAllowlist.load(folder / "shim-allowlist.json")
        assert boot_files_for(wk).source == str(folder / "boot-files.json")


@pytest.mark.parametrize("key", ["report_refusals", "reportrefusal", "refusal", "report_refussal"])
def test_a_refusal_that_nobody_would_read_costs_the_entry(tmp_path, key):
    """D-331's day from which on an entry is refused: under another key it would never come."""
    from tgos.policy.bootfiles import BootFilesList
    lst = list_with(tmp_path, lambda e: [x.update({key: x.pop("report_refusal")}) for x in e if x.get("report_refusal")])
    assert lst.skipped and all(f"the key '{key}'" in s for s in lst.skipped) and len(lst.skipped) == sum(e.report_refusal is not None for e in BootFilesList.load(LIST).entries)
    assert lst.entries and not any(e.report_refusal for e in lst.entries)


@pytest.mark.parametrize("text", ["[]", "null", "7", '"boot files"'])
def test_the_tool_says_that_a_file_is_no_list(tmp_path, text):
    p = tmp_path / "boot-files.json"
    p.write_text(text)
    r = tool(ROOT / "tools" / "bootfiles.py", "--file", p, "verify")
    assert r.returncode == 1 and "not a tgos-boot-files/1 file" in r.stderr and "Traceback" not in r.stderr, r.stderr


def test_a_log_that_proves_nothing_says_nothing_about_the_list(tmp_path, wk_copy):
    """The kernel's and GRUB's PCRs are not all bound to the TPM: that is what the row says, and no advice about a damaged list."""
    wk_copy.bootfiles = list_with(tmp_path, lambda e: e.append({"withdrawn": 7}))
    control = k10(raw(), wk=wk_copy)
    assert control.evidence["cause"] == "list unreadable", control.detail
    k = k10(raw(), wk=wk_copy, bound=set(REQUIRED_BOUND_PCRS) - {9})
    assert k.status != PASS and not k.evidence.get("cause") and "list" not in k.remediation, (k.detail, k.remediation)


def test_what_cannot_be_a_withdrawal_costs_no_other_entry_its_pass(tmp_path, wk_copy):
    """The other side: an entry that cannot be read and withdraws nothing, a key that a later version may bring, and a list that is
    not there refuse no kernel that another entry names."""
    from tgos.policy.bootfiles import BootFilesList
    harmless = [lambda e: e.append({**e[0], "initrd": []}), lambda e: e.append({**e[0], "releases": 1, "withdrawn": ""}),
                lambda e: e.append({k: v for k, v in e[0].items() if k != "withdrawn"} | {"image": 3}),
                lambda e: [x.update(with_drivers="none", drawn_by="a later version", published="2027-01-01", superseded_by="") for x in e]]
    for change in harmless:
        wk_copy.bootfiles = list_with(tmp_path, change)
        assert not (wk_copy.bootfiles.refused or wk_copy.bootfiles.unusable), wk_copy.bootfiles.skipped
        assert k10(raw(), wk=wk_copy).status == PASS
    wk_copy.bootfiles = BootFilesList.union([BootFilesList.load(LIST), BootFilesList.load(tmp_path / "none" / "boot-files.json")])
    assert k10(raw(), wk=wk_copy).status == PASS


def test_control_the_published_list_has_only_keys_that_the_reader_knows():
    known = {"image", "kernel_version", "base", "published_images", "vmlinuz_sha256", "vmlinuz_authenticode_sha256", "vmlinuz_size", "initrd",
             "releases", "withdrawn", "pins_deployment", "records_state", "report_refusal"}
    data = json.loads(LIST.read_text())
    assert set(data) == {"format", "description", "entries"} and all(set(e) <= known for e in data["entries"])
    assert all(set(f) <= {"path", "sha256", "size"} for e in data["entries"] for f in e["initrd"])
    assert data["format"] == "tgos-boot-files/1"                    # never another name in this file: an older version refuses its start then


def test_the_build_and_the_tool_stop_at_a_withdrawal_that_cannot_be_read(tmp_path):
    from tgos.policy.bootfiles import check_image_root, own_initramfs_entries
    root, entry = fake_root(tmp_path / "root")
    listed_, broken = dict(entry), {**entry, "withdrawn": 7}
    (tmp_path / "l.json").write_text(json.dumps({"format": "tgos-boot-files/1", "entries": [listed_, broken]}))
    from tgos.policy.bootfiles import BootFilesList
    lst = BootFilesList.load(tmp_path / "l.json")
    problems = check_image_root(root, "tgos", lst)
    assert len(problems) == 1 and "may withdraw it and cannot be read" in problems[0], problems
    other = {**listed_, "initrd": [{"sha256": "11" * 32}]}
    (tmp_path / "l.json").write_text(json.dumps({"format": "tgos-boot-files/1", "entries": [other, broken]}))
    assert own_initramfs_entries(root, "tgos", BootFilesList.load(tmp_path / "l.json"), "base", "9") == []
    r = subprocess.run([sys.executable, "-I", str(ROOT / "tools" / "bootfiles.py"), "--file", str(tmp_path / "l.json"), "verify"],
                       capture_output=True, text=True)
    assert r.returncode != 0 and "'withdrawn' is missing or not a short string" in r.stdout + r.stderr, r.stdout + r.stderr


def test_the_verifier_says_at_its_start_what_it_cannot_read(tmp_path, monkeypatch, capsys):
    from tgos import cli
    from tgos.verifier import service
    copy = shutil.copytree(ROOT / "data", tmp_path / "data", ignore=shutil.ignore_patterns("tpm-roots")) / "reference"
    served = []
    monkeypatch.setattr(service, "serve", lambda *a: served.append(a))

    def start(exit_code: int = 0) -> str:
        served.clear()
        assert cli.main(["verifier", "--state", str(tmp_path / "state"), "--wellknown", str(copy.parent / "wellknown-keys")]) == exit_code
        assert len(served) == (exit_code == 0)
        return capsys.readouterr().out

    whole = start()
    assert f"list of published start files boot-files.json ({ENTRIES} entries" in whole and f"newest release {NEWEST}" in whole and "cannot be read" not in whole
    assert f"read from {copy}/boot-files.json" in whole and "NO PC passes" not in whole
    assert [ln for ln in whole.splitlines() if "read once" in ln] == [ln for ln in whole.splitlines() if "list of first boot loaders (shim)" in ln] != []
    list_with(copy, withdrawn_beside({"withdrawn": 7}))
    out = start()
    assert f"cannot be read: boot-files.json entry {ENTRIES}: 'withdrawn'" in out and "may withdraw are refused until it is repaired" in out and "NO PC passes" not in out
    list_with(copy, lambda e: e.append(None))
    assert "NO PC passes until the list is repaired" in start()
    (copy / "boot-files.json").write_text('{"format": "tgos-boot-files/1", "entries": []}')
    assert "that list names no start files, so NO PC passes until there is a whole one" in start()
    assert f"list of GRUB builds: " in whole and f"read from {copy}/grub-allowlist.json" in whole and f"read from {copy}/shim-allowlist.json" in whole
    shims = (copy / "shim-allowlist.json").read_bytes()
    (copy / "shim-allowlist.json").unlink()
    (copy / "shim-allowlist.json").symlink_to("nothing.json")
    # This list is read once, so a verifier without it would refuse every PC for as long as it runs. It ends, and a service manager tries again.
    assert f"list of first boot loaders (shim): 0, read from {copy}/shim-allowlist.json (missing), so NO PC passes" in start(2)
    (copy / "nothing.json").write_bytes(shims)                                                  # the share is there again
    assert "NO PC passes until there is a whole one" in start() and served
    (copy / "nothing.json").unlink()
    copy.rename(tmp_path / "share")
    copy.symlink_to("nothing")                                                                  # the whole folder
    assert "list of first boot loaders (shim): 0" in start(2)
    copy.unlink()
    (tmp_path / "share").rename(copy)
    (copy / "shim-allowlist.json").unlink()
    (copy / "shim-allowlist.json").write_bytes(shims)
    note = f"[verifier] not in {copy}, so this installed version's own count: "
    assert note not in whole
    (copy / "deployments.json").unlink()
    assert note + "deployments.json\n" in start()
    copy.rename(tmp_path / "put aside")
    out = start()
    assert note + "shim-allowlist.json, " + ", ".join(NAMES[:1] + NAMES[3:4] + NAMES[1:3] + NAMES[4:]) in out and f"read from {ROOT}/data/reference/boot-files.json" in out


# --- what K-10 says when the list does not name the start files, or withdraws them (D-467, E-912) ----------------------
def test_a_verifier_with_an_older_list_says_that_the_list_may_be_older(tmp_path, wk_copy, vfy):  # noqa: F811
    """0.1.9 brought a new initrd for 0.1.8's kernel. Here the list ends one release earlier than the PC's."""
    wk_copy.bootfiles = list_with(tmp_path, lambda e: e.__setitem__(slice(None), [
        {**x, "releases": ["0.1.5"], "initrd": [{"sha256": OTHER}]} if x["kernel_version"].startswith("7.3.5") else x for x in e[:2]]))
    k = k10(raw(), wk=wk_copy, mode="remote")
    assert k.status == FAIL and "the newest release it names is 0.1.5" in k.detail and "a release that this list does not name yet" in k.detail
    assert "cannot tell which" in k.detail and "was exchanged or built on this PC" not in k.detail, k.detail
    assert k.remediation.startswith("A verifier whose list is older than the PC's release has to update its TGOS package")
    assert k.evidence["cause"] == "not listed" and k.evidence["newest_release"] == "0.1.5"
    wk_copy.bootfiles = list_with(tmp_path, lambda e: e.__setitem__(slice(None), e[2:4]))              # and the kernel is not named either
    k = k10(raw(), wk=wk_copy, mode="remote")
    assert "newest release it names is 0.1.8" in k.detail and "or it runs another kernel" in k.detail and k.evidence["cause"] == "not listed"


def test_a_verifier_that_does_not_know_a_newer_shim_says_that_its_list_may_be_older(wk_copy, monkeypatch):
    """The same for shim, which K-1 names alone. Where something else is wrong too, the advice is about the PC. On the PC itself the list is an older version's."""
    from tgos import whygame
    from tgos.dashboard import simple
    from tgos.policy.wellknown import ShimAllowlist
    log, whole = raw(V018), wk_copy.shims
    wk_copy.shims = ShimAllowlist([b for b in whole.builds if bytes.fromhex(b.authenticode_sha256) not in log], "an older list")
    assert 0 < len(wk_copy.shims) < len(whole), "control"
    c, v = local(log, vec=V018, wk=wk_copy, mode="remote")
    fix = c["K-1"].remediation
    assert c["K-1"].status == FAIL and v["state"] == "not_met" and c["MB-2"].status == c["K-10"].status == "pass"
    assert fix.startswith("A verifier whose list is older than the PC's release has to update its TGOS package (data/reference/shim-allowlist.json) and start the verifier again first."), fix
    assert "Boot the distribution-signed kernel" in fix
    said, known = simple.advice(fix)
    assert known and said.startswith("The service that checked this PC doesn't know this boot program."), said
    checked = whygame.Checks([], ["K-1"], [], {"K-1": fix}, "")
    assert whygame.failed_name(checked, "K-1") == simple._finding("K-1", checked, {}).title == whygame.LOADER_UNKNOWN
    at_home = local(log, vec=V018, wk=wk_copy)[0]["K-1"]
    fix = at_home.remediation
    assert at_home.status == FAIL and fix.startswith("After a return to an older version the EFI partition can hold a newer shim") and "If this PC did not go back" in fix and "Boot the distribution-signed kernel" in fix, fix
    said, known = simple.advice(fix)
    assert known and said.startswith("This can happen after you go back to an older version. Start the newest installed version again"), said
    checked = whygame.Checks([], ["K-1"], [], {"K-1": fix}, "")
    assert whygame.failed_name(checked, "K-1") == simple._finding("K-1", checked, {}).title == whygame.LOADER_UNKNOWN
    real = measured.interpret

    def changed(change, mode="remote"):
        def interpret(*a, **kw):
            mb = real(*a, **kw)
            change(mb)
            return mb
        monkeypatch.setattr(measured, "interpret", interpret)
        return local(log, vec=V018, wk=wk_copy, mode=mode)[0]["K-1"].remediation
    for mode in ("remote", "local"):
        assert changed(lambda mb: setattr(mb, "secure_boot", False), mode).startswith("Boot the distribution-signed kernel")
    wk_copy.shims = whole                                                # the list knows this PC's shim, and something ran before it
    before = changed(lambda mb: mb.boot_apps.insert(0, dataclasses.replace(mb.boot_apps[0], sha256="00" * 32)))
    assert "verifier" not in before.split(".")[0], before


def test_a_verifier_that_does_not_know_a_newer_grub_does_not_speak_of_the_start_files(wk_copy):
    """A newer release can bring a newer GRUB. K-1 names it, and K-10 has compared nothing: no word about an initramfs built on the PC."""
    published = measured.GrubAllowlist.load(measured.DEFAULT_GRUB_ALLOWLIST)._by_digest
    wk_copy.grubs = measured.GrubAllowlist([b for d, b in published.items() if bytes.fromhex(d) not in raw(V018)], "an older list")
    assert 0 < len(wk_copy.grubs) < len(published), "control"
    c, v = local(raw(V018), vec=V018, wk=wk_copy, mode="remote")
    k = c["K-10"]
    assert k.status == FAIL and k.evidence["cause"] == "no kernel" and v["state"] == "not_met", k.detail
    assert "MB-2 and K-1 say" in k.remediation and "initramfs" not in k.remediation and c["K-1"].status == FAIL
    from tgos import whygame
    from tgos.dashboard import simple
    for i in ("MB-2", "K-1"):
        assert c[i].remediation.startswith("A verifier whose list is older than the PC's release has to update its TGOS package (data/reference/grub-allowlist.json) first."), c[i].remediation
        assert "A remote verifier needs the build in its" in c[i].remediation
        said, whole = simple.advice(c[i].remediation)
        assert whole and said.startswith("The service that checked this PC doesn't know this boot program."), said
        checked = whygame.Checks([], [i], [], {i: c[i].remediation}, "")
        assert whygame.failed_name(checked, i) == simple._finding(i, checked, {}).title == whygame.LOADER_UNKNOWN
    c, _v = local(raw(V018), vec=V018, wk=wk_copy)                       # the PC's own list, which its update brings
    for i in ("MB-2", "K-1"):
        assert c[i].status == FAIL and c[i].remediation.startswith("The ESP holds a GRUB build"), c[i].remediation


@pytest.mark.parametrize("mode", ["remote", "local"])
def test_a_kernel_that_was_signed_again_is_a_release_that_the_list_may_not_know(wk_copy, mode):
    """The signature is no part of the Authenticode digest, so a verifier with an older list knows the kernel and not its file."""
    k = k10(redigest(raw(), KERNEL_EV, OTHER), wk=wk_copy, mode=mode)
    assert k.status == FAIL and "PCR 9 holds no measurement of the kernel file of" in k.detail
    older = "a release that this list does not name yet, with the same kernel signed again; the newest release it names is" in k.detail
    assert older == (k.evidence["cause"] == "not listed") == k.remediation.startswith("A verifier whose list is older") == (mode == "remote"), k.detail


def test_control_the_pcs_own_list_names_what_is_installed_so_the_file_was_changed(wk_copy):
    k = k10(redigest(raw(), INITRD_EV, OTHER))
    assert "was exchanged or built on this PC" in k.detail and "A verifier whose list is older" not in k.remediation
    assert "newest release" not in k.detail                                 # its installed version is newer, and stands there as an image build


PHRASES = ("P_REVOKED", "P_DBX_MISSING", "P_PRESHIM", "P_MOKMANAGER", "P_GRUB_ROLLBACK", "P_NO_LIST", "P_DIRECT")


@pytest.mark.parametrize("phrase", PHRASES)
@pytest.mark.parametrize("which", ["another program", "GRUB"])
def test_a_path_in_the_log_does_not_choose_the_advice(wk_copy, phrase, which):
    """The PC itself writes the path, and TGOS's words can stand in it."""
    mb = measured.interpret(tcg.parse(raw(V018)), shims=wk_copy.shims)
    published = measured.GrubAllowlist.load(measured.DEFAULT_GRUB_ALLOWLIST)._by_digest
    wk_copy.grubs = measured.GrubAllowlist([b for d, b in published.items() if d != mb.boot_apps[1].sha256], "an older list")
    end = "/other.efi" if which == "another program" else "/grubx64.efi"

    def said(path: str) -> list[str]:
        mb.boot_apps[1] = dataclasses.replace(mb.boot_apps[1], path=path)
        c = {c.id: c for c in evaluate(mb, RuntimeState(), wk_copy, EvalContext(mode="local", log_bound=True))}
        assert all(c[i].status == FAIL and measured.logged(mb.boot_apps[1]) in c[i].detail for i in ("K-1", "MB-2")), c["K-1"].detail
        return [c[i].remediation for i in ("K-1", "MB-2")]
    plain = said("/EFI/fedora" + end)
    assert plain[0].startswith("Boot TGOS through its boot menu" if which == "another program" else "The ESP holds a GRUB build"), plain
    for odd in (getattr(measured, phrase), f"') {getattr(measured, phrase)} ('", f"') {getattr(measured, phrase)} (logged as '"):
        assert said(f"/EFI/{odd}{end}") == plain, odd


def test_a_withdrawn_version_is_named_as_the_pcs_own_and_the_advice_is_to_update(tmp_path, wk_copy):
    """Two releases share a kernel (0.1.8 and 0.1.9 today). The withdrawal counts for both, and the text names the PC's."""
    from tgos.dashboard import simple
    for change in (lambda e: [x.update(withdrawn="a flaw (test)") for x in e if x["kernel_version"].startswith("7.3.6")],
                   lambda e: [x.update(withdrawn="a flaw (test)") for x in e if x["releases"] == ["0.1.9"]]):
        wk_copy.bootfiles = list_with(tmp_path, change)
        k = k10(raw(V018), vec=V018, wk=wk_copy)
        assert k.status == FAIL and "the kernel of tgos 7.3.6-ogc4.1.fc45.x86_64 (0.1.8) was withdrawn: a flaw (test)" in k.detail, k.detail
        assert k.remediation.startswith("This version of TGOS was withdrawn. Install the TGOS update and restart.") and k.evidence["cause"] == "withdrawn"
        said, whole = simple.advice(k.remediation)
        assert whole and said.startswith("Install TGOS updates, then restart. If you went back") and "ujust tgos-updates status" in said
    at = next(e.index for e in tcg.parse(raw(V018)).events if e.pcr == 9 and e.digests.get("sha256") == bytes.fromhex(INITRD_736))
    unknown = redigest(raw(V018), at, OTHER)
    assert "the kernel of 7.3.6-ogc4.1.fc45.x86_64 was withdrawn" in k10(unknown, vec=V018, wk=wk_copy).detail


# =========================================================================================================================
# 4. The remote verifier: its own copy, the real Verifier
# =========================================================================================================================
def test_the_verifier_refuses_an_exchanged_initrd(vfy):  # noqa: F811
    """Roadmap task 6's test, end to end: the REAL Verifier, a TPM whose PCRs are the replay of the log, IMA's seal
    intact. Only K-10 tells the exchanged initrd apart."""
    good = honest(vfy, PROT, raw())
    gc = {c["id"]: c for c in good["checks"]}
    gv = good["verdicts"]["eac_linux_v2_platform_requirements"]
    assert gc["K-10"]["status"] == PASS and "K-10" not in gv["failing"], gc["K-10"]
    bad = honest(vfy, PROT, redigest(raw(), INITRD_EV, OTHER))
    bc = {c["id"]: c for c in bad["checks"]}
    bv = bad["verdicts"]["eac_linux_v2_platform_requirements"]
    assert bc["K-10"]["status"] == FAIL and "or the initrd was exchanged or built on the PC" in bc["K-10"]["detail"], bc["K-10"]
    assert bv["state"] == "not_met" and bv["failing"] == sorted(set(gv["failing"]) | {"K-10"}), (gv, bv)


def test_the_verifier_reads_its_own_list(vfy):  # noqa: F811
    """The evidence carries no list; the verifier reads its own data/reference/boot-files.json (or the copy next to its
    shim allowlist)."""
    from tgos.policy import bootfiles
    assert bootfiles.boot_files_for(vfy[1].wk).source == str(LIST.resolve())


def test_a_verifier_deployment_uses_the_list_next_to_its_shim_allowlist(tmp_path):
    from tgos.policy import bootfiles
    from tgos.policy.wellknown import ShimAllowlist
    (tmp_path / "shim-allowlist.json").write_text((ROOT / "data/reference/shim-allowlist.json").read_text())
    data = json.loads(LIST.read_text())
    data["entries"] = data["entries"][2:]                          # this verifier does not know 0.1.6 and 0.1.7
    (tmp_path / "boot-files.json").write_text(json.dumps(data))
    wk = WellKnownKeys.load()
    wk.shims = ShimAllowlist.load(tmp_path / "shim-allowlist.json")
    lst = bootfiles.boot_files_for(wk)
    assert lst.source == str(tmp_path / "boot-files.json") and len(lst) == ENTRIES - 2
    k = k10(raw(), wk=wk)
    assert k.status == FAIL and "not the kernel of a published TGOS release" in k.detail, k.detail


# =========================================================================================================================
# 5. Local appraisal after a rollback: every installed deployment's list counts
# =========================================================================================================================
def test_local_appraisal_adds_every_deployments_list(tmp_path, monkeypatch):
    from tgos.policy import bootfiles
    booted = tmp_path / "ostree-booted"
    deploy = tmp_path / "ostree" / "deploy"
    older = deploy / "default" / "deploy" / ("a" * 64 + ".0") / bootfiles.DEPLOYMENT_BOOT_FILES
    older.parent.mkdir(parents=True)
    data = json.loads(LIST.read_text())
    only = dict(data, entries=[dict(data["entries"][0], kernel_version="7.3.4-old.fc45.x86_64",
                                    vmlinuz_authenticode_sha256="11" * 32, releases=["0.1.5"])])
    older.write_text(json.dumps(only))
    monkeypatch.setattr(bootfiles, "OSTREE_DEPLOY_ROOT", deploy)
    monkeypatch.setattr(bootfiles, "OSTREE_BOOTED", booted)
    assert len(bootfiles.boot_files_for(WellKnownKeys.load())) == ENTRIES              # not an ostree boot: the default only
    booted.write_text("")
    lst = bootfiles.boot_files_for(WellKnownKeys.load())
    assert len(lst) == ENTRIES + 1 and any(e.releases == ("0.1.5",) for e in lst.entries), lst.source


# =========================================================================================================================
# 6. The build's gate and the tool
# =========================================================================================================================
KERNEL_CONFIG = ROOT / "tests/fixtures/kernel-config/7.3.6-ogc4.1.fc45.x86_64.lines"


def fake_initramfs(note: str = "initramfs") -> bytes:
    """An initramfs that can be read and records nothing (D-331): one file, uncompressed."""
    from test_initramfs_contents import newc
    return newc([("note", 0o100644, note.encode())])


def fake_root(tmp_path: Path, kver: str = "7.9.9-test.fc45.x86_64", initrd: bytes = fake_initramfs()) -> tuple[Path, dict]:
    """An image root with one kernel: a small bzImage that carries the config fixture inside (E-371), the same config
    file next to it (E-254), and an initramfs; and its list entry."""
    d = tmp_path / "root" / "usr/lib/modules" / kver
    d.mkdir(parents=True)
    (d / "initramfs.img").write_bytes(initrd)
    entry = {"image": "tgos", "kernel_version": kver, "base": "test",
             "initrd": [{"sha256": hashlib.sha256(initrd).hexdigest(), "size": len(initrd)}], "releases": ["9.9.9"],
             "published_images": [], "withdrawn": ""}
    write_kernel(tmp_path / "root", entry, KERNEL_CONFIG.read_bytes())
    return tmp_path / "root", entry


def write_kernel(root: Path, entry: dict, config: bytes | str, vmlinuz: bytes | None = None) -> None:
    """Give the image root's kernel this config file and a vmlinuz that carries the same config inside (or `vmlinuz`),
    and its digests to `entry`: a kernel built with that config."""
    from kernel_image import bzimage
    from tgos.policy.authenticode import authenticode_digest
    config = config.encode() if isinstance(config, str) else config
    d = root / "usr/lib/modules" / entry["kernel_version"]
    pe = bzimage(config) if vmlinuz is None else vmlinuz
    (d / "vmlinuz").write_bytes(pe)
    (d / "config").write_bytes(config)
    entry.update(vmlinuz_sha256=hashlib.sha256(pe).hexdigest(), vmlinuz_authenticode_sha256=authenticode_digest(pe).hex(),
                 vmlinuz_size=len(pe))


def ref(entries: list[dict]):
    from tgos.policy.bootfiles import BootFilesList, _entry
    return BootFilesList([_entry(e) for e in entries], "test list")


def test_the_gate_passes_an_image_whose_files_are_listed(tmp_path):
    from tgos.policy.bootfiles import check_image_root
    root, entry = fake_root(tmp_path)
    assert check_image_root(root, "tgos", ref([entry])) == []


@pytest.mark.parametrize("change, why", [
    (lambda e: e.update(initrd=[{"sha256": "00" * 32}]), "is not in test list"),
    (lambda e: e.update(vmlinuz_sha256="00" * 32), "is not in test list"),
    (lambda e: e.update(vmlinuz_authenticode_sha256="00" * 32), "is not in test list"),
    (lambda e: e.update(image="tgos-nvidia"), "is not in test list"),
    (lambda e: e.update(kernel_version="7.9.8-test.fc45.x86_64"), "is not in test list"),
    (lambda e: e.update(withdrawn="test reason"), "was withdrawn: test reason"),
], ids=["initrd", "kernel-file", "authenticode", "variant", "version", "withdrawn"])
def test_the_gate_stops_an_image_whose_files_are_not_listed(tmp_path, change, why):
    from tgos.policy.bootfiles import check_image_root
    root, entry = fake_root(tmp_path)
    change(entry)
    problems = check_image_root(root, "tgos", ref([entry]))
    assert len(problems) == 1 and why in problems[0], problems


def test_the_gate_stops_an_image_without_a_kernel(tmp_path):
    from tgos.policy.bootfiles import check_image_root
    (tmp_path / "usr/lib/modules/7.9.9").mkdir(parents=True)
    assert "no /usr/lib/modules/<version>/ with vmlinuz and initramfs.img" in check_image_root(tmp_path, "tgos", ref([]))[0]


def test_the_build_runs_the_gate():
    text = (ROOT / "image/build/build.sh").read_text()
    gate = text[text.index("# --- 8b. "):text.index("# --- 9. ")]
    assert "check_image_root" in gate and "boot-files.json" in gate and "boot-files.txt" in gate, gate
    assert 'IMAGES[os.environ["TGOS_VARIANT"]]' in gate and "listed.skipped" in gate, gate
    assert "sys.exit(1 if problems else 0)" in gate and "set -xeuo pipefail" in text, gate     # tee keeps the exit code


def gate_of_the_build(tmp_path: Path, root: Path, listed: str, beside: str | None):
    """The two Python programs of section 8b, cut out of build.sh as they are, on an image root; only the three places of the real root are replaced."""
    text = (ROOT / "image/build/build.sh").read_text()
    gate = text[text.index("# --- 8b. "):text.index("# --- 9. ")]
    programs = re.findall(r"python3 -I -B - <<'PY'[^\n]*\n(.*?)\nPY\n", gate, re.S)
    assert len(programs) == 2, len(programs)
    reference = tmp_path / "reference"
    reference.mkdir(exist_ok=True)
    (reference / "boot-files.json").write_text(listed)
    (reference / "base-kernels.json").unlink(missing_ok=True)
    if beside is not None:
        (reference / "base-kernels.json").write_text(beside)
    init = root / "usr/lib/systemd/systemd"                          # what init_link_problems() asks of a system
    init.parent.mkdir(parents=True, exist_ok=True)
    init.touch()
    for link, to in (("usr/sbin", "bin"), ("sbin", "usr/bin"), ("usr/bin/init", "../lib/systemd/systemd")):
        if not (root / link).is_symlink():
            (root / link).parent.mkdir(parents=True, exist_ok=True)
            (root / link).symlink_to(to)
    done = []
    for program in programs:
        for real, here in (('Path("/")', f"Path({str(root)!r})"), ("/usr/lib/tgos/src", str(ROOT / "src")), ("/usr/lib/tgos/data/reference/", f"{reference}/")):
            assert real in program, real
            program = program.replace(real, here)
        done.append(subprocess.run([sys.executable, "-I", "-B", "-"], input=program, capture_output=True, text=True,
                                   env={"TGOS_VARIANT": "desktop", "BASE_IMAGE": "the base", "TGOS_IMAGE_VERSION": "9.9.9"}))
    return done, json.loads((reference / "boot-files.json").read_text())["entries"]


def test_the_builds_own_gate_takes_a_named_kernel_and_stops_on_a_fault(tmp_path):
    """D-572. The two programs of build.sh themselves: a kernel that nothing names stops the build, one that base-kernels.json names passes and the report says so, and a fault of that file stops the
    build also where the list holds the kernel. Taking the name out is also the way to refuse a kernel that only developer builds have had: it has no entry to withdraw."""
    root, entry = fake_root(tmp_path)
    kernel = {k: entry[k] for k in ("image", "kernel_version", "vmlinuz_sha256", "vmlinuz_authenticode_sha256", "vmlinuz_size")} | {"base": "the base"}
    empty = json.dumps({"format": "tgos-boot-files/1", "entries": []})
    listed = json.dumps({"format": "tgos-boot-files/1", "entries": [entry]})
    named = json.dumps({"format": "tgos-base-kernels/1", "description": "", "kernels": [kernel]})
    none = json.dumps({"format": "tgos-base-kernels/1", "kernels": []})

    (first, gate), entries = gate_of_the_build(tmp_path, root, empty, named)
    assert first.returncode == 0 and "the image's own list gets" in first.stdout, first.stderr
    assert gate.returncode == 0 and "kernel named by base-kernels.json (D-572)" in gate.stdout, gate.stdout + gate.stderr
    assert gate.stdout.splitlines()[-1].endswith("boot-files.json; 0 problems") and [e["releases"] for e in entries] == [["image build 9.9.9"]]
    for beside in (None, none, named.replace(entry["vmlinuz_sha256"], "0" * 64)):
        (first, gate), entries = gate_of_the_build(tmp_path, root, empty, beside)
        assert first.returncode == 0 and entries == [] and gate.returncode == 1 and "for a new base run tools/new-base.py" in gate.stderr, gate.stderr
    for beside in (None, none):
        (first, gate), entries = gate_of_the_build(tmp_path, root, listed, beside)
        assert gate.returncode == 0 and "base-kernels.json" not in gate.stdout and entries == [entry], gate.stderr
    (first, gate), entries = gate_of_the_build(tmp_path, root, listed, "{")
    assert gate.returncode == 1 and "base-kernels.json: JSONDecodeError" in gate.stderr and gate.stdout.rstrip().endswith("1 problems"), gate.stderr


@pytest.mark.parametrize("change, taken", [({}, 1), ({"kernel_version": "7.9.8-test.fc45.x86_64"}, 0), ({"vmlinuz_sha256": "33" * 32}, 0),
                                           ({"vmlinuz_authenticode_sha256": "44" * 32}, 0), ({"vmlinuz_size": 1}, 0), ({"image": "tgos-nvidia"}, 0)])
def test_the_build_takes_only_the_very_kernel_that_is_named(tmp_path, change, taken):
    """D-572: the edition, the version, both digests and the size. One of them alone is another kernel; a kernel that was signed again keeps its Authenticode digest."""
    from tgos.policy.bootfiles import BaseKernel, own_initramfs_entries
    root, entry = fake_root(tmp_path)
    named = BaseKernel(**{k: entry[k] for k in ("image", "kernel_version", "vmlinuz_sha256", "vmlinuz_authenticode_sha256", "vmlinuz_size")} | change)
    assert len(own_initramfs_entries(root, "tgos", ref([]), "base", "9.9.9", base_kernels=[named])) == taken


def test_the_tool_reads_an_image_root_and_adds_it(tmp_path):
    root, entry = fake_root(tmp_path)
    lst = tmp_path / "list.json"
    lst.write_text(json.dumps({"format": "tgos-boot-files/1", "entries": []}))
    tool = [sys.executable, "-I", str(ROOT / "tools/bootfiles.py"), "--file", str(lst)]
    r = subprocess.run(tool + ["read", "--root", str(root)], capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
    got = json.loads(r.stdout)[0]
    assert got["vmlinuz_authenticode_sha256"] == entry["vmlinuz_authenticode_sha256"], got
    args = ["add", "--image", "tgos", "--base", "ghcr.io/ublue-os/bazzite@sha256:" + "0" * 64, "--root", str(root)]
    r = subprocess.run(tool + args + ["--release", "9.9.9"], capture_output=True, text=True)
    assert r.returncode == 0 and "new entry" in r.stdout, r.stdout + r.stderr
    r = subprocess.run(tool + args + ["--release", "9.9.10"], capture_output=True, text=True)
    assert r.returncode == 0 and "release 9.9.10 added" in r.stdout, r.stdout + r.stderr
    from tgos.policy.bootfiles import BootFilesList, check_image_root
    written = BootFilesList.load(lst)
    assert len(written) == 1 and written.entries[0].releases == ("9.9.9", "9.9.10")
    assert check_image_root(root, "tgos", written) == []


def test_a_new_base_with_a_kernel_that_is_listed_adds_nothing(tmp_path):
    """D-571, the step of tools/new-base.py. A newer base with the same kernel carries an initramfs of Bazzite's making, the same file
    or a new one (45.20261228 kept the file of 45.20261221); it is none of TGOS, and the build needs the kernel only. A kernel that is
    new still gets its entry."""
    root, _ = fake_root(tmp_path)
    lst = tmp_path / "list.json"
    lst.write_text(json.dumps({"format": "tgos-boot-files/1", "entries": []}))
    tool = [sys.executable, "-I", str(ROOT / "tools/bootfiles.py"), "--file", str(lst), "add", "--image", "tgos", "--base",
            "ghcr.io/ublue-os/bazzite@sha256:" + "0" * 64, "--only-a-new-kernel"]
    r = subprocess.run([a for a in tool if a != "--only-a-new-kernel"] + ["--root", str(root), "--release", "9.9.9"], capture_output=True, text=True)
    assert r.returncode == 0 and "new entry" in r.stdout, r.stdout + r.stderr          # as a release adds it, from its published image
    (tmp_path / "later").mkdir()
    later, _ = fake_root(tmp_path / "later", initrd=fake_initramfs("the same kernel in a later base"))
    r = subprocess.run(tool + ["--root", str(later), "--release", "9.9.10"], capture_output=True, text=True)
    assert r.returncode == 0 and "the list holds this kernel already (for 9.9.9); nothing added" in r.stdout, r.stdout + r.stderr
    r = subprocess.run(tool + ["--root", str(root), "--release", "9.9.10"], capture_output=True, text=True)
    assert r.returncode == 0 and "nothing added" in r.stdout, r.stdout + r.stderr          # not even the name of the version
    from tgos.policy.bootfiles import BootFilesList, own_initramfs_entries
    written = BootFilesList.load(lst)
    assert len(written) == 1 and written.entries[0].releases == ("9.9.9",)
    assert [e["releases"] for e in own_initramfs_entries(later, "tgos", written, "base", "9.9.10")] == [["image build 9.9.10"]]
    r = subprocess.run([a for a in tool if a != "--only-a-new-kernel"] + ["--root", str(later), "--release", "9.9.10"], capture_output=True, text=True)
    assert r.returncode == 0 and "new entry" in r.stdout and len(BootFilesList.load(lst)) == 2, r.stdout + r.stderr
    assert not (tmp_path / "base-kernels.json").exists()          # nothing of this needed the kernels of the bases (D-572)


def new_base_tool(lst: Path, image: str = "tgos") -> list[str]:
    return [sys.executable, "-I", str(ROOT / "tools/bootfiles.py"), "--file", str(lst), "add", "--image", image, "--base",
            "ghcr.io/ublue-os/bazzite@sha256:" + "0" * 64, "--only-a-new-kernel", "--release", "9.9.9"]


def test_a_new_base_with_a_new_kernel_is_named_beside_the_list(tmp_path):
    """D-572 (KI-725). A base with a kernel that no version of TGOS has had: the list gets no entry, because the only initramfs there
    is, is the base's own (D-571). The kernel is named in base-kernels.json, and with that the build names its own initramfs. No judge
    reads that file. At the release the list gets the kernel with TGOS's initramfs, and the name beside the list goes."""
    from tgos.policy.bootfiles import BootFilesList, check_image_root, load_base_kernels, own_initramfs_entries
    root, entry = fake_root(tmp_path)
    lst, beside = tmp_path / "list.json", tmp_path / "base-kernels.json"
    lst.write_text(LIST.read_text())
    r = subprocess.run(new_base_tool(lst) + ["--root", str(root)], capture_output=True, text=True)
    assert r.returncode == 0 and "named in base-kernels.json for the build" in r.stdout and "new entry" not in r.stdout, r.stdout + r.stderr
    assert json.loads(lst.read_text()) == json.loads(LIST.read_text())                     # the judge's list is as it was
    named = json.loads(beside.read_text())
    assert named["format"] == "tgos-base-kernels/1" and [sorted(k) for k in named["kernels"]] == [
        ["base", "image", "kernel_version", "vmlinuz_authenticode_sha256", "vmlinuz_sha256", "vmlinuz_size"]]      # and no initramfs
    kernels, problems = load_base_kernels(beside)
    assert problems == [] and [(k.image, k.kernel_version, k.vmlinuz_sha256) for k in kernels] == [("tgos", entry["kernel_version"], entry["vmlinuz_sha256"])]
    judge = BootFilesList.load(lst)
    assert own_initramfs_entries(root, "tgos", judge, "base", "9.9.9") == []                # without the file: as before, and the build stops
    assert "is not in" in check_image_root(root, "tgos", judge)[0]
    own = own_initramfs_entries(root, "tgos", judge, "base", "9.9.9", base_kernels=kernels)
    assert [(e["releases"], e["initrd"], e["vmlinuz_sha256"]) for e in own] == [(["image build 9.9.9"], entry["initrd"], entry["vmlinuz_sha256"])]
    built = tmp_path / "built.json"                                                         # the image's own copy, as build.sh 8b writes it
    built.write_text(json.dumps({"format": "tgos-boot-files/1", "entries": own}))
    assert check_image_root(root, "tgos", BootFilesList.load(built)) == []
    assert own_initramfs_entries(root, "tgos-nvidia", judge, "base", "9.9.9", base_kernels=kernels) == []      # named for one edition only
    (tmp_path / "other").mkdir()
    other, _ = fake_root(tmp_path / "other")
    write_kernel(other, dict(entry), KERNEL_CONFIG.read_bytes() + b"# another build of the same version\n")
    assert own_initramfs_entries(other, "tgos", judge, "base", "9.9.9", base_kernels=kernels) == []            # the same version, another file
    # the file is nothing that a judge could take for its list
    assert BootFilesList.load(beside).entries == [] and BootFilesList.load(beside).unusable
    # the release: the published image's own files go into the list, and the kernel's name beside the list goes
    r = subprocess.run([a for a in new_base_tool(lst, "tgos-nvidia") if a != "--only-a-new-kernel"] + ["--root", str(root)], capture_output=True, text=True)
    assert r.returncode == 0 and "new entry" in r.stdout and "no longer names" not in r.stdout, r.stdout + r.stderr       # the other edition's
    assert len(json.loads(beside.read_text())["kernels"]) == 1
    r = subprocess.run([a for a in new_base_tool(lst) if a != "--only-a-new-kernel"] + ["--root", str(root)], capture_output=True, text=True)
    assert r.returncode == 0 and "new entry" in r.stdout and "base-kernels.json no longer names this kernel" in r.stdout, r.stdout + r.stderr
    assert json.loads(beside.read_text())["kernels"] == [] and len(json.loads(lst.read_text())["entries"]) == ENTRIES + 2
    was = beside.read_bytes()
    r = subprocess.run(new_base_tool(lst) + ["--root", str(root)], capture_output=True, text=True)       # a newer base with this kernel
    assert r.returncode == 0 and "the list holds this kernel already" in r.stdout, r.stdout + r.stderr
    assert beside.read_bytes() == was and len(json.loads(lst.read_text())["entries"]) == ENTRIES + 2


def test_each_edition_has_one_base_kernel_and_a_newer_base_takes_its_place(tmp_path):
    from tgos.policy.bootfiles import load_base_kernels
    root, _ = fake_root(tmp_path)
    (tmp_path / "newer").mkdir()
    newer, _ = fake_root(tmp_path / "newer", kver="7.9.10-test.fc45.x86_64")
    lst = tmp_path / "list.json"
    lst.write_text(LIST.read_text())
    beside = tmp_path / "base-kernels.json"
    for image, r in (("tgos", root), ("tgos-nvidia", root)):
        assert subprocess.run(new_base_tool(lst, image) + ["--root", str(r)], capture_output=True, text=True).returncode == 0
    # the same file under another version: one of the two names is wrong, and the step says so and writes nothing
    was = beside.read_bytes()
    r = subprocess.run(new_base_tool(lst, "tgos") + ["--root", str(newer)], capture_output=True, text=True)
    assert r.returncode == 1 and "share a name of the kernel and not all three" in r.stderr and "named in" not in r.stdout and beside.read_bytes() == was
    write_kernel(newer, dict(kernel_version="7.9.10-test.fc45.x86_64"), KERNEL_CONFIG.read_bytes() + b"# another build\n")
    r = subprocess.run(new_base_tool(lst, "tgos") + ["--root", str(newer)], capture_output=True, text=True)
    assert r.returncode == 0 and "no longer names 7.9.9-test.fc45.x86_64 for tgos" in r.stdout, r.stdout + r.stderr
    kernels, problems = load_base_kernels(beside)
    assert problems == [] and sorted((k.image, k.kernel_version) for k in kernels) == [("tgos", "7.9.10-test.fc45.x86_64"),
                                                                                       ("tgos-nvidia", "7.9.9-test.fc45.x86_64")]
    assert {k.base for k in kernels} == {"ghcr.io/ublue-os/bazzite@sha256:" + "0" * 64}
    # another kernel of the edition enters the list at a release: the name of the pinned base's kernel stays
    (tmp_path / "third").mkdir()
    third, _ = fake_root(tmp_path / "third", kver="7.9.11-test.fc45.x86_64")
    write_kernel(third, dict(kernel_version="7.9.11-test.fc45.x86_64"), KERNEL_CONFIG.read_bytes() + b"# a third build\n")
    r = subprocess.run([a for a in new_base_tool(lst) if a != "--only-a-new-kernel"] + ["--root", str(third)], capture_output=True, text=True)
    assert r.returncode == 0 and "no longer names" not in r.stdout and len(load_base_kernels(beside)[0]) == 2, r.stdout + r.stderr
    # and a base with that listed kernel takes the edition's name out
    r = subprocess.run(new_base_tool(lst) + ["--root", str(third)], capture_output=True, text=True)
    assert r.returncode == 0 and "no longer names 7.9.10-test.fc45.x86_64 for tgos" in r.stdout and [k.image for k in load_base_kernels(beside)[0]] == ["tgos-nvidia"], r.stdout
    assert not list(tmp_path.glob("*.new"))


@pytest.mark.parametrize("fault", ["{", "", json.dumps({"format": "tgos-boot-files/1", "kernels": []}), "a link to nothing", "a directory", "a large file"])
def test_the_step_leaves_nothing_behind_when_the_file_beside_the_list_has_a_fault(tmp_path, fault):
    """The review of D-572, T-1: the step said that the kernel was named, stopped on the faulty file, and left boot-files.json.new in data/, which goes into the image whole."""
    root, _ = fake_root(tmp_path)
    folder = tmp_path / "data"
    folder.mkdir()
    lst, beside = folder / "list.json", folder / "base-kernels.json"
    lst.write_text(LIST.read_text())
    if fault == "a directory":
        beside.mkdir()
    elif fault == "a link to nothing":
        beside.symlink_to("nothing")
    else:
        beside.write_text(fault if fault != "a large file" else json.dumps({"format": "tgos-base-kernels/1", "description": "x" * (1 << 20), "kernels": []}))
    before = lst.read_bytes()
    for command in (new_base_tool(lst), [a for a in new_base_tool(lst) if a != "--only-a-new-kernel"]):
        r = subprocess.run(command + ["--root", str(root)], capture_output=True, text=True)
        assert r.returncode == 1 and "base-kernels.json: " in r.stderr and "not changed" in r.stderr and r.stdout == "", r.stdout + r.stderr
        assert lst.read_bytes() == before and sorted(p.name for p in folder.iterdir()) == ["base-kernels.json", "list.json"]


def test_the_step_refuses_an_image_with_two_kernels(tmp_path):
    root, _ = fake_root(tmp_path)
    second = root / "usr/lib/modules/7.9.10-test.fc45.x86_64"
    second.mkdir()
    (second / "initramfs.img").write_bytes(fake_initramfs())
    write_kernel(root, dict(kernel_version=second.name), KERNEL_CONFIG.read_bytes())
    lst = tmp_path / "list.json"
    lst.write_text(LIST.read_text())
    r = subprocess.run(new_base_tool(lst) + ["--root", str(root)], capture_output=True, text=True)
    assert r.returncode == 1 and "the image has 2 kernels" in r.stderr and not (tmp_path / "base-kernels.json").exists(), r.stdout + r.stderr


def test_a_kernel_that_the_list_withdraws_is_no_kernel_of_a_base(tmp_path):
    """A withdrawal wins, by any of the kernel's three names and in whichever edition's entry it stands (RB-2, D-466)."""
    from tgos.policy.bootfiles import BaseKernel, BootFilesList, own_initramfs_entries
    root, entry = fake_root(tmp_path)
    kernel = BaseKernel("tgos", entry["kernel_version"], entry["vmlinuz_sha256"], entry["vmlinuz_authenticode_sha256"], entry["vmlinuz_size"], "base")
    lst = tmp_path / "list.json"
    for same in ("kernel_version", "vmlinuz_sha256", "vmlinuz_authenticode_sha256"):
        gone = {**entry, "image": "tgos-nvidia", "kernel_version": "7.0.0-gone", "vmlinuz_sha256": "11" * 32, "vmlinuz_authenticode_sha256": "22" * 32,
                "initrd": [{"sha256": "33" * 32, "size": 1}], "withdrawn": "a flaw", same: entry[same]}
        lst.write_text(json.dumps({"format": "tgos-boot-files/1", "entries": [gone]}))
        assert own_initramfs_entries(root, "tgos", BootFilesList.load(lst), "base", "9.9.9", base_kernels=[kernel]) == [], same
        r = subprocess.run(new_base_tool(lst) + ["--root", str(root)], capture_output=True, text=True)
        assert r.returncode == 1 and "the list withdraws this kernel (a flaw)" in r.stderr and not (tmp_path / "base-kernels.json").exists(), same
    lst.write_text(json.dumps({"format": "tgos-boot-files/1", "entries": [dict(gone, withdrawn="")]}))
    assert len(own_initramfs_entries(root, "tgos", BootFilesList.load(lst), "base", "9.9.9", base_kernels=[kernel])) == 1


BASE_KERNEL = {"image": "tgos", "kernel_version": "7.9.9-test.fc45.x86_64", "base": "ghcr.io/ublue-os/bazzite@sha256:" + "0" * 64,
               "vmlinuz_sha256": "aa" * 32, "vmlinuz_authenticode_sha256": "bb" * 32, "vmlinuz_size": 5}


@pytest.mark.parametrize("text, why", [
    ("{", "JSONDecodeError"),
    (json.dumps({"format": "tgos-boot-files/1", "kernels": [BASE_KERNEL]}), "not a tgos-base-kernels/1 file"),
    (json.dumps({"format": "tgos-base-kernels/1", "kernels": {}}), "not a tgos-base-kernels/1 file"),
    (json.dumps({"format": "tgos-base-kernels/1", "kernels": [BASE_KERNEL], "entries": []}), "an unknown key"),
    (json.dumps({"format": "tgos-base-kernels/1", "kernels": [BASE_KERNEL] * 3}), "more than 2 kernels"),
    (json.dumps({"format": "tgos-base-kernels/1", "kernels": [BASE_KERNEL] * 2}), "more than one kernel for tgos"),
    (json.dumps({"format": "tgos-base-kernels/1", "kernels": [BASE_KERNEL, dict(BASE_KERNEL, image="tgos-nvidia", initrd=[])]}), "(tgos-nvidia): not an object, or an unknown key"),
    (json.dumps({"format": "tgos-base-kernels/1", "kernels": [BASE_KERNEL, dict(BASE_KERNEL, image="tgos-nvidia", vmlinuz_sha256="AA" * 32)]}), "not of the expected form"),
    (json.dumps({"format": "tgos-base-kernels/1", "kernels": [dict(BASE_KERNEL, initrd=[{"sha256": "cc" * 32}])]}), "an unknown key"),
    (json.dumps({"format": "tgos-base-kernels/1", "kernels": [dict(BASE_KERNEL, releases=["9.9.9"])]}), "an unknown key"),
    (json.dumps({"format": "tgos-base-kernels/1", "kernels": [dict(BASE_KERNEL, image="bazzite")]}), "not of the expected form"),
    (json.dumps({"format": "tgos-base-kernels/1", "kernels": [dict(BASE_KERNEL, vmlinuz_sha256="AA" * 32)]}), "not of the expected form"),
    (json.dumps({"format": "tgos-base-kernels/1", "kernels": [dict(BASE_KERNEL, vmlinuz_authenticode_sha256="bb")]}), "not of the expected form"),
    (json.dumps({"format": "tgos-base-kernels/1", "kernels": [dict(BASE_KERNEL, base="")]}), "not of the expected form"),
    (json.dumps({"format": "tgos-base-kernels/1", "kernels": [dict(BASE_KERNEL, vmlinuz_size="5")]}), "not a size"),
    (json.dumps({"format": "tgos-base-kernels/1", "kernels": [BASE_KERNEL, "x"]}), "not an object"),
    ('{"format": "tgos-base-kernels/1", "kernels": [], "kernels": []}', "ValueError"),
])
def test_a_list_of_base_kernels_with_a_fault_gives_no_kernel_at_all(tmp_path, text, why):
    """Fail closed, and as a whole: one bad kernel, an initramfs or a release name in the file, and the build takes none from it."""
    from tgos.policy.bootfiles import load_base_kernels
    path = tmp_path / "base-kernels.json"
    path.write_text(text)
    kernels, problems = load_base_kernels(path)
    assert kernels == [] and len(problems) == 1 and why in problems[0] and str(tmp_path) not in problems[0], problems
    assert load_base_kernels(tmp_path / "none.json") == ([], [])
    path.write_text(json.dumps({"format": "tgos-base-kernels/1", "kernels": [BASE_KERNEL]}))
    assert [k.vmlinuz_sha256 for k in load_base_kernels(path)[0]] == ["aa" * 32] and load_base_kernels(path)[1] == []


@pytest.mark.parametrize("kernels, entry, why", [
    ([dict(BASE_KERNEL, kernel_version="7.3.9-ogc1.1.fc45.x86_64")], {}, "share a name of the kernel and not all three"),
    ([BASE_KERNEL], {"withdrawn": "a flaw", "kernel_version": BASE_KERNEL["kernel_version"]}, "is a kernel that the list withdraws"),
    ([BASE_KERNEL, dict(BASE_KERNEL, kernel_version="7.9.10-test.fc45.x86_64", vmlinuz_sha256="cc" * 32, vmlinuz_authenticode_sha256="dd" * 32)], {},
     "more than one kernel for tgos"),
    ([dict(BASE_KERNEL, initrd=[])], {}, "an unknown key"),
    ([BASE_KERNEL, dict(BASE_KERNEL, image="tgos-nvidia", vmlinuz_sha256="cc" * 32)], {}, "tgos-nvidia 7.9.9-test.fc45.x86_64 share a name of the kernel and not all three"),
    ([BASE_KERNEL], {**{k: BASE_KERNEL[k] for k in ("image", "kernel_version", "vmlinuz_sha256", "vmlinuz_authenticode_sha256")}}, "the name of tgos is left over"),
    ([BASE_KERNEL], {**{k: BASE_KERNEL[k] for k in ("kernel_version", "vmlinuz_sha256", "vmlinuz_authenticode_sha256")}, "image": "tgos-nvidia", "withdrawn": "a flaw"}, "the list withdraws"),
    ([dict(BASE_KERNEL, base="testing")], {}, "is not pinned by digest"),
])
def test_the_tool_checks_the_base_kernels_with_the_list(tmp_path, kernels, entry, why):
    data = json.loads(LIST.read_text())
    data["entries"][-1].update(entry)
    (tmp_path / "l.json").write_text(json.dumps(data))
    (tmp_path / "base-kernels.json").write_text(json.dumps({"format": "tgos-base-kernels/1", "kernels": kernels}))
    r = subprocess.run([sys.executable, "-I", str(ROOT / "tools/bootfiles.py"), "--file", str(tmp_path / "l.json"), "verify"], capture_output=True, text=True)
    assert r.returncode == 1 and why in r.stderr, r.stdout + r.stderr
    (tmp_path / "base-kernels.json").write_text(json.dumps({"format": "tgos-base-kernels/1", "kernels": [BASE_KERNEL]}))
    (tmp_path / "l.json").write_text(LIST.read_text())
    r = subprocess.run([sys.executable, "-I", str(ROOT / "tools/bootfiles.py"), "--file", str(tmp_path / "l.json"), "verify"], capture_output=True, text=True)
    assert r.returncode == 0 and "0 problems" in r.stdout, r.stdout + r.stderr


def test_no_check_of_a_pc_or_of_a_verifier_reads_the_base_kernels():
    """D-572: the file is for the build. Whoever judges a start reads the list of boot files and nothing beside it; the one place in
    src/ that names the file or its loader is the module of that list, for own_initramfs_entries."""
    names = ("base-kernels", "base_kernels", "BaseKernel", "BASE_KERNELS")
    users = sorted(str(p.relative_to(ROOT)) for p in (ROOT / "src").rglob("*.py") if any(n in p.read_text() for n in names))
    assert users == ["src/tgos/policy/bootfiles.py"]
    source = (ROOT / "src/tgos/policy/bootfiles.py").read_text()
    for judge in ("def boot_files_finding", "def boot_files_for", "def local_boot_files_sources", "class BootFilesList"):
        body = source[source.index(judge):]
        body = body[:re.search(r"\n(?:def |class |@dataclass)", body[1:]).start() + 1]
        assert not any(n in body for n in names), judge
    others = [p for folder in ("image/files", "packaging") for p in (ROOT / folder).rglob("*") if p.is_file() and any(n.encode() in p.read_bytes() for n in names)]
    assert others == []                                                     # nor a program of the image


def test_a_name_beside_the_list_changes_no_judgment(tmp_path, monkeypatch, vfy):  # noqa: F811
    """D-572, by behavior: with the vector's kernel out of the list and named beside it, every check answers as it does without the name, on the PC and at the real verifier. K-10 fails both times,
    and nobody reads the file."""
    from tgos.policy import bootfiles
    from tgos.policy.wellknown import ShimAllowlist
    data = json.loads(LIST.read_text())
    mine = {e["image"]: e for e in data["entries"] if e["vmlinuz_sha256"] == K735_FILE}
    data["entries"] = [e for e in data["entries"] if e["vmlinuz_sha256"] != K735_FILE]
    assert sorted(mine) == ["tgos", "tgos-nvidia"] and data["entries"]
    (tmp_path / "shim-allowlist.json").write_text((ROOT / "data/reference/shim-allowlist.json").read_text())
    (tmp_path / "boot-files.json").write_text(json.dumps(data))
    monkeypatch.setattr(bootfiles, "load_base_kernels", lambda *a: pytest.fail("a judge read base-kernels.json"))
    monkeypatch.setattr(vfy[1].wk, "shims", ShimAllowlist.load(tmp_path / "shim-allowlist.json"))
    monkeypatch.setattr(vfy[1].wk, "own_lists", {})                             # it remembers where its lists were (pinned_or), and other tests use it too
    said = []
    for named in (False, True):
        if named:
            keys = ("image", "kernel_version", "vmlinuz_sha256", "vmlinuz_authenticode_sha256", "vmlinuz_size")
            (tmp_path / "base-kernels.json").write_text(json.dumps({"format": "tgos-base-kernels/1", "kernels": [{k: e[k] for k in keys} | {"base": "x"} for e in mine.values()]}))
        wk = WellKnownKeys.load()
        wk.shims = ShimAllowlist.load(tmp_path / "shim-allowlist.json")
        here, there = local(raw(), wk=wk)[0], {c["id"]: c for c in honest(vfy, PROT, raw())["checks"]}
        assert here["K-10"].status == FAIL and there["K-10"]["status"] == FAIL and "not the kernel of a published TGOS release" in there["K-10"]["detail"], there["K-10"]
        said.append(({n: (c.status, c.detail) for n, c in here.items()}, {n: (c["status"], c["detail"]) for n, c in there.items() if n in ("K-5", "K-10", "K-15", "IO-1")}))
    assert said[0] == said[1]


def new_base_step(lst: Path, root: Path, image: str = "tgos"):
    return subprocess.run([sys.executable, "-I", str(ROOT / "tools/bootfiles.py"), "--file", str(lst), "add", "--image", image, "--base",
                           "ghcr.io/ublue-os/bazzite@sha256:" + "0" * 64, "--only-a-new-kernel", "--release", "9.9.10", "--root", str(root)],
                          capture_output=True, text=True)


@pytest.mark.parametrize("change, does", [
    ({}, "skips"),
    ({"vmlinuz_sha256": "33" * 32, "vmlinuz_authenticode_sha256": "44" * 32}, "refuses"),   # the same version, another file
    ({"vmlinuz_sha256": "33" * 32}, "refuses"),                                            # signed again: the Authenticode digest stays
    ({"vmlinuz_authenticode_sha256": "44" * 32}, "refuses"),
    ({"image": "tgos-nvidia"}, "names"),                                                   # listed for the other edition only
    ({"kernel_version": "7.9.8-other.fc45.x86_64", "vmlinuz_sha256": "33" * 32, "vmlinuz_authenticode_sha256": "44" * 32}, "names"),
    ({"kernel_version": "7.9.8-test.fc45.x86_64"}, "refuses"),                             # the same file under another version
])
def test_the_step_for_a_new_base_skips_only_the_very_kernel_of_its_edition(tmp_path, change, does):
    """D-571. The step adds nothing only where the build would find the kernel (own_initramfs_entries): the same edition, version,
    file and Authenticode digest. One of them alone is another kernel, and the step must not say that the list holds it. D-572: a
    kernel that the list does not hold is named beside the list, and one that shares a name with a listed kernel and not all three
    is refused with nothing written, because one of the two is then not what its name says."""
    skipped = does == "skips"
    root, _ = fake_root(tmp_path)
    lst = tmp_path / "list.json"
    lst.write_text(json.dumps({"format": "tgos-boot-files/1", "entries": []}))
    first = [sys.executable, "-I", str(ROOT / "tools/bootfiles.py"), "--file", str(lst), "add", "--image", "tgos", "--base", "test",
             "--release", "9.9.9", "--root", str(root)]
    assert subprocess.run(first, capture_output=True, text=True).returncode == 0
    data = json.loads(lst.read_text())
    data["entries"][0].update(change)
    lst.write_text(json.dumps(data))
    r = new_base_step(lst, root)
    assert ("the list holds this kernel already" in r.stdout) is skipped, r.stdout + r.stderr
    from tgos.policy.bootfiles import BootFilesList, load_base_kernels, own_initramfs_entries
    assert json.loads(lst.read_text()) == data, r.stdout + r.stderr                               # the list is never changed (D-571)
    assert r.returncode == (1 if does == "refuses" else 0), r.stdout + r.stderr
    if does == "refuses":
        assert "share a name of the kernel and not all three" in r.stderr and not (tmp_path / "base-kernels.json").exists(), r.stderr
    named, problems = load_base_kernels(tmp_path / "base-kernels.json")
    assert not problems and [k.image for k in named] == (["tgos"] if does == "names" else []), (named, problems, r.stdout)    # D-572
    (tmp_path / "later").mkdir()
    later, _ = fake_root(tmp_path / "later", initrd=fake_initramfs("the same kernel in a later base"))
    assert bool(own_initramfs_entries(later, "tgos", BootFilesList.load(lst), "base", "9.9.10")) is skipped     # the list alone
    assert bool(own_initramfs_entries(later, "tgos", BootFilesList.load(lst), "base", "9.9.10", base_kernels=named)) is (does != "refuses")


def test_the_step_for_a_new_base_refuses_a_kernel_that_the_list_withdraws(tmp_path):
    """The build gives no entry to a kernel that any entry withdraws, in either edition (own_initramfs_entries, RB-2). The step says
    so and writes nothing: before, it said "nothing added" for a withdrawal in the other edition's entry, and wrote a fresh entry
    without a withdrawal for one in its own."""
    from tgos.policy.bootfiles import BootFilesList, check_image_root, own_initramfs_entries
    root, entry = fake_root(tmp_path)
    entry = dict(entry, records_state=True)
    (tmp_path / "later").mkdir()
    later, _ = fake_root(tmp_path / "later", initrd=fake_initramfs("the same kernel in a later base"))
    elsewhere = dict(entry, image="tgos-nvidia", kernel_version="7.0.0-gone", vmlinuz_sha256="11" * 32, vmlinuz_authenticode_sha256="22" * 32,
                     initrd=[{"sha256": "33" * 32, "size": 1}], withdrawn="a flaw")
    lst = tmp_path / "list.json"
    for entries in ([dict(entry, withdrawn="a flaw")], [entry, dict(entry, image="tgos-nvidia", withdrawn="a flaw")],
                    [dict(entry, image="tgos-nvidia", withdrawn="a flaw")],                 # listed for the other edition only, withdrawn there
                    *([entry, dict(elsewhere, **{same: entry[same]})] for same in ("kernel_version", "vmlinuz_sha256", "vmlinuz_authenticode_sha256"))):
        text = json.dumps({"format": "tgos-boot-files/1", "entries": entries})
        lst.write_text(text)
        r = new_base_step(lst, root)
        assert r.returncode == 1 and "the list withdraws this kernel (a flaw)" in r.stderr and lst.read_text() == text, r.stdout + r.stderr
        reference = BootFilesList.load(lst)                 # and the build stops too: no entry for its own initramfs, and a problem named
        assert own_initramfs_entries(later, "tgos", reference, "base", "9.9.10") == [] and check_image_root(root, "tgos", reference)
    lst.write_text(json.dumps({"format": "tgos-boot-files/1", "entries": [entry]}))
    reference = BootFilesList.load(lst)                     # the control: without a withdrawal the same two calls let the build through
    assert len(own_initramfs_entries(later, "tgos", reference, "base", "9.9.10")) == 1 and check_image_root(root, "tgos", reference) == []


def test_the_tool_finds_two_files_with_one_authenticode_digest(tmp_path):
    data = json.loads(LIST.read_text())
    data["entries"][1]["vmlinuz_sha256"] = "00" * 32        # tgos-nvidia 7.3.5: the same PCR 4 digest, another file
    (tmp_path / "l.json").write_text(json.dumps(data))
    r = subprocess.run([sys.executable, "-I", str(ROOT / "tools/bootfiles.py"), "--file", str(tmp_path / "l.json"),
                        "verify"], capture_output=True, text=True)
    assert r.returncode == 1 and "listed with 2 different kernel files" in r.stderr, r.stdout + r.stderr


# =========================================================================================================================
# 7. Review of E-211 (evidence/fixes/boot-files/review/REPORT.md): RB-5, RB-6, RB-12 and the planted faults that survived
# =========================================================================================================================
def initrd_command_replaced_by(log: bytes, command: str) -> bytes:
    """GRUB's measured 'initrd <files>' command (PCR 8, digest-bound) replaced by '<command> <the same files>'; PCR 9 keeps
    the file's measurement, as GRUB's verifier measures every file a command reads (the reviewer's reproducer)."""
    e = next(ev for ev in tcg.parse(log).by_pcr(8) if ev.data.startswith(b"grub_cmd: initrd "))
    body = e.data.rstrip(b"\x00").decode()[len("grub_cmd: "):].replace("initrd ", command + " ", 1)
    return S.rewrite(log, {e.index: S.tcg_event(8, tcg.EV_IPL, ("grub_cmd: " + body).encode() + b"\x00", body.encode())})


def test_the_initrd_read_by_another_grub_command_fails():
    """RB-5: `cat` reads the published initramfs (the same PCR 9 sequence), but the kernel gets no initrd."""
    c, v = local(initrd_command_replaced_by(raw(), "cat"))
    # KI-147 (E-245) names the reason more generally: no 'initrd' command after the kernel's command line
    assert c["K-10"].status == FAIL and "not the one 'initrd' command" in c["K-10"].detail, c["K-10"].detail
    assert v["state"] == "not_met" and "K-10" in v["failing"]


def test_an_initrd_command_with_more_files_than_published_fails():
    """GRUB's command names two files; PCR 9 shows only the published one after the kernel (the second read elsewhere)."""
    e = next(ev for ev in tcg.parse(raw()).by_pcr(8) if ev.data.startswith(b"grub_cmd: initrd "))
    body = e.data.rstrip(b"\x00").decode()[len("grub_cmd: "):]
    body = body + " " + body.split(" ", 1)[1]
    log = S.rewrite(raw(), {e.index: S.tcg_event(8, tcg.EV_IPL, ("grub_cmd: " + body).encode() + b"\x00", body.encode())})
    k = k10(log)
    assert k.status == FAIL and "names 2 file(s)" in k.detail, k.detail


def test_a_result_names_no_path_of_the_verifier(vfy):  # noqa: F811
    """RB-6: a signed result carries the list's file name, entry count and SHA-256, never the verifier's path."""
    k = S.by_id(honest(vfy, PROT, raw()))["K-10"]
    digest = hashlib.sha256(LIST.read_bytes()).hexdigest()[:16]
    for text in (k["detail"], k["evidence"]["reference"]):
        assert str(ROOT) not in text and "/" not in text.split("boot-files.json")[0], text
        assert f"boot-files.json ({ENTRIES} entries, SHA-256 {digest}...)" in text, text


@pytest.mark.parametrize("drop", [4, 8, 9])
def test_k10_passes_only_when_pcr_4_8_and_9_are_bound(drop):
    """RB-12: the kernel (PCR 4), GRUB's commands (PCR 8) and the files (PCR 9) must all be bound to the TPM."""
    k = k10(raw(), bound=tuple(p for p in REQUIRED_BOUND_PCRS if p != drop))
    assert k.status == FAIL and f"PCR {drop} of this log is not bound to the TPM" in k.detail, k.detail


def test_no_action_records_in_pcr9_are_not_extensions():
    """Planted fault M04: EV_NO_ACTION is never extended (replay skips it), so it may neither add nor hide a file."""
    noted = S.rewrite(raw(), insert_before={INITRD_EV: pcr9(9, OTHER, etype=tcg.EV_NO_ACTION)})
    assert k10(noted).status == PASS
    hidden = redigest(raw(), INITRD_EV, INITRD_735, etype=tcg.EV_NO_ACTION)
    assert k10(hidden).status == FAIL


def test_the_matched_entry_is_the_one_with_this_kernel_file(wk_copy):
    """Planted fault M08: two entries share a PCR 4 digest but name different kernel files (tools/bootfiles.py verify
    refuses such a list); the initrd must come from the entry whose file PCR 9 shows."""
    from tgos.policy import bootfiles
    real = next(bootfiles._entry(e) for e in json.loads(LIST.read_text())["entries"] if e["image"] == "tgos"
                and e["kernel_version"].startswith("7.3.5"))
    twin = dataclasses.replace(real, image="tgos-nvidia", vmlinuz_sha256="00" * 32, initrd_sha256=(OTHER,))
    wk_copy.bootfiles = bootfiles.BootFilesList([twin, real], "test")
    assert k10(raw(), wk=wk_copy).status == PASS
    assert k10(redigest(raw(), INITRD_EV, OTHER), wk=wk_copy).status == FAIL


def test_a_verifier_pinned_to_its_own_list_ignores_the_hosts_deployments(tmp_path, monkeypatch):
    """Planted fault M12: on a TGOS host, a verifier with its own copy next to its shim allowlist reads only that."""
    from tgos.policy import bootfiles
    from tgos.policy.wellknown import ShimAllowlist
    extra = tmp_path / "ostree/deploy/default/deploy" / ("c" * 64 + ".0") / bootfiles.DEPLOYMENT_BOOT_FILES
    extra.parent.mkdir(parents=True)
    extra.write_text(LIST.read_text())
    (tmp_path / "ostree-booted").write_text("")
    monkeypatch.setattr(bootfiles, "OSTREE_DEPLOY_ROOT", tmp_path / "ostree/deploy")
    monkeypatch.setattr(bootfiles, "OSTREE_BOOTED", tmp_path / "ostree-booted")
    pinned = tmp_path / "verifier"
    pinned.mkdir()
    (pinned / "shim-allowlist.json").write_text((ROOT / "data/reference/shim-allowlist.json").read_text())
    (pinned / "boot-files.json").write_text(LIST.read_text())
    wk = WellKnownKeys.load()
    wk.shims = ShimAllowlist.load(pinned / "shim-allowlist.json")
    assert bootfiles.boot_files_for(wk).source == str(pinned / "boot-files.json")
    assert "deployment" in bootfiles.boot_files_for(WellKnownKeys.load()).label        # the default copy: unioned


def test_every_tested_release_is_listed_for_both_images():
    """release/tested-images.json names the published images of each release; each needs its entries (RB-10)."""
    tested = json.loads((ROOT / "release/tested-images.json").read_text())
    listed = {(e["image"], r) for e in json.loads(LIST.read_text())["entries"] for r in e["releases"]}
    versions = _tested_versions(tested)
    assert {"0.1.6", "0.1.7", "0.1.8"} <= versions, versions
    for v in versions:
        for image in ("tgos", "tgos-nvidia"):
            assert (image, v) in listed, (image, v)


def _tested_versions(tested) -> set[str]:
    rows = tested.get("versions", tested) if isinstance(tested, dict) else tested
    if isinstance(rows, dict):
        return set(rows)
    return {r["version"] for r in rows}


def test_the_gate_refuses_a_symbolic_link_in_the_image_root(tmp_path):
    from tgos.policy.bootfiles import check_image_root
    root, entry = fake_root(tmp_path)
    kdir = root / "usr/lib/modules" / entry["kernel_version"]
    (kdir / "initramfs.img").unlink()
    (kdir / "initramfs.img").symlink_to("/etc/hostname")
    problems = check_image_root(root, "tgos", ref([entry]))
    assert len(problems) == 1 and "symbolic link" in problems[0], problems


def test_the_tool_does_not_change_the_list_when_verify_fails(tmp_path):
    """RB-11: `add` checks the new list before it writes it."""
    root, _ = fake_root(tmp_path)
    data = json.loads(LIST.read_text())
    data["entries"][1]["vmlinuz_sha256"] = "00" * 32               # a list that verify refuses already
    lst = tmp_path / "l.json"
    lst.write_text(json.dumps(data))
    before = lst.read_bytes()
    r = subprocess.run([sys.executable, "-I", str(ROOT / "tools/bootfiles.py"), "--file", str(lst), "add", "--image", "tgos",
                        "--release", "9.9.9", "--base", "x", "--root", str(root)], capture_output=True, text=True)
    assert r.returncode == 1 and lst.read_bytes() == before, r.stdout + r.stderr


def test_the_dashboard_shows_k10_with_the_kernel_checks_and_says_it_counts():
    """Review RB-7: not under 'Other checks', and the text about what counts names it."""
    from test_dashboard_model import make
    from test_games_profile import current_status, real_games
    from tgos.dashboard.model import GATING_TEXT
    m = make(current_status(), gm=real_games())
    row = next(r for g in m.groups if g.id == "kernel" for r in g.rows if r.id == "K-10")
    assert row.eac_v2 and "K-10" in GATING_TEXT
    assert not any(g.id == "other" for g in m.groups), [g.id for g in m.groups]


def test_two_grub_linux_commands_fail():
    """Planted fault F07: GRUB's PCR 8 shows a second `linux` command (which kernel booted is then ambiguous)."""
    log = raw()
    e = next(ev for ev in tcg.parse(log).by_pcr(8) if ev.data.startswith(b"grub_cmd: linux "))
    body = e.data.rstrip(b"\x00").decode()[len("grub_cmd: "):]
    later = S.tcg_event(8, tcg.EV_IPL, ("grub_cmd: " + body).encode() + b"\x00", body.encode())
    k = k10(append(log, later))
    assert k.status == FAIL and "no kernel on TGOS's boot path" in k.detail, k.detail
