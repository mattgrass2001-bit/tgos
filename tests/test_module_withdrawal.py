"""E-376, D-134 (TGOS-REV-1): a release can withdraw one of its own kernel modules after publishing it, for example a
driver with a known flaw. The module stays in data/reference/kernel-modules.json; `withdrawn_modules` holds the SHA-256 of
its file and of its contents, with a reason. K-12 then names it, with the reason, wherever a protected start read it for
loading, and fails as for an unknown module.

Genuine data: the 0.1.8 protected start of tests/vectors (VIRTUAL) and the list read from the published 0.1.8 images.
"""
from __future__ import annotations

import dataclasses
import hashlib
import json

import pytest

import test_ima_seal as S
import test_kernel_modules as T
from test_bootpath_r4 import honest, verdict, vfy  # noqa: F401  (module fixture: SimTPM + the real Verifier)
from tgos.policy import bootfiles, kernelmodules as km
from tgos.policy.checks import FAIL, PASS, UNKNOWN, WARN
from tgos.policy.wellknown import WellKnownKeys

K736, KERNEL = T.K736, T.KERNEL
FUSE = "kernel/fs/fuse/fuse.ko"                 # entry 1 of the genuine 0.1.8 protected start
FLAW = "CVE-2099-0001: an example flaw in this module"


def digests_of(path: str, kernel: km.KernelModules = KERNEL) -> list[str]:
    """Every digest the list gives `path`: the file's, and for a compressed module its contents', as `withdraw` takes them."""
    return [d for table in (kernel.files, kernel.unpacked) for d, p in table.items() if p == path]


def without(*paths: str, reason: str = FLAW, kernel: km.KernelModules = KERNEL) -> WellKnownKeys:
    """WellKnownKeys whose module list withdraws `paths` from the 7.3.6 list."""
    wk = WellKnownKeys.load()
    pulled = {d: reason for p in paths for d in digests_of(p, kernel)}
    wk.kernel_modules = km.KernelModulesList([dataclasses.replace(kernel, withdrawn_modules=pulled)])
    return wk


def digest_of(path: str, table: dict[str, str]) -> str:
    return next(d for d, p in table.items() if p == path)


def not_loaded(kind: str) -> tuple[str, str]:
    """(digest, path) of a listed module that the genuine start did not load: uncompressed file or compressed contents."""
    loaded = {e.event_digest()[1].hex() for e in T.entries()[1:]}
    table = KERNEL.unpacked if kind == "unpacked" else KERNEL.files
    return next((d, p) for d, p in table.items()
                if digest_of(p, KERNEL.files) not in loaded and (kind == "unpacked" or p.endswith(".ko")))


# --- the genuine start -----------------------------------------------------------------------------------------------------
def test_the_genuine_start_loaded_fuse_first():
    first = T.entries()[1]
    assert KERNEL.files[first.event_digest()[1].hex()] == FUSE


def test_a_module_the_genuine_start_loaded_fails_k12_once_withdrawn():
    before = T.run(T.entries())
    after = T.run(T.entries(), wk=without(FUSE))
    k = after["K-12"]
    assert before["K-12"].status == WARN and k.status == FAIL, k.detail
    assert f"entry 1 {FUSE!r}: {FLAW}" in k.detail and "withdrew for " + K736 in k.detail, k.detail
    assert "has not withdrawn" in k.detail and "keep user space from loading it" in k.remediation
    ev = k.evidence
    assert (ev["withdrawn_count"], ev["withdrawn_firm"], ev["unknown_count"]) == (1, 1, 0)
    assert ev["withdrawn_modules"] == [{"index": 1, "kind": "file", "module": FUSE, "sha256": digests_of(FUSE)[0],
                                        "reason": FLAW}]
    assert ev["files_known"] == before["K-12"].evidence["files_known"] - 1
    assert after["verdict"]["state"] == before["verdict"]["state"] == "met"           # shown, not counted (D-133)


def test_withdrawing_a_module_the_start_did_not_load_changes_nothing():
    _, path = not_loaded("file")
    k = T.run(T.entries(), wk=without(path))["K-12"]
    assert k.status == WARN and k.evidence["withdrawn_count"] == 0 and "withdr" not in k.detail, k.detail
    passing = T.with_entries(T.buf_entry("kernel_version", K736.encode()), at=1)
    assert T.run(passing, wk=without(path))["K-12"].status == PASS


@pytest.mark.parametrize("kind", ["unpacked", "file"])
def test_a_module_loaded_from_memory_is_withdrawn_by_its_path(kind):
    """init_module receives a compressed module's contents, or an uncompressed file as it is: both name the path."""
    digest, path = not_loaded(kind)
    es = T.with_entries(T.buf_entry("init_module", bytes.fromhex(digest)))
    assert T.run(es)["K-12"].evidence["buffers_known"] == 1
    k = T.run(es, wk=without(path))["K-12"]
    assert k.status == FAIL and k.evidence["withdrawn_modules"][0]["kind"] == "init_module", k.detail
    assert path in k.detail and k.evidence["buffers_known"] == 0


def test_a_compressed_modules_file_is_withdrawn_by_the_same_path():
    digest, path = not_loaded("unpacked")
    k = T.run(T.with_entries(T.file_entry(bytes.fromhex(digest_of(path, KERNEL.files)))), wk=without(path))["K-12"]
    assert k.status == FAIL and k.evidence["withdrawn_modules"][0] == {
        "index": len(T.entries()), "kind": "file", "module": path, "sha256": digest_of(path, KERNEL.files),
        "reason": FLAW}, k.detail


# --- what leaves the result open ---------------------------------------------------------------------------------------------
OPENER = T.buf_entry("ima_policy_loaded", b"measure func=FILE_CHECK\n")


def test_after_an_opener_a_withdrawn_module_leaves_k12_open():
    """After a new policy a file entry need not be a module read for loading (tcb records files root reads)."""
    digest, path = not_loaded("file")
    k = T.run(T.with_entries(OPENER, T.file_entry(bytes.fromhex(digest))), wk=without(path))["K-12"]
    assert k.status == UNKNOWN and (k.evidence["withdrawn_count"], k.evidence["withdrawn_firm"]) == (1, 0), k.detail
    assert "withdrew for " + K736 in k.detail and "after the first of these" in k.detail, k.detail


def test_an_opener_root_appends_cannot_cover_a_withdrawn_module_the_kernel_recorded():
    k = T.run(T.with_entries(OPENER), wk=without(FUSE))["K-12"]
    assert k.status == FAIL and k.evidence["withdrawn_firm"] == 1, k.detail


def test_with_an_ima_word_on_the_line_no_withdrawn_module_is_firm():
    k = T.run(T.entries(), wk=without(FUSE), log=T.with_words("ima_policy=tcb"))["K-12"]
    assert k.status == UNKNOWN and k.evidence["withdrawn_firm"] == 0 and k.evidence["withdrawn_count"] == 1, k.detail


def test_many_withdrawn_modules_keep_the_result_small():
    paths = sorted(KERNEL.files.values())
    es = T.with_entries(*[T.file_entry(bytes.fromhex(d)) for d in list(KERNEL.files)[:300]])
    k = T.run(es, wk=without(*paths, reason="x" * 300))["K-12"]
    assert k.status == FAIL and len(k.evidence["withdrawn_modules"]) == km.MAX_SHOWN, k.detail
    assert k.evidence["withdrawn_count"] >= 300 and len(json.dumps(k.to_dict())) < 64 * 1024
    assert k.detail.count("x" * 300) == 3                                # three named, each reason whole (RW76-5)


def test_a_reason_and_a_path_are_shown_cleaned():
    wk = WellKnownKeys.load()
    kernel = dataclasses.replace(KERNEL, files={**KERNEL.files, "ab" * 32: "kernel/\x1b[31mbad.ko"},
                                 withdrawn_modules={"ab" * 32: "flaw\nnext line"})
    wk.kernel_modules = km.KernelModulesList([kernel])
    k = T.run(T.with_entries(T.file_entry(bytes.fromhex("ab" * 32))), wk=wk)["K-12"]
    assert k.status == FAIL and "\\u001b" not in json.dumps(k.to_dict()) and "\n" not in k.detail
    assert k.evidence["withdrawn_modules"][0]["reason"] == "flaw?next line"


# --- the lists -------------------------------------------------------------------------------------------------------------
def test_a_withdrawal_in_any_list_wins_over_a_list_that_still_names_the_module():
    only = km.KernelModules(K736, {}, {}, withdrawn_modules={digests_of(FUSE)[0]: FLAW})
    for order in ([KERNEL, only], [only, KERNEL]):
        merged, _ = km.KernelModulesList(order).for_kernel(K736)
        assert merged.withdrawal(digests_of(FUSE)[0]) == FLAW and merged.files == KERNEL.files
    wk = WellKnownKeys.load()
    wk.kernel_modules = km.KernelModulesList([KERNEL, only])
    assert T.run(T.entries(), wk=wk)["K-12"].status == FAIL


def test_a_module_withdrawn_in_an_installed_deployments_list_wins(tmp_path, monkeypatch):
    """`tgos status` reads every installed deployment's list too: an update's list can withdraw a module of the running one."""
    ref = tmp_path / "deploy" / "usr/lib/tgos/data/reference"
    ref.mkdir(parents=True)
    (ref / "kernel-modules.json").write_text(json.dumps({"format": km.FORMAT, "kernels": [
        {"kernel_version": K736, "modules": {}, "withdrawn_modules": {digests_of(FUSE)[0]: FLAW}}]}))
    monkeypatch.setattr(bootfiles, "local_boot_files_sources", lambda: [ref / "boot-files.json"])
    k = T.run(T.entries())["K-12"]
    assert k.status == FAIL and FLAW in k.detail, k.detail


D = "ab" * 32


@pytest.mark.parametrize("withdrawn", [
    [D], {D: ""}, {D: "   "}, {D: 7}, {D: "x" * 301}, {"": FLAW}, {FUSE: FLAW}, {D.upper(): FLAW}, {D[:62]: FLAW},
], ids=["not-an-object", "empty-reason", "blank-reason", "number", "long-reason", "empty-key", "a-path", "upper-case",
        "short-digest"])
def test_a_bad_withdrawal_makes_the_entry_unreadable_and_k12_judges_nothing(tmp_path, withdrawn):
    """A withdrawal that cannot be read may have named a module the start loaded: nothing is judged (as review RK12-3)."""
    p = tmp_path / "kernel-modules.json"
    p.write_text(json.dumps({"format": km.FORMAT, "kernels": [
        {"kernel_version": K736, "modules": KERNEL.files, "unpacked": KERNEL.unpacked},
        {"kernel_version": K736, "modules": {}, "withdrawn_modules": withdrawn}]}))
    lst = km.KernelModulesList.load(p)
    assert lst.skipped and "withdrawn_modules" in lst.skipped[0]
    wk = WellKnownKeys.load()
    wk.kernel_modules = lst
    k = T.run(T.entries(), wk=wk)["K-12"]
    assert k.status == UNKNOWN and "could not read" in k.detail, k.detail


def test_the_published_list_withdraws_the_tls_module_of_7_3_6_and_reads_back_as_written():
    """CVE-2026-145930 (KI-261, D-220). A module that is withdrawn later goes in here, so that no withdrawal comes in, or goes, unseen."""
    withdrawn = {(k.kernel_version, (k.files | k.unpacked)[d]): why for k in T.LIST.kernels for d, why in k.withdrawn_modules.items()}
    assert set(withdrawn) == {(K736, "kernel/net/tls/tls.ko")} and "CVE-2026-145930" in withdrawn[K736, "kernel/net/tls/tls.ko"]
    assert not any(k.withdrawn for k in T.LIST.kernels)
    text = km.DEFAULT_LIST.read_text(encoding="utf-8")
    assert T.tool.canonical(json.loads(text)) == text


# --- tools/kernelmodules.py withdraw ---------------------------------------------------------------------------------------
def small_list(tmp_path) -> tuple:
    p = tmp_path / "kernel-modules.json"
    data = {"format": km.FORMAT, "kernels": [{"kernel_version": "7.0.0-t", "images": ["tgos"], "releases": ["0.1.9"],
                                              "sources": [], "withdrawn": "",
                                              "modules": {"a" * 64: "kernel/a.ko", "b" * 64: "extra/b.ko.xz"},
                                              "unpacked": {"c" * 64: "extra/b.ko.xz"}}]}
    p.write_text(T.tool.canonical(data))
    return p, ["--kernel", "7.0.0-t", "--list", str(p)]


def test_withdraw_writes_the_modules_digests_and_verify_names_it(tmp_path, capsys):
    p, base = small_list(tmp_path)
    assert T.tool.main(["withdraw", *base, "--module", "extra/b.ko.xz", "--reason", "  CVE-2099-0002:   a flaw "]) == 0
    raw = json.loads(p.read_text())
    assert raw["kernels"][0]["withdrawn_modules"] == {"b" * 64: "CVE-2099-0002: a flaw", "c" * 64: "CVE-2099-0002: a flaw"}
    assert T.tool.main(["verify", "--list", str(p)]) == 0
    out = capsys.readouterr().out
    assert f"withdrawn module extra/b.ko.xz ({'b' * 16}...): CVE-2099-0002: a flaw" in out and "c" * 16 in out
    merged, _ = km.KernelModulesList.load(p).for_kernel("7.0.0-t")
    assert merged.withdrawal("c" * 64) == merged.withdrawal("b" * 64) == "CVE-2099-0002: a flaw"
    assert merged.withdrawal("a" * 64) is None


def test_add_keeps_a_withdrawal(tmp_path, capsys):
    p, base = small_list(tmp_path)
    T.tool.main(["withdraw", *base, "--module", "kernel/a.ko", "--reason", FLAW])
    root = tmp_path / "root"
    T._module(root / "usr/lib/modules/7.0.0-t/kernel/a.ko", b"module a")
    assert T.tool.main(["add", "--image", "tgos-nvidia", "--root", str(root), "--list", str(p)]) == 0
    assert json.loads(p.read_text())["kernels"][0]["withdrawn_modules"] == {"a" * 64: FLAW}


@pytest.mark.parametrize("extra,why", [
    (["--module", "kernel/c.ko", "--reason", FLAW], "not a module path of this list"),
    (["--module", "/usr/lib/modules/7.0.0-t/kernel/a.ko", "--reason", FLAW], "not a module path of this list"),
    (["--module", "kernel/a.ko", "--reason", "   "], "--reason must be"),
    (["--module", "kernel/a.ko", "--reason", "flaw \u00e9"], "--reason must be"),
    (["--module", "kernel/a.ko", "--reason", "x" * 301], "--reason must be"),
], ids=["unlisted", "absolute-path", "blank", "not-ascii", "too-long"])
def test_withdraw_refuses_what_would_withdraw_nothing_or_cannot_be_shown(tmp_path, extra, why):
    p, base = small_list(tmp_path)
    before = p.read_text()
    with pytest.raises(SystemExit, match=why):
        T.tool.main(["withdraw", *base, *extra])
    assert p.read_text() == before


def test_withdraw_refuses_an_unknown_kernel_and_a_second_withdrawal(tmp_path):
    p, base = small_list(tmp_path)
    with pytest.raises(SystemExit, match="no list for the kernel 7.0.1-t"):
        T.tool.main(["withdraw", "--kernel", "7.0.1-t", "--list", str(p), "--reason", FLAW])
    T.tool.main(["withdraw", *base, "--module", "kernel/a.ko", "--reason", FLAW])
    with pytest.raises(SystemExit, match="already withdrawn"):
        T.tool.main(["withdraw", *base, "--module", "kernel/a.ko", "--reason", "another"])


def test_withdraw_without_a_module_withdraws_the_kernels_list(tmp_path):
    p, base = small_list(tmp_path)
    assert T.tool.main(["withdraw", *base, "--reason", FLAW]) == 0
    assert km.KernelModulesList.load(p).for_kernel("7.0.0-t")[1] == FLAW
    with pytest.raises(SystemExit, match="already withdrawn"):
        T.tool.main(["withdraw", *base, "--reason", FLAW])


def test_verify_refuses_a_withdrawal_that_names_no_listed_module(tmp_path, capsys):
    p, _ = small_list(tmp_path)
    data = json.loads(p.read_text())
    data["kernels"][0]["withdrawn_modules"] = {"d" * 64: FLAW}
    p.write_text(T.tool.canonical(data))
    assert T.tool.main(["verify", "--list", str(p)]) == 1
    assert f"withdrawn digest {'d' * 16}... is no module of this list" in capsys.readouterr().out


# --- review RW76 ---------------------------------------------------------------------------------------------------------
def test_rw76_1_a_fixed_build_at_the_same_path_is_not_withdrawn(tmp_path, capsys):
    """The withdrawal names the flawed build's bytes, not the path: a release that ships a fixed build of the module for
    the same kernel (an out-of-tree module, say) must not fail K-12."""
    p, root = tmp_path / "l.json", tmp_path / "root"
    mod = root / "usr/lib/modules/7.0.0-t/kernel/a.ko"
    T._module(mod, b"flawed")
    add = ["add", "--image", "tgos", "--root", str(root), "--list", str(p)]
    T.tool.main(add)
    T.tool.main(["withdraw", "--kernel", "7.0.0-t", "--module", "kernel/a.ko", "--reason", FLAW, "--list", str(p)])
    mod.unlink()
    T._module(mod, b"fixed")
    capsys.readouterr()
    assert T.tool.main(add + ["--release", "0.2.0"]) == 0
    assert "kernel/a.ko is a new build of a withdrawn module; this build is not withdrawn" in capsys.readouterr().out
    m, _ = km.KernelModulesList.load(p).for_kernel("7.0.0-t")
    fixed, flawed = (hashlib.sha256(b).hexdigest() for b in (b"fixed", b"flawed"))
    assert m.files[fixed] == m.files[flawed] == "kernel/a.ko"
    assert m.withdrawal(fixed) is None and m.withdrawal(flawed) == FLAW


def test_rw76_2_the_same_bytes_under_another_path_stay_withdrawn():
    d = digests_of(FUSE)[0]
    own = dataclasses.replace(KERNEL, withdrawn_modules={d: FLAW})
    older = km.KernelModules(K736, {d: "extra/fuse.ko"}, {})              # a later list names the bytes otherwise
    wk = WellKnownKeys.load()
    wk.kernel_modules = km.KernelModulesList([own, older])
    k = T.run(T.entries(), wk=wk)["K-12"]
    assert k.status == FAIL and k.evidence["withdrawn_count"] == 1, k.detail


def test_rw76_2_a_withdrawn_digest_no_list_names_is_withdrawn_not_unknown():
    d = hashlib.sha256(b"a flawed module of a release this verifier has no list for").hexdigest()
    wk = WellKnownKeys.load()
    wk.kernel_modules = km.KernelModulesList([KERNEL, km.KernelModules(K736, {}, {}, withdrawn_modules={d: FLAW})])
    k = T.run(T.with_entries(T.file_entry(bytes.fromhex(d))), wk=wk)["K-12"]
    assert k.status == FAIL and k.evidence["unknown_count"] == 0 and k.evidence["withdrawn_count"] == 1, k.detail
    assert "(a digest no list names)" in k.detail


def test_rw76_3_the_fail_text_counts_only_firm_withdrawals_as_firm():
    digest, path = not_loaded("file")
    k = T.run(T.with_entries(OPENER, T.file_entry(bytes.fromhex(digest))), wk=without(FUSE, path))["K-12"]
    assert k.status == FAIL and k.evidence["withdrawn_firm"] == 1, k.detail
    rest = k.detail.split("read for loading under the kernel's own IMA rules (", 1)[1]
    firm, rest = rest.split(")", 1)
    later = rest.split("after the first entry that leaves the result open (", 1)[1].split(")", 1)[0]
    assert FUSE in firm and path not in firm and path in later and FUSE not in later, k.detail
    assert f"1 measured entry is a module that TGOS withdrew for {K736} after publishing it, after the first entry" in k.detail


def test_rw76_3_the_unknown_text_names_only_the_firm_unknowns():
    first, later = (T.file_entry(hashlib.sha256(t).digest(), n) for t, n in ((b"one", "/tmp/one.ko"), (b"two", "/tmp/two.ko")))
    k = T.run(T.with_entries(first, OPENER, later))["K-12"]
    assert k.status == FAIL and k.evidence["unknown_firm"] == 1 and "one.ko" in k.detail and "two.ko" not in k.detail


@pytest.mark.parametrize("why", ["unknown", "words"])
def test_rw76_4_a_non_firm_withdrawn_module_is_named_when_k12_fails_for_another_reason(why):
    digest, path = not_loaded("file")
    if why == "unknown":
        k = T.run(T.with_entries(T.file_entry(b"\x11" * 32), OPENER, T.file_entry(bytes.fromhex(digest))),
                  wk=without(path))["K-12"]
        assert "after the first entry that leaves the result open" in k.detail
    else:
        wk = without(FUSE)
        wk.kernel_modules = km.KernelModulesList([dataclasses.replace(wk.kernel_modules.kernels[0], withdrawn="flaw")])
        k = T.run(T.entries(), wk=wk, log=T.with_words("ima_policy=tcb"))["K-12"]
        path = FUSE
        assert "with an IMA word on the measured line" in k.detail
    assert k.status == FAIL and path in k.detail and "keep user space from loading it" in k.remediation, k.detail


def test_rw76_5_a_reason_the_tool_takes_is_shown_whole():
    reason = "CVE-2099-0001: " + "y" * 150 + " END"
    k = T.run(T.entries(), wk=without(FUSE, reason=reason))["K-12"]
    assert reason in k.detail and k.evidence["withdrawn_modules"][0]["reason"] == reason


def test_rw76_6_an_unknown_key_makes_the_entry_unreadable_and_the_tool_refuses_it(tmp_path):
    p, base = small_list(tmp_path)
    data = json.loads(p.read_text())
    data["kernels"][0]["withdrawn_module"] = {"a" * 64: FLAW}
    p.write_text(json.dumps(data))
    lst = km.KernelModulesList.load(p)
    assert not lst.kernels and "unknown key(s) 'withdrawn_module'" in lst.skipped[0]
    root = tmp_path / "root"
    T._module(root / "usr/lib/modules/7.0.0-t/kernel/a.ko", b"module a")
    for argv in (["add", "--image", "tgos", "--root", str(root), "--list", str(p)],
                 ["withdraw", *base, "--module", "kernel/a.ko", "--reason", FLAW]):
        with pytest.raises(SystemExit, match="unknown key"):
            T.tool.main(argv)
    assert "withdrawn_module" in json.loads(p.read_text())["kernels"][0]


# --- the real verifier -----------------------------------------------------------------------------------------------------
def test_through_the_real_verifier(vfy, monkeypatch):  # noqa: F811
    tpm, verifier = vfy
    monkeypatch.setattr(verifier.wk, "kernel_modules", without(FUSE).kernel_modules, raising=False)
    res = honest(vfy, T.V018.name, (T.V018 / "eventlog.bin").read_bytes())
    k = S.by_id(res)["K-12"]
    assert k["status"] == FAIL and k["evidence"]["withdrawn_modules"][0]["module"] == FUSE, k["detail"]
    assert verdict(res)["state"] in ("met", "met_on_virtual_tpm")


if __name__ == "__main__":
    import sys
    sys.exit(pytest.main([__file__, "-q"]))
