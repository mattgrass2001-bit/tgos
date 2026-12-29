"""K-12 (D-133, E-374): the kernel modules that IMA recorded on a TGOS Protected Gaming Mode start, against the modules
TGOS releases published for the kernel K-10 matched (data/reference/kernel-modules.json, tools/kernelmodules.py).

Genuine data: tests/vectors/tgos-0.1.8-* (7.3.6, 0.1.8) and tests/vectors/tgos-dev-* (7.3.5, built like 0.1.7), lab VMs,
VIRTUAL; the list was read from the published 0.1.8 images. Everything else is built here: an entry is judged by its
template and digest, so the tests add entries of each kind to the genuine list.
"""
from __future__ import annotations

import dataclasses
import gzip
import hashlib
import io
import json
import lzma
import os
import sys
import tarfile
from pathlib import Path

import pytest

import test_ima_seal as S
from test_boot_files import V018, VEC, enforcement_ok
from test_bootpath_r4 import honest, verdict, vfy  # noqa: F401  (module fixture: SimTPM + the real Verifier)
from tgos.eventlog import ima, tcg
from tgos.policy import bootfiles, kernelmodules as km, measured
from tgos.policy.checks import (FAIL, NA, PASS, UNKNOWN, VERDICT_CHECKS, WARN, EvalContext, RuntimeState,
                                eac_v2_verdict, evaluate)
from tgos.policy.wellknown import WellKnownKeys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import kernelmodules as tool  # noqa: E402

K736 = "7.3.6-ogc4.1.fc45.x86_64"
G018 = VEC / "tgos-0.1.8-general"
DEV = (VEC / "tgos-dev-protected", VEC / "tgos-dev-general")
LIST = km.KernelModulesList.load(km.DEFAULT_LIST)
KERNEL, _ = LIST.for_kernel(K736)


# --- helpers ------------------------------------------------------------------------------------------------------------
def entries(vec: Path = V018) -> list:
    return ima.parse((vec / "ima.bin").read_bytes()).entries


def raw_of(es: list) -> bytes:
    """An IMA list (binary_runtime_measurements) holding these entries, in this order."""
    return b"".join(S.ima_entry(e.template, e.fields, e.pcr, e.violation) for e in es)


def file_entry(digest: bytes, name: str = "/usr/lib/modules/x/kernel/x.ko", algo: str = "sha256",
               template: str = "ima-ng", pcr: int = 10) -> bytes:
    first = (b"ima:" if template.startswith("ima-ngv2") else b"") + algo.encode() + b":\x00" + digest
    if template == "ima-buf":
        return S.ima_entry(template, [first, name.encode() + b"\x00", b""], pcr)
    return S.ima_entry(template, [first, name.encode() + b"\x00"], pcr)


def buf_entry(name: str, buf: bytes, digest: bytes | None = None, pcr: int = 10) -> bytes:
    d = hashlib.sha256(buf).digest() if digest is None else digest
    return S.ima_entry("ima-buf", [b"sha256:\x00" + d, name.encode() + b"\x00", buf], pcr)


def with_entries(*extra: bytes, vec: Path = V018, at: int | None = None) -> list:
    """The genuine list with `extra` appended (or inserted at index `at`), parsed again so the indexes are the kernel's."""
    raw = [S.ima_entry(e.template, e.fields, e.pcr, e.violation) for e in entries(vec)]
    pos = len(raw) if at is None else at
    return ima.parse(b"".join(raw[:pos] + list(extra) + raw[pos:])).entries


def a_listed(kind: str) -> tuple[str, str]:
    """(digest, path) of a listed module: an uncompressed file ("file"), or a compressed one's contents ("unpacked")."""
    if kind == "unpacked":
        return next(iter(KERNEL.unpacked.items()))
    return next((d, p) for d, p in KERNEL.files.items() if p.endswith(".ko"))


def judge(es: list) -> km.ModuleFinding:
    return km.judge(es, KERNEL)


def with_words(words: str, vec: Path = V018) -> bytes:
    """The vector's event log with `words` added to the kernel's command line, in GRUB's `linux` command and in its
    kernel_cmdline record (both PCR 8, as GRUB measures them)."""
    from test_audit4_boot import ipl8
    log = (vec / "eventlog.bin").read_bytes()
    ev = tcg.parse(log).events
    linux = next(e for e in ev if e.pcr == 8 and e.data.startswith(b"grub_cmd: linux"))
    kline = next(e for e in ev if e.pcr == 8 and e.data.startswith(b"kernel_cmdline: "))
    text = lambda e, p: e.data.rstrip(b"\x00").decode()[len(p):]  # noqa: E731
    return S.rewrite(log, replace={linux.index: ipl8(text(linux, "grub_cmd: ") + " " + words),
                                   kline.index: ipl8(text(kline, "kernel_cmdline: ") + " " + words,
                                                     prefix="kernel_cmdline: ")})


def run(es: list | None, vec: Path = V018, wk=None, seal: str = "ok", mode: str = "local", log: bytes | None = None,
        **ctx_kw) -> dict:
    """evaluate() on the vector's genuine boot, as `tgos status` runs it, with `es` as the TPM-bound IMA entries."""
    import test_boot_files as B
    wk = wk or WellKnownKeys.load()
    log = log or (vec / "eventlog.bin").read_bytes()
    mb = measured.interpret(tcg.parse(log), bound_pcrs=set(B.REQUIRED_BOUND_PCRS), shims=wk.shims)
    mv = {n: (vec / "mok" / n).read_bytes() for n in S.MOK_NAMES}
    ctx = EvalContext(mode=mode, log_bound=True, mok_binding=measured.bind_mok_variables(mb, mv), mok_variables=mv,
                      boot_seal=seal, ima_entries=es, **ctx_kw)
    facts = enforcement_ok(mb.kernel_cmdline.raw)
    checks = evaluate(mb, RuntimeState(**dict(B.cs.CLEAN_RUNTIME, **facts)), wk, ctx)
    return {c.id: c for c in checks} | {"verdict": eac_v2_verdict(checks)}


# --- the published list -------------------------------------------------------------------------------------------------
def test_the_published_list_names_both_images_of_0_1_8_and_0_1_9_and_is_as_add_writes_it(capsys):
    assert tool._verify(km.DEFAULT_LIST) == 0, capsys.readouterr().out
    assert not LIST.skipped and KERNEL is not None
    assert set(KERNEL.images) == {"tgos", "tgos-nvidia"} and KERNEL.releases == ("0.1.8", "0.1.9") and not KERNEL.withdrawn
    # 5,135 module files in tgos, 5,140 in tgos-nvidia (its five nvidia modules); 39 compressed (evidence/ima-modules)
    assert len(KERNEL.files) == 5140 and len(KERNEL.unpacked) == 39
    assert all(p.endswith(".ko.xz") for p in KERNEL.unpacked.values())


def test_a_list_that_is_not_the_format_is_empty_and_a_bad_kernel_is_skipped(tmp_path):
    p = tmp_path / "kernel-modules.json"
    assert km.KernelModulesList.load(p).kernels == []                                   # missing
    p.write_text(json.dumps({"format": "other", "kernels": []}))
    assert km.KernelModulesList.load(p).kernels == [] and km.KernelModulesList.load(p).skipped
    good = {"kernel_version": "7.0.0-t", "modules": {"a" * 64: "kernel/a.ko"}}
    bad = [{"kernel_version": "7.0.0-t", "modules": {"A" * 64: "kernel/a.ko"}},          # not lower-case hex
           {"kernel_version": "7.0.0 t", "modules": {}},                                 # not a kernel release
           {"kernel_version": "7.0.0-t", "modules": {"a" * 64: ""}},                     # no path
           {"kernel_version": "7.0.0-t", "modules": []},
           {"kernel_version": "7.0.0-t", "modules": {}, "withdrawn": 1}]
    p.write_text(json.dumps({"format": km.FORMAT, "kernels": [good] + bad}))
    lst = km.KernelModulesList.load(p)
    assert [k.kernel_version for k in lst.kernels] == ["7.0.0-t"] and len(lst.skipped) == len(bad)


def test_a_withdrawal_in_any_list_wins_and_lists_are_merged():
    a = km.KernelModules("7.0.0-t", {"a" * 64: "kernel/a.ko"}, {}, ("tgos",), ("0.1.9",))
    b = km.KernelModules("7.0.0-t", {"b" * 64: "kernel/b.ko"}, {"c" * 64: "extra/c.ko.xz"}, ("tgos-nvidia",), ("0.1.9",),
                         "a module with a known flaw")
    merged, withdrawn = km.KernelModulesList([a, b]).for_kernel("7.0.0-t")
    assert withdrawn == "a module with a known flaw" and set(merged.files) == {"a" * 64, "b" * 64}
    assert merged.received("c" * 64) == "extra/c.ko.xz" and merged.received("a" * 64) == "kernel/a.ko"
    assert km.KernelModulesList([a]).for_kernel("7.0.1-t") == (None, "")


# --- judge() on genuine lists -------------------------------------------------------------------------------------------
@pytest.mark.parametrize("vec", [V018, G018], ids=["protected", "general"])
def test_every_module_entry_of_the_0_1_8_starts_is_a_listed_module(vec):
    f = judge(entries(vec))
    assert (f.judged, f.files_known, f.unknown_count, f.open, f.wrong) == (102, 102, 0, [], [])
    assert not f.critical_data and f.buffers_known == 0


@pytest.mark.parametrize("vec", DEV, ids=["protected", "general"])
def test_no_module_entry_of_a_7_3_5_start_is_in_the_7_3_6_list(vec):
    """The list tells kernels apart: the dev vectors ran 7.3.5 (0.1.7's kernel), and none of their modules is 7.3.6's."""
    f = judge(entries(vec))
    assert f.judged == 102 and f.files_known == 0 and f.unknown_count == 102 and len(f.unknown) == km.MAX_SHOWN


# --- judge(): each kind of entry ----------------------------------------------------------------------------------------
def test_a_file_entry_is_judged_by_its_digest_and_never_by_its_name():
    digest, path = a_listed("file")
    amdgpu = next(p for p in KERNEL.files.values() if p.endswith("/amdgpu.ko"))
    f = judge(with_entries(file_entry(bytes.fromhex(digest), "/tmp/evil.ko"),
                           file_entry(hashlib.sha256(b"a module built on this PC").digest(), f"/usr/lib/modules/{K736}/"
                                      f"{amdgpu}")))
    assert f.files_known == 103 and f.unknown_count == 1 and f.unknown[0]["sha256"] == hashlib.sha256(
        b"a module built on this PC").hexdigest()


def test_a_compressed_modules_contents_count_only_from_memory():
    """IMA records a module file as it is on disk: the contents of a .ko.xz are never a file entry. init_module gets
    what user space hands it; the compressed file's own bytes are a release's file, which the kernel then refuses (not
    an ELF image), so they count as listed."""
    unpacked, _ = a_listed("unpacked")
    file_digest = next(d for d, p in KERNEL.files.items() if p == KERNEL.unpacked[unpacked])
    f = judge(with_entries(file_entry(bytes.fromhex(unpacked))))                       # contents, read as a file
    assert f.unknown_count == 1 and f.unknown[0]["kind"] == "file"
    f = judge(with_entries(buf_entry("init_module", bytes.fromhex(file_digest))))      # compressed file, from memory
    assert f.unknown_count == 0 and f.buffers_known == 1


def test_a_module_loaded_from_memory_is_judged_by_the_digest_in_its_buffer():
    unpacked, _ = a_listed("unpacked")
    plain, _ = a_listed("file")                       # an uncompressed module: the file is what init_module receives
    f = judge(with_entries(buf_entry("init_module", bytes.fromhex(unpacked)),
                           buf_entry("init_module", bytes.fromhex(plain)),
                           buf_entry("init_module", hashlib.sha256(b"another module").digest())))
    assert f.buffers_known == 2 and f.unknown_count == 1 and f.files_known == 102


def test_a_buffer_entry_whose_digest_is_not_its_buffers_leaves_the_result_open():
    unpacked, _ = a_listed("unpacked")
    f = judge(with_entries(buf_entry("init_module", bytes.fromhex(unpacked), digest=bytes(32))))
    assert f.buffers_known == 0 and f.open and "not the SHA-256 of its buffer" in f.open[0]
    f = judge(with_entries(buf_entry("init_module", b"short")))
    assert f.open and "not a SHA-256 digest" in f.open[0]


def test_an_ima_buf_entry_with_an_empty_buffer_is_a_file_measurement():
    f = judge(with_entries(file_entry(hashlib.sha256(b"x").digest(), "init_module", template="ima-buf")))
    assert f.unknown_count == 1 and f.unknown[0]["kind"] == "file"


def test_the_kernels_version_counts_only_as_entry_1_and_only_if_it_is_k10s_kernel():
    f = judge(with_entries(buf_entry("kernel_version", K736.encode()), at=1))
    assert f.critical_data and not f.open and not f.wrong
    f = judge(with_entries(buf_entry("kernel_version", b"7.3.5-ogc3.1.fc45.x86_64"), at=1))
    assert not f.critical_data and f.wrong
    f = judge(with_entries(buf_entry("kernel_version", K736.encode())))                # appended: root's, not ima_init's
    assert not f.critical_data and f.open


@pytest.mark.parametrize("extra,why", [
    (buf_entry("ima_policy_loaded", b"measure func=MODULE_CHECK\n"), "new IMA policy"),
    (buf_entry("ima_policy_written", b"measure func=MODULE_CHECK\n"), "policy was written"),           # E-375
    (buf_entry("kexec_load", b"kexec_segment_size=0;ima_binary_runtime_size=0;"), "records a kexec"),
    (buf_entry("kexec_execute", b"kexec_segment_size=0;ima_binary_runtime_size=0;"), "records a kexec"),
    (S.ima_entry("ima-ng", [b"sha256:\x00" + bytes(32), b"/usr/lib/modules/x.ko\x00"], violation=True), "violation"),
    (file_entry(hashlib.sha256(b"x").digest(), pcr=11), "PCR 11"),
    (file_entry(hashlib.sha1(b"x").digest(), algo="sha1"), "sha1 digest"),
    (file_entry(hashlib.sha256(b"x").digest(), algo="sm3"), "sm3 digest"),               # 32 bytes, still not SHA-256
    (S.ima_entry("ima-ngv2", [b"verity:sha256:\x00" + bytes(32), b"/x.ko\x00"]), "fs-verity digest"),
], ids=["policy-loaded", "policy-written", "kexec-load", "kexec-execute", "violation", "other-pcr", "sha1", "sm3", "verity"])
def test_what_cannot_be_compared_leaves_the_result_open(extra, why):
    f = judge(with_entries(extra))
    assert f.open and why in " ".join(f.open) and f.unknown_count == 0 and f.files_known == 102


def test_an_ima_ngv2_file_digest_is_judged_like_ima_ng():
    digest, _ = a_listed("file")
    f = judge(with_entries(S.ima_entry("ima-ngv2", [b"ima:sha256:\x00" + bytes.fromhex(digest), b"/x.ko\x00"])))
    assert f.files_known == 103 and not f.open


def test_other_buffers_are_shown_and_names_are_cleaned_and_unknowns_capped():
    many = [file_entry(hashlib.sha256(bytes([i])).digest(), "/x\x1b[31m.ko") for i in range(30)]
    f = judge(with_entries(buf_entry("selinux-state", b"enforcing=1"), *many))
    assert f.other_buffers == ["selinux-state"] and f.unknown_count == 30 and len(f.unknown) == km.MAX_SHOWN
    assert all(u["name"] == "x?[31m.ko" for u in f.unknown)       # the file name only, cleaned (RK12-7)


# --- K-12 -------------------------------------------------------------------------------------------------------------
def test_k12_warns_on_the_genuine_0_1_8_protected_start_and_is_not_counted():
    c = run(entries())
    k = c["K-12"]
    assert k.status == WARN and k.evidence["counted"] is False and k.evidence["files_known"] == 102, k.detail
    assert "did not measure critical data" in k.detail and "K-12" not in VERDICT_CHECKS
    assert c["verdict"]["state"] == "met", c["verdict"]
    assert "Read from this PC's own lists" in k.detail


def test_k12_passes_when_the_start_measured_critical_data():
    k = run(with_entries(buf_entry("kernel_version", K736.encode()), at=1))["K-12"]
    assert k.status == PASS and k.evidence["critical_data"], k.detail


def test_k12_fails_on_an_unlisted_module_and_the_verdict_does_not_change():
    c = run(with_entries(file_entry(hashlib.sha256(b"a module built on this PC").digest(), "/tmp/m.ko")))
    assert c["K-12"].status == FAIL and c["K-12"].evidence["unknown_count"] == 1, c["K-12"].detail
    assert c["verdict"]["state"] == "met"


def test_k12_fails_when_entry_1_names_another_kernel():
    k = run(with_entries(buf_entry("kernel_version", b"7.3.5-ogc3.1.fc45.x86_64"), at=1))["K-12"]
    assert k.status == FAIL and "7.3.5-ogc3.1.fc45.x86_64" in k.detail and k.evidence["wrong"], k.detail


def test_k12_fails_when_the_kernels_list_is_withdrawn():
    wk = WellKnownKeys.load()
    wk.kernel_modules = km.KernelModulesList([dataclasses.replace(KERNEL, withdrawn="a module with a known flaw")])
    k = run(entries(), wk=wk)["K-12"]
    assert k.status == FAIL and "withdrawn: a module with a known flaw" in k.detail


@pytest.mark.parametrize("es,seal", [(None, "ok"), ([], "ok"), ("genuine", "mismatch"), ("genuine", "missing")])
def test_k12_is_unknown_without_a_bound_list_and_an_intact_seal(es, seal):
    k = run(entries() if es == "genuine" else es, seal=seal)["K-12"]
    assert k.status == UNKNOWN and "boot_aggregate seal" in k.detail, k.detail


def test_k12_is_unknown_without_a_list_for_the_kernel():
    wk = WellKnownKeys.load()
    wk.kernel_modules = km.KernelModulesList([])
    k = run(entries(), wk=wk)["K-12"]
    assert k.status == UNKNOWN and f"no list for the kernel {K736}" in k.detail


def test_k12_is_unknown_when_k10_does_not_pass():
    wk = WellKnownKeys.load()
    wk.bootfiles = bootfiles.BootFilesList([], "test")
    c = run(entries(), wk=wk)
    assert c["K-10"].status != PASS and c["K-12"].status == UNKNOWN and "K-10 does not pass" in c["K-12"].detail


def test_k12_is_unknown_when_the_running_versions_own_list_is_missing(tmp_path, monkeypatch):
    """D-466, point 7: another installed version's list names this kernel, and the running version's own list, which may withdraw it, is missing."""
    own, other = tmp_path / "gone.json", tmp_path / "other" / "kernel-modules.json"
    other.parent.mkdir()
    other.write_bytes(km.DEFAULT_LIST.read_bytes())
    monkeypatch.setattr(bootfiles, "local_boot_files_sources", lambda: [other.parent / "boot-files.json"])
    monkeypatch.setattr(km, "DEFAULT_LIST", own)
    monkeypatch.setattr(km, "pinned_or", lambda wk, name, default: default)             # as on a PC, where the default copy is the one beside the shim allowlist
    k = run(entries())["K-12"]
    assert k.status == UNKNOWN and "gone.json: missing" in k.detail, k.detail
    own.write_bytes(other.read_bytes())
    assert run(entries())["K-12"].status == WARN, "control: with its own list"


def test_what_a_list_says_of_itself_is_said_once(tmp_path):
    p = tmp_path / "kernel-modules.json"
    p.write_text("no list")
    lst = km.KernelModulesList.load(p)
    assert len(lst.skipped) == 1 and km.KernelModulesList.union([lst, km.KernelModulesList.load(p)]).skipped == lst.skipped


def test_k12_does_not_apply_to_a_general_start():
    assert run(entries(G018), vec=G018)["K-12"].status == NA


@pytest.mark.parametrize("words,listed", [
    ("ima_policy=critical_data", []),
    ("ima_policy=critical_data ima_policy=critical_data", []),
    ("ima_appraise=log ima_appraise_tcb ima_canonical_fmt", []),
    ("ima_policy=critical_data|tcb", ["ima_policy=critical_data|tcb"]),
    ("ima-policy=tcb", ["ima-policy=tcb"]),
    ("ima_policy", ["ima_policy"]),
    ("ima_policy=", ["ima_policy="]),
    ("ima_tcb ima_hash=sha1 ima_template=ima ima_template_fmt=d|n", ["ima_tcb", "ima_hash=sha1", "ima_template=ima",
                                                                       "ima_template_fmt=d|n"]),
])
def test_the_ima_words_that_may_change_what_is_measured(words, listed):
    from tgos.policy import cmdline as kcmd
    assert km.ima_words(kcmd.parse(f"root=UUID=x ro {words}")) == listed


def test_k12_passes_with_ima_policy_critical_data_and_is_open_with_another_ima_policy():
    critical = with_entries(buf_entry("kernel_version", K736.encode()), at=1)
    c = run(critical, log=with_words("ima_policy=critical_data"))
    assert c["K-10"].status == PASS and c["K-12"].status == PASS, (c["K-10"].detail, c["K-12"].detail)
    c = run(critical, log=with_words("ima_policy=critical_data|tcb"))
    assert c["K-10"].status == PASS and c["K-12"].status == UNKNOWN, c["K-12"].detail
    assert "ima_policy=critical_data|tcb" in c["K-12"].detail


def test_k12_shows_the_local_note_only_in_local_mode():
    assert "own lists" not in run(entries(), mode="remote")["K-12"].detail
    for es in (entries(), None):                                                  # warn, and unknown without a list
        assert "Read from this PC's own lists" in run(es, mode="local")["K-12"].detail


# --- the seal carries the bound entries, and only an ok seal ------------------------------------------------------------
def test_an_ok_seal_carries_the_bound_entries_and_never_shows_them():
    log = ima.parse(S.raw_ima("fc45-generic"))
    ev = tcg.parse(S.raw_log("fc45-generic"))
    seal = ima.check_boot_aggregate(log, len(log.entries) - 1, ev)
    assert seal.state == ima.SEAL_OK and seal.entries == log.entries[:-1]
    assert "entries" not in seal.to_dict() and json.dumps(seal.to_dict())
    bad = ima.check_boot_aggregate(log, len(log.entries), tcg.parse(S.raw_log("fc45-uki")))
    assert bad.state == ima.SEAL_MISMATCH and bad.entries == []


def test_a_seal_checked_against_the_tpms_own_pcrs_carries_entries_only_when_ok():
    """D-107: when the event log leaves PCRs out, the seal compares boot_aggregate with the TPM's own PCR 0-9."""
    log = ima.parse(S.raw_ima("fc45-generic"))
    ev = tcg.parse(S.raw_log("fc45-generic"))
    tpm = ev.replay("sha256")
    seal = ima.check_boot_aggregate(log, len(log.entries) - 1, ev, tpm_pcrs=dict(tpm))
    assert seal.state == ima.SEAL_OK and seal.entries == log.entries[:-1]
    bad = ima.check_boot_aggregate(log, len(log.entries), ev, tpm_pcrs={p: bytes(32) for p in range(10)})
    assert bad.state == ima.SEAL_MISMATCH and bad.entries == []


def test_the_local_collector_passes_the_bound_entries(monkeypatch, tmp_path):
    raw = (V018 / "ima.bin").read_bytes()
    later = raw + file_entry(hashlib.sha256(b"after the PCR read").digest())
    out = S._local(monkeypatch, tmp_path, (V018 / "eventlog.bin").read_bytes(), S.quoted_pcrs(V018.name), later)
    assert out.context.boot_seal == "ok", out.context.boot_seal_detail
    assert len(out.context.ima_entries) == len(ima.parse(raw).entries)      # the later entry is not bound


def test_k12_through_the_real_verifier(vfy):  # noqa: F811
    log = (V018 / "eventlog.bin").read_bytes()
    res = honest(vfy, V018.name, log)
    k = S.by_id(res)["K-12"]
    assert k["status"] == WARN and k["evidence"]["files_known"] == 102, k["detail"]
    assert "entries" not in res["boot"]["boot_seal"] and verdict(res)["state"] in ("met", "met_on_virtual_tpm")


# --- tools/kernelmodules.py ---------------------------------------------------------------------------------------------
def _module(path: Path, data: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)


def test_add_reads_a_root_merges_a_second_image_and_verify_accepts_it(tmp_path, capsys):
    kdir = tmp_path / "root" / "usr/lib/modules/7.0.0-t"
    _module(kdir / "kernel/a.ko", b"module a")
    _module(kdir / "extra/b.ko.xz", lzma.compress(b"module b"))
    _module(kdir / "extra/c.ko.gz", gzip.compress(b"module c", mtime=0))
    _module(kdir / "modules.dep", b"not a module")
    (tmp_path / "outside.ko").write_bytes(b"a file outside the image's modules")
    os.symlink(tmp_path / "outside.ko", kdir / "kernel/link.ko")                     # a link is never followed
    lst = tmp_path / "kernel-modules.json"
    assert tool.main(["add", "--image", "tgos", "--release", "0.1.9", "--list", str(lst), "--root",
                      str(tmp_path / "root")]) == 0, capsys.readouterr().out
    k = km.KernelModulesList.load(lst).kernels[0]
    sha = lambda b: hashlib.sha256(b).hexdigest()  # noqa: E731
    assert k.files == {sha(b"module a"): "kernel/a.ko", sha(lzma.compress(b"module b")): "extra/b.ko.xz",
                       sha(gzip.compress(b"module c", mtime=0)): "extra/c.ko.gz"}
    assert k.unpacked == {sha(b"module b"): "extra/b.ko.xz", sha(b"module c"): "extra/c.ko.gz"}
    _module(tmp_path / "root2/usr/lib/modules/7.0.0-t/extra/nvidia.ko", b"nvidia")
    assert tool.main(["add", "--image", "tgos-nvidia", "--release", "0.1.9", "--list", str(lst), "--root",
                      str(tmp_path / "root2")]) == 0
    lst2 = km.KernelModulesList.load(lst)
    assert len(lst2.kernels) == 1 and lst2.kernels[0].images == ("tgos", "tgos-nvidia")
    assert lst2.kernels[0].releases == ("0.1.9",) and len(lst2.kernels[0].files) == 4
    assert tool.main(["verify", "--list", str(lst)]) == 0


def test_verify_refuses_a_list_not_written_as_add_writes_it(tmp_path, capsys):
    lst = tmp_path / "kernel-modules.json"
    data = {"format": km.FORMAT, "description": tool.DESCRIPTION, "kernels": [
        {"kernel_version": "7.0.0-t", "images": ["tgos"], "releases": [], "sources": [], "withdrawn": "",
         "modules": {"b" * 64: "kernel/b.ko", "a" * 64: "kernel/a.ko"}, "unpacked": {}}]}
    lst.write_text(json.dumps(data, indent=1) + "\n")
    assert tool.main(["verify", "--list", str(lst)]) == 1 and "not written as `add` writes it" in capsys.readouterr().out
    lst.write_text(tool.canonical(data))
    assert tool.main(["verify", "--list", str(lst)]) == 0
    data["kernels"].append(dict(data["kernels"][0]))
    lst.write_text(tool.canonical(data))
    assert tool.main(["verify", "--list", str(lst)]) == 1 and "named 2 times" in capsys.readouterr().out


def _layer(members: list[tuple]) -> bytes:
    """A gzip tar layer: (name, data) a file, (name, None, target) a hard link, (name, "sym", target) a symbolic link."""
    out = io.BytesIO()
    with tarfile.open(fileobj=out, mode="w:gz") as tar:
        for m in members:
            ti = tarfile.TarInfo(m[0])
            if len(m) == 3:
                ti.type, ti.linkname = (tarfile.SYMTYPE if m[1] == "sym" else tarfile.LNKTYPE), m[2]
                tar.addfile(ti)
            else:
                ti.size = len(m[1])
                tar.addfile(ti, io.BytesIO(m[1]))
    return out.getvalue()


def _registry(monkeypatch, layers: list[bytes]) -> str:
    import bootfiles as b
    blobs = {"sha256:" + hashlib.sha256(x).hexdigest(): x for x in layers}
    manifest = {"layers": [{"digest": "sha256:" + hashlib.sha256(x).hexdigest(),
                            "mediaType": "application/vnd.oci.image.layer.v1.tar+gzip"} for x in layers]}
    monkeypatch.setattr(b, "_open_image", lambda ref: ("registry.test", "tgos", "token", manifest, {}))
    monkeypatch.setattr(b, "_get", lambda url, token, accept=None: io.BytesIO(blobs[url.rsplit("/", 1)[1]]))
    return "registry.test/tgos@sha256:" + "0" * 64


def test_the_registry_reader_applies_whiteouts_opaque_directories_and_links(monkeypatch):
    K = "usr/lib/modules/7.0.0-t/"
    ref = _registry(monkeypatch, [
        _layer([(K + "kernel/a.ko", b"a"), (K + "kernel/b.ko", b"b"), (K + "kernel/d/e.ko", b"e"),
                (K + "kernel/h.ko", None, K + "kernel/a.ko"), ("sysroot/x/c.ko.xz", lzma.compress(b"c")),
                (K + "extra/c.ko.xz", None, "sysroot/x/c.ko.xz")]),
        _layer([(K + "kernel/.wh.b.ko", b""), (K + "kernel/d/f.ko", b"f"), (K + "kernel/d/.wh..wh..opq", b""),
                (K + "kernel/a.ko", "sym", "/elsewhere/a.ko")]),
    ])
    got = tool.registry_modules(ref)["7.0.0-t"]
    sha = lambda b: hashlib.sha256(b).hexdigest()  # noqa: E731
    assert got == {"kernel/h.ko": (sha(b"a"), ""), "kernel/d/f.ko": (sha(b"f"), ""),
                   "extra/c.ko.xz": (sha(lzma.compress(b"c")), sha(b"c"))}


@pytest.mark.parametrize("members,why", [
    ([("lib/modules/7.0.0-t/kernel/a.ko", b"a")], "below /lib"),
    ([("sysroot/objects/ab.file", b"a"), ("usr/lib/modules/7.0.0-t/kernel/a.ko", None, "sysroot/objects/ab.file")],
     "hard link"),
], ids=["lib", "link-to-no-module"])
def test_the_registry_reader_refuses_what_it_cannot_follow(monkeypatch, members, why):
    ref = _registry(monkeypatch, [_layer(members)])
    with pytest.raises(SystemExit, match=why):
        tool.registry_modules(ref)


def test_the_registry_reader_checks_each_layers_digest(monkeypatch):
    import bootfiles as b
    layer = _layer([("usr/lib/modules/7.0.0-t/kernel/a.ko", b"a")])
    ref = _registry(monkeypatch, [layer])
    monkeypatch.setattr(b, "_get", lambda url, token, accept=None: io.BytesIO(
        _layer([("usr/lib/modules/7.0.0-t/kernel/a.ko", b"another module")])))
    with pytest.raises(SystemExit, match="does not have its digest"):
        tool.registry_modules(ref)



# --- the independent review's proof tests (evidence/ima-modules/e374/review/REPORT.md) ---------------------------------
BASH = file_entry(hashlib.sha256(b"/usr/bin/bash").digest(), "/usr/bin/bash")


def test_rk1_after_a_loaded_policy_another_file_leaves_k12_open():
    k = run(with_entries(buf_entry("ima_policy_loaded", b"measure func=BPRM_CHECK\n"), BASH))["K-12"]
    assert k.status == UNKNOWN and k.evidence["unknown_count"] == 1 and k.evidence["unknown_firm"] == 0, k.detail


def test_rk1_with_ima_policy_tcb_another_file_leaves_k12_open():
    k = run(with_entries(BASH), log=with_words("ima_policy=tcb"))["K-12"]
    assert k.status == UNKNOWN and "ima_policy=tcb" in k.detail, k.detail


@pytest.mark.parametrize("opener", [
    buf_entry("ima_policy_loaded", b"measure func=MODULE_CHECK\n"),
    S.ima_entry("ima-ng", [b"sha256:\x00" + bytes(32), b"/x\x00"], violation=True),
    file_entry(hashlib.sha256(b"x").digest(), pcr=11),
], ids=["policy-loaded", "violation", "other-pcr"])
def test_rk1_an_unlisted_module_before_anything_opens_the_result_still_fails(opener):
    """Root can extend PCR 10, but only after the kernel's own entries: an opener it appends cannot cover an unlisted
    module that the kernel recorded earlier."""
    unlisted = file_entry(hashlib.sha256(b"a module built on this PC").digest(), "/tmp/m.ko")
    k = run(with_entries(unlisted, opener))["K-12"]
    assert k.status == FAIL and k.evidence["unknown_firm"] == 1, k.detail
    k = run(with_entries(opener, unlisted))["K-12"]
    assert k.status == UNKNOWN and k.evidence["unknown_firm"] == 0, k.detail


def test_rk2_many_violations_keep_the_result_small():
    v = S.ima_entry("ima-ng", [b"sha256:\x00" + bytes(32), b"/x\x00"], violation=True)
    k = run(with_entries(*[v] * 60_000, *[file_entry(hashlib.sha256(bytes([i % 256, i // 256])).digest(),
                                                     pcr=12 + i) for i in range(300)]))["K-12"]
    size = len(json.dumps(k.to_dict()))
    assert k.status == UNKNOWN and size < 64 * 1024 and k.evidence["open_count"] == 60_300, size
    assert len(k.evidence["open"]) == km.MAX_SHOWN and "and 60297 more" in k.detail
    assert k.detail.count("is a violation") == 3                                   # the detail names the first three


@pytest.mark.parametrize("entry", [
    {"kernel_version": K736, "withdrawn": "flaw"},                                  # no "modules" key
    {"kernel_version": K736, "modules": {}, "withdrawn": "flaw " * 80},             # reason over 300 characters
], ids=["no-modules", "long-reason"])
def test_rk3_a_list_with_an_unreadable_part_is_not_judged(tmp_path, entry):
    good = {"kernel_version": K736, "modules": KERNEL.files}
    p = tmp_path / "kernel-modules.json"
    p.write_text(json.dumps({"format": km.FORMAT, "kernels": [good, entry]}))
    wk = WellKnownKeys.load()
    wk.kernel_modules = km.KernelModulesList.load(p)
    k = run(entries(), wk=wk)["K-12"]
    assert k.status == UNKNOWN and "could not read" in k.detail and k.evidence["skipped"], k.detail


def test_a_module_list_with_a_key_twice_is_not_read(tmp_path):
    """Two readers of the same file must not see two different lists (D-466)."""
    p = tmp_path / "kernel-modules.json"
    kernel = json.dumps({"kernel_version": K736, "modules": KERNEL.files, "withdrawn": "a flaw"})
    p.write_text('{"format": "%s", "kernels": [%s]}' % (km.FORMAT, kernel[:-1] + ', "withdrawn": null}'))
    lst = km.KernelModulesList.load(p)
    assert lst.kernels == [] and "(unreadable)" in lst.label and lst.skipped
    p.unlink()
    assert km.KernelModulesList.load(p).label == "kernel-modules.json (missing)" and km.KernelModulesList.load(p).skipped == []
    p.symlink_to("nothing.json")                    # there, and not readable: no missing list
    lst = km.KernelModulesList.load(p)
    assert "(unreadable)" in lst.label and lst.skipped == ["kernel-modules.json: a link to nothing"]


@pytest.mark.parametrize("outside", [{"withdrawn": ["a flaw"]}, {"notes": {"withdrawals": "a flaw"}}])
def test_a_withdrawal_outside_the_module_lists_kernels_is_named(tmp_path, outside):
    p = tmp_path / "kernel-modules.json"
    p.write_text(json.dumps({"format": km.FORMAT, "kernels": [{"kernel_version": K736, "modules": KERNEL.files}], **outside}))
    wk = WellKnownKeys.load()
    wk.kernel_modules = km.KernelModulesList.load(p)
    assert wk.kernel_modules.skipped == ["kernel-modules.json: a withdrawal outside the kernels"]
    assert run(entries(), wk=wk)["K-12"].status == UNKNOWN


def test_a_withdrawal_in_an_installed_deployments_list_wins(tmp_path, monkeypatch):
    """`tgos status` on an ostree system reads every installed deployment's list too (a rollback boots an older one)."""
    ref = tmp_path / "deploy" / "usr/lib/tgos/data/reference"
    ref.mkdir(parents=True)
    (ref / "kernel-modules.json").write_text(json.dumps({"format": km.FORMAT, "kernels": [
        {"kernel_version": K736, "modules": {}, "withdrawn": "a module with a known flaw"}]}))
    monkeypatch.setattr(bootfiles, "local_boot_files_sources", lambda: [ref / "boot-files.json"])
    k = run(entries())["K-12"]
    assert k.status == FAIL and "withdrawn: a module with a known flaw" in k.detail, k.detail
    assert "installed kernel-module list" in k.evidence["reference"]


def test_the_list_of_another_installed_version_that_is_a_link_to_nothing_is_named(tmp_path, monkeypatch):
    monkeypatch.setattr(bootfiles, "local_boot_files_sources", lambda: [tmp_path / "boot-files.json"])
    assert km.kernel_modules_for(WellKnownKeys.load()).skipped == [], "control: none is there"
    (tmp_path / "kernel-modules.json").symlink_to("nothing.json")
    assert km.kernel_modules_for(WellKnownKeys.load()).skipped == ["kernel-modules.json: a link to nothing"]


def test_the_list_limits(tmp_path, monkeypatch):
    p = tmp_path / "kernel-modules.json"
    monkeypatch.setattr(km, "MAX_MODULES", 2)
    monkeypatch.setattr(km, "MAX_KERNELS", 2)
    ks = [{"kernel_version": f"7.0.{i}-t", "modules": {f"{i:064x}": "kernel/a.ko"}} for i in range(3)]
    ks[0]["modules"] = {f"{j:064x}": f"kernel/{j}.ko" for j in range(3)}
    p.write_text(json.dumps({"format": km.FORMAT, "kernels": ks}))
    lst = km.KernelModulesList.load(p)
    assert [k.kernel_version for k in lst.kernels] == ["7.0.1-t"] and len(lst.skipped) == 2, lst.skipped


KD = "usr/lib/modules/7.0.0-t/"


@pytest.mark.parametrize("layers", [
    [[(KD + "kernel/d/a.ko", b"a")], [(KD + "kernel/d", "sym", "/elsewhere")]],
    [[(KD + "kernel/d/a.ko", b"a")], [(KD + "kernel/d", b"now a file")]],
    [[(KD + "kernel/a.ko", b"a")], [("usr/lib/modules/7.0.0-t", "sym", "/elsewhere")]],
    [[(KD + "kernel/a.ko", b"a")], [(".wh..wh..opq", b"")]],
    [[(KD + "kernel/a.ko", b"a")], [("usr/.wh.lib", b"")]],
], ids=["dir-to-link", "dir-to-file", "kernel-dir-to-link", "root-opaque", "whiteout-above"])
def test_rk4_no_digest_of_a_removed_module_is_listed(monkeypatch, layers):
    ref = _registry(monkeypatch, [_layer(x) for x in layers])
    assert tool.registry_modules(ref) == {}


@pytest.mark.parametrize("link,target", [
    ("opt/l", "/" + KD + "kernel"),                  # a link to the modules
    ("opt/l", "../usr/lib"),                         # a link above them, relative
    ("opt/l", "/"),                                  # the root
    ("opt/m", "/opt/l"),                             # a chain: opt/m -> opt/l -> the modules
    (KD + "kernel/sub", "/opt"),                     # a link inside the modules
], ids=["to-modules", "above-relative", "root", "chain", "inside"])
def test_rk4b_a_write_through_a_link_near_the_modules_is_refused(monkeypatch, link, target):
    first = [(KD + "kernel/a.ko", b"old"), ("opt/l", "sym", "/" + KD + "kernel")] if link == "opt/m" else \
        [(KD + "kernel/a.ko", b"old")]
    ref = _registry(monkeypatch, [_layer(first + [(link, "sym", target)]), _layer([(link + "/a.ko", b"new")])])
    with pytest.raises(SystemExit, match="through the link"):
        tool.registry_modules(ref)


def test_a_write_through_a_link_elsewhere_is_read():
    """A link that leads nowhere near the modules (/var/run -> /run in every Fedora image) changes nothing."""
    import pytest as _p  # noqa: F401
    links = {"var/run": (0, "run")}
    assert tool._through_link("var/run/x.ko", links) is None
    assert tool._through_link("lib/x", {"lib": (0, "usr/lib")}) == "lib"


def test_rk5_a_whiteout_applies_to_lower_layers_only(monkeypatch):
    ref = _registry(monkeypatch, [_layer([(KD + "kernel/a.ko", b"a"), (KD + "kernel/.wh.a.ko", b"")])])
    assert "7.0.0-t" in tool.registry_modules(ref)


@pytest.mark.parametrize("word", ["ima_tcbx", "ima-tcb1", "ima_tcb=0"])
def test_rk6_ima_tcb_is_matched_by_prefix_as_setup_does(word):
    from tgos.policy import cmdline as kcmd
    assert km.ima_words(kcmd.parse(f"ro {word}")) == [word]


def test_rk7_a_home_path_does_not_reach_the_result():
    k = run(with_entries(file_entry(hashlib.sha256(b"m").digest(), "/var/home/alice/build/m.ko")))["K-12"]
    assert k.status == FAIL and "alice" not in json.dumps(k.to_dict()) and "m.ko" in k.detail


def test_relabelling_a_template_never_hides_an_unlisted_entry():
    """The template's name is not in the digest IMA extends, so an attester can relabel an entry: no label makes an
    unlisted digest count as listed."""
    import itertools
    d = hashlib.sha256(b"unlisted").digest()
    base = entries()
    ids = sorted(ima.KNOWN_FIELDS)
    for raw in (file_entry(d), buf_entry("init_module", d)):
        e = with_entries(raw)[-1]
        n = len(e.fields)
        names = [t for t, fl in ima.TEMPLATE_FIELDS.items() if len(fl) == n] + ["zz", "ima-zz"]
        names += ["|".join(p) for p in itertools.product(ids, repeat=n)]
        for t in names:
            f = judge(base + [dataclasses.replace(e, template=t, index=len(base))])
            assert f.unknown_count or f.open or f.wrong, t


def test_k12_through_the_real_verifier_judges_only_what_the_quote_binds(vfy):  # noqa: F811
    from test_bootpath_r4 import runtime
    from tgos.evidence import REQUIRED_BOUND_PCRS
    log = (V018 / "eventlog.bin").read_bytes()
    ima_bytes = S.ima_with_boot_aggregate(S.raw_ima(V018.name), S.aggregate(log))
    pcrs = S.quoted_pcrs(V018.name)
    pcrs.update({p: v for p, v in tcg.parse(log).replay("sha256").items() if p in REQUIRED_BOUND_PCRS})
    pcrs[10] = ima.parse(ima_bytes).replay_prefixes()[-1]
    later = ima_bytes + file_entry(hashlib.sha256(b"loaded after the quote").digest(), "/tmp/late.ko")
    res = S.appraise(vfy, V018.name, log, pcrs, later, runtime=runtime(V018.name))
    assert res["quote"]["ok"] and res["boot"]["boot_seal"]["state"] == "ok", res["boot"]["boot_seal"]
    k = S.by_id(res)["K-12"]
    assert k["status"] == WARN and k["evidence"]["judged"] == 102 and "late.ko" not in k["detail"], k["detail"]


def test_k12_through_the_real_verifier_needs_an_intact_seal(vfy):  # noqa: F811
    from test_bootpath_r4 import runtime
    from tgos.evidence import REQUIRED_BOUND_PCRS
    log = (V018 / "eventlog.bin").read_bytes()
    ima_bytes = S.ima_with_boot_aggregate(S.raw_ima(V018.name), hashlib.sha256(b"another boot").digest())
    pcrs = S.quoted_pcrs(V018.name)
    pcrs.update({p: v for p, v in tcg.parse(log).replay("sha256").items() if p in REQUIRED_BOUND_PCRS})
    pcrs[10] = ima.parse(ima_bytes).replay_prefixes()[-1]
    res = S.appraise(vfy, V018.name, log, pcrs, ima_bytes, runtime=runtime(V018.name))
    assert res["quote"]["ok"] and res["boot"]["boot_seal"]["state"] == "mismatch", res["boot"]["boot_seal"]
    k = S.by_id(res)["K-12"]
    assert k["status"] == UNKNOWN and "boot_aggregate seal" in k["detail"], k["detail"]

if __name__ == "__main__":
    sys.exit(pytest.main([__file__, "-q"]))


# --- KI-136: a renamed IMA template ----------------------------------------------------------------------------------
RENAMES = ("ima-ngv2", "ima-sig", "ima-buf", "ima-ng", "ima", "ima-modsig", "d|n-ng", "d-ng|n-ng", "d-ngv2|n-ng",
           "n-ng|d-ng", "d-ng|buf", "buf|d-ng", "d-ngv2|buf", "d-ng|n-ng|buf", "n-ng|d-ng|buf", "buf|d-ng|n-ng",
           "d-ng|buf|n-ng", "d-ng|n-ng|sig", "x", "ima-ng ")


def _renamed(es: list, index: int, name: str) -> list:
    """The list with entry `index` under another template name: the template data and its digest stay the kernel's, so
    the list still replays to the quoted PCR 10 (the name is outside the template digest, KI-136)."""
    import struct
    out = bytearray()
    for e in es:
        n = (name if e.index == index else e.template).encode()
        out += struct.pack("<I", e.pcr) + e.template_digest + struct.pack("<I", len(n)) + n
        out += struct.pack("<I", len(e.hash_input)) + e.hash_input
    return ima.parse(bytes(out)).entries


RANK = {PASS: 2, WARN: 1}          # a rename may turn fail into unknown (D-133); it must never reach pass or warn


@pytest.mark.parametrize("case", ["genuine", "unknown module", "critical data"])
def test_ki136_a_renamed_entry_never_makes_k12_better(case):
    """KI-136: the attester can rename any entry's template, and the list still replays. test_relabelling_a_template_never_
    hides_an_unlisted_entry tries every label on the unlisted entry itself; this test renames each entry of the 0.1.8 list
    in turn and runs the whole evaluation. K-12 splits an entry by its name,
    so a rename can make an entry unreadable (open), turn its digest into another one (unknown) or leave it as it was;
    it can never make a module known that was not. Like an entry that root appends, it can turn fail into unknown (an
    unreadable entry before the unknown module opens the list), never into pass or warn (D-133)."""
    d, _ = a_listed("unpacked")
    extra = {"genuine": (), "unknown module": (file_entry(hashlib.sha256(b"not a module of 0.1.8").digest()),),
             "critical data": (buf_entry("kernel_version", K736.encode()), buf_entry("init_module", bytes.fromhex(d)))}
    es = with_entries(*extra[case], at=1 if case == "critical data" else None)
    base_f, base = judge(es), run(es)["K-12"].status
    known = lambda f: f.files_known + f.buffers_known                     # noqa: E731
    seen = set()
    for e in es[1:]:
        for name in RENAMES:
            if name == e.template:
                continue
            try:
                es2 = _renamed(es, e.index, name)
            except ima.ImaLogError:
                continue                                                  # the verifier refuses such a list outright
            f = judge(es2)
            assert known(f) <= known(base_f), (case, e.index, name)
            if e.index == es[-1].index or e.index == 1:                  # the full evaluation for the entries that matter
                status = run(es2)["K-12"].status
                assert status not in RANK or RANK[status] <= RANK.get(base, -1), (case, e.index, name, status, base)
                seen.add(status)
    assert seen, case
