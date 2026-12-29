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
import struct
import subprocess
import sys
from pathlib import Path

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
ENTRIES = len(json.loads(LIST.read_text())["entries"])                 # a new base adds two and changes nothing here (tools/new-base.py)
PROT = "tgos-dev-protected"
V018 = VEC / "tgos-0.1.8-protected"
WK = WellKnownKeys.load()
# tgos-dev-protected: PCR 9 #88 the kernel file, #93 the initrd; PCR 4 the kernel's Authenticode digest
KERNEL_EV, INITRD_EV = 88, 93
K735_FILE = "4da7444c0b19515b5e0ba302d59e73cc2be5fb491fe803451df4f9d296354016"
K735_AUTH = "ddc846e0eee958cee60d5db88b26d9cc153db6f9017c06bfb4df95387003e330"
INITRD_735 = "82821ce657efe784e5ee93ff4c9005b801cf3a0bf207921fd3791a588054fff8"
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


def local(log: bytes, vec: Path = VEC / PROT, wk=WK, bound=REQUIRED_BOUND_PCRS):
    """evaluate() as `tgos status` runs it on that vector: log bound to the local TPM, its MOK variables, seal ok, the
    honest protected-mode enforcement facts. Returns (checks by id, verdict)."""
    mb = measured.interpret(tcg.parse(log), bound_pcrs=set(bound), shims=wk.shims)
    mv = {n: (vec / "mok" / n).read_bytes() for n in S.MOK_NAMES}
    ctx = EvalContext(mode="local", log_bound=True, mok_binding=measured.bind_mok_variables(mb, mv), mok_variables=mv,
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


def bases_without_a_listed_kernel(bases: str, kernels: list[dict], entries: list[dict]) -> list[str]:
    """Why the next build would stop: each base that lab/bases.sh pins, whose kernel the list of boot files does not hold for its image.
    The kernel of a base is known from kernel-modules.json, which names the images its modules were read from (tools/kernelmodules.py)."""
    pinned = {m.group(2): m.group(1) for m in re.finditer(r"(DESKTOP|NVIDIA)_BASE=\"?(?:\$\{NVIDIA_BASE:-)?"
                                                           r"(ghcr\.io/ublue-os/[a-z-]+@sha256:[0-9a-f]{64})", bases)}
    problems = [] if len(pinned) == 2 else [f"lab/bases.sh pins {len(pinned)} bases, not two"]
    for ref, kind in pinned.items():
        image = "tgos" if kind == "DESKTOP" else "tgos-nvidia"
        read = [k["kernel_version"] for k in kernels if ref in k["sources"] and image in k["images"] and not k["withdrawn"]]
        if len(read) != 1:
            problems.append(f"{kind} {ref}: its kernel is not known ({len(read)} kernels in kernel-modules.json were read from it)")
        elif not any(e["image"] == image and e["kernel_version"] == read[0] and not e["withdrawn"] for e in entries):
            problems.append(f"{kind} {ref}: kernel {read[0]} is not in the list for {image}")
    return problems


def test_the_kernels_of_the_bases_that_the_next_build_uses_are_listed():
    """lab/bases.sh is where the bases stand. A base whose kernel the list does not hold would stop the next build
    (own_initramfs_entries, then check_image_root), so a base change and its kernel land together. The base's own initramfs is
    not asked for: TGOS builds its own since 0.1.9, and the build names it (D-115, D-571)."""
    modules = json.loads((ROOT / "data/reference/kernel-modules.json").read_text())["kernels"]
    entries = json.loads(LIST.read_text())["entries"]
    bases = (ROOT / "lab/bases.sh").read_text()
    assert bases_without_a_listed_kernel(bases, modules, entries) == []
    kernel = next(k["kernel_version"] for k in modules if any("ublue-os/bazzite@" in s and s in bases for s in k["sources"]))
    others = [e for e in entries if e["kernel_version"] != kernel]
    assert [p.split(": ")[1] for p in bases_without_a_listed_kernel(bases, modules, others)] == [f"kernel {kernel} is not in the list for {i}"
                                                                                               for i in ("tgos", "tgos-nvidia")]
    unread = [dict(k, sources=[s for s in k["sources"] if s not in bases]) for k in modules]
    assert all("its kernel is not known" in p for p in bases_without_a_listed_kernel(bases, unread, entries)) and len(
        bases_without_a_listed_kernel(bases, unread, entries)) == 2
    assert bases_without_a_listed_kernel("", modules, entries) == ["lab/bases.sh pins 0 bases, not two"]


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
    assert k.status == FAIL and "is not the published initrd" in k.detail, k.detail


def test_no_initrd_fails():
    k = k10(S.rewrite(raw(), replace={INITRD_EV: None}))
    assert k.status == FAIL and "no initrd after the kernel file" in k.detail, k.detail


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
    assert bc["K-10"]["status"] == FAIL and "exchanged or built on this PC" in bc["K-10"]["detail"], bc["K-10"]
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
    (lambda e: e.update(withdrawn="test reason"), "withdrawn (test reason)"),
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
    """D-571, the step of tools/new-base.py. A newer base with the same kernel has made its initramfs anew; that file is none of
    TGOS, and the build needs the kernel only. A kernel that is new still gets its entry."""
    root, _ = fake_root(tmp_path)
    lst = tmp_path / "list.json"
    lst.write_text(json.dumps({"format": "tgos-boot-files/1", "entries": []}))
    tool = [sys.executable, "-I", str(ROOT / "tools/bootfiles.py"), "--file", str(lst), "add", "--image", "tgos", "--base",
            "ghcr.io/ublue-os/bazzite@sha256:" + "0" * 64, "--only-a-new-kernel"]
    r = subprocess.run(tool + ["--root", str(root), "--release", "9.9.9"], capture_output=True, text=True)
    assert r.returncode == 0 and "new entry" in r.stdout, r.stdout + r.stderr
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
