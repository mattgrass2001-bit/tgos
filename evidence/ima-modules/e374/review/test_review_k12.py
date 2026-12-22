"""Independent review of K-12: each test states the expected behaviour and fails where the code differs."""
import dataclasses
import hashlib
import itertools
import json

import pytest

import test_ima_seal as S
import test_kernel_modules as T
from test_kernel_modules import K736, KERNEL, run, with_entries, with_words
from tgos.eventlog import ima
from tgos.policy import cmdline as kcmd
from tgos.policy import kernelmodules as km
from tgos.policy.checks import FAIL, PASS, UNKNOWN, WARN
from tgos.policy.wellknown import WellKnownKeys

BASH = T.file_entry(hashlib.sha256(b"/usr/bin/bash").digest(), "/usr/bin/bash")


def test_rk1_after_a_loaded_policy_other_files_do_not_fail():
    k = run(with_entries(T.buf_entry("ima_policy_loaded", b"measure func=BPRM_CHECK\n"), BASH))["K-12"]
    assert k.status == UNKNOWN, k.detail


def test_rk1_with_ima_policy_tcb_other_files_do_not_fail():
    k = run(with_entries(BASH), log=with_words("ima_policy=tcb"))["K-12"]
    assert k.status == UNKNOWN, k.detail


def test_rk2_many_violations_keep_the_result_small():
    v = S.ima_entry("ima-ng", [b"sha256:\x00" + bytes(32), b"/x\x00"], violation=True)
    k = run(with_entries(*[v] * 60_000))["K-12"]
    assert len(json.dumps(k.to_dict())) < 4 * 1024 * 1024      # agent.MAX_ANSWER


@pytest.mark.parametrize("entry", [
    {"kernel_version": K736, "withdrawn": "flaw"},                                  # no "modules" key
    {"kernel_version": K736, "modules": {}, "withdrawn": "flaw " * 80},             # reason over 300 characters
], ids=["no-modules", "long-reason"])
def test_rk3_a_withdrawal_is_not_lost_with_a_skipped_entry(tmp_path, entry):
    good = {"kernel_version": K736, "modules": KERNEL.files}
    p = tmp_path / "kernel-modules.json"
    p.write_text(json.dumps({"format": km.FORMAT, "kernels": [good, entry]}))
    wk = WellKnownKeys.load()
    wk.kernel_modules = km.KernelModulesList.load(p)
    k = run(T.entries(), wk=wk)["K-12"]
    assert k.status not in (PASS, WARN), k.detail


KD = "usr/lib/modules/7.0.0-t/"


@pytest.mark.parametrize("layers", [
    [[(KD + "kernel/d/a.ko", b"a")], [(KD + "kernel/d", "sym", "/elsewhere")]],
    [[(KD + "kernel/d/a.ko", b"a")], [(KD + "kernel/d", b"now a file")]],
    [[(KD + "kernel/a.ko", b"a")], [("usr/lib/modules/7.0.0-t", "sym", "/elsewhere")]],
    [[(KD + "kernel/a.ko", b"a")], [(".wh..wh..opq", b"")]],
], ids=["dir-to-link", "dir-to-file", "kernel-dir-to-link", "root-opaque"])
def test_rk4_no_digest_of_a_removed_module_is_listed(monkeypatch, layers):
    ref = T._registry(monkeypatch, [T._layer(x) for x in layers])
    assert T.tool.registry_modules(ref) == {}


def test_rk4b_a_write_through_a_link_does_not_leave_the_old_digest(monkeypatch):
    ref = T._registry(monkeypatch, [T._layer([(KD + "kernel/a.ko", b"old"), ("opt/l", "sym", "/" + KD + "kernel")]),
                                    T._layer([("opt/l/a.ko", b"new")])])
    try:
        got = T.tool.registry_modules(ref)
    except SystemExit:
        return                                    # refusing is fine
    assert got["7.0.0-t"]["kernel/a.ko"][0] != hashlib.sha256(b"old").hexdigest()


def test_rk5_a_whiteout_applies_to_lower_layers_only(monkeypatch):
    ref = T._registry(monkeypatch, [T._layer([(KD + "kernel/a.ko", b"a"), (KD + "kernel/.wh.a.ko", b"")])])
    assert "7.0.0-t" in T.tool.registry_modules(ref)


@pytest.mark.parametrize("word", ["ima_tcbx", "ima-tcb1"])
def test_rk6_ima_tcb_is_matched_by_prefix_as_setup_does(word):
    assert km.ima_words(kcmd.parse(f"ro {word}")) == [word]


def test_rk7_a_home_path_does_not_reach_the_result():
    k = run(with_entries(T.file_entry(hashlib.sha256(b"m").digest(), "/var/home/alice/build/m.ko")))["K-12"]
    assert "alice" not in json.dumps(k.to_dict())


# --- passes: relabelling a template (the name is not hashed) never turns an unlisted entry into PASS/WARN ----------------
def test_ok_template_relabel_never_hides_an_unlisted_entry():
    d = hashlib.sha256(b"unlisted").digest()
    base = T.entries()
    ids = sorted(ima.KNOWN_FIELDS)
    for raw in (T.file_entry(d), T.buf_entry("init_module", d)):
        e = with_entries(raw)[-1]
        n = len(e.fields)
        names = [t for t, f in ima.TEMPLATE_FIELDS.items() if len(f) == n] + ["zz", "ima-zz"]
        names += ["|".join(p) for p in itertools.product(ids, repeat=n)]
        for t in names:
            f = T.judge(base + [dataclasses.replace(e, template=t, index=len(base))])
            assert f.unknown_count or f.open or f.wrong, t
