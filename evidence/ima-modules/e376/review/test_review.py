"""Review tests for E-376: each asserts the wanted behaviour, so a failure shows the fault."""
import dataclasses, json
import pytest
import test_kernel_modules as T
import test_module_withdrawal as W
from tgos.policy import kernelmodules as km
from tgos.policy.checks import FAIL
from tgos.policy.wellknown import WellKnownKeys
K736, KERNEL, FLAW = W.K736, W.KERNEL, W.FLAW

def wk_of(*kernels):
    wk = WellKnownKeys.load(); wk.kernel_modules = km.KernelModulesList(list(kernels)); return wk

def test_alias_path_in_a_later_list_hides_the_withdrawal():
    d = T.entries()[1].event_digest()[1].hex()          # fuse.ko
    own = dataclasses.replace(KERNEL, withdrawn_modules={W.FUSE: FLAW})
    older = km.KernelModules(K736, {d: "extra/fuse.ko"}, {})   # same bytes, another path
    k = T.run(T.entries(), wk=wk_of(own, older))["K-12"]
    assert k.status == FAIL and k.evidence["withdrawn_count"] == 1, (k.status, k.evidence["withdrawn_count"])

def test_fixed_module_at_the_same_path_is_not_withdrawn(tmp_path):
    p = tmp_path / "l.json"; root = tmp_path / "root"
    mod = root / "usr/lib/modules/7.0.0-t/kernel/a.ko"
    T._module(mod, b"flawed")
    add = ["add", "--image", "tgos", "--root", str(root), "--list", str(p)]
    T.tool.main(add)
    T.tool.main(["withdraw", "--kernel", "7.0.0-t", "--module", "kernel/a.ko", "--reason", FLAW, "--list", str(p)])
    mod.unlink(); T._module(mod, b"fixed"); T.tool.main(add + ["--release", "0.2.0"])
    m, _ = km.KernelModulesList.load(p).for_kernel("7.0.0-t")
    import hashlib
    fixed = hashlib.sha256(b"fixed").hexdigest()
    assert m.files[fixed] == "kernel/a.ko"
    assert m.withdrawal(m.files[fixed]) is None, "the fixed build is named as withdrawn"

def test_fail_text_lists_only_firm_withdrawals_as_firm():
    digest, path = W.not_loaded("file")
    es = T.with_entries(W.OPENER, T.file_entry(bytes.fromhex(digest)))
    k = T.run(es, wk=W.without(W.FUSE, path))["K-12"]
    assert k.status == FAIL and k.evidence["withdrawn_firm"] == 1
    assert path not in k.detail.split("under the kernel's own IMA rules")[1].split("Shown")[0] or "after the first" in k.detail, k.detail

def test_fail_for_another_reason_still_names_a_non_firm_withdrawn_module():
    digest, path = W.not_loaded("file")
    es = T.with_entries(T.file_entry(b"\x11" * 32), W.OPENER, T.file_entry(bytes.fromhex(digest)))
    k = T.run(es, wk=W.without(path))["K-12"]
    assert k.status == FAIL and path in k.detail, k.detail

def test_reason_accepted_by_the_tool_is_shown_whole():
    reason = "CVE-2099-0001: " + "y" * 150 + " END"
    k = T.run(T.entries(), wk=W.without(W.FUSE, reason=reason))["K-12"]
    assert "END" in k.detail

def test_add_does_not_silently_delete_a_misspelled_withdrawal(tmp_path):
    p, base = W.small_list(tmp_path)
    data = json.loads(p.read_text()); data["kernels"][0]["withdrawn_module"] = {"kernel/a.ko": FLAW}
    p.write_text(json.dumps(data))
    root = tmp_path / "root"; T._module(root / "usr/lib/modules/7.0.0-t/kernel/a.ko", b"module a")
    try:
        T.tool.main(["add", "--image", "tgos", "--root", str(root), "--list", str(p)])
    except SystemExit:
        pass
    assert "withdrawn_module" in json.loads(p.read_text())["kernels"][0], "add deleted the hand-written withdrawal"
