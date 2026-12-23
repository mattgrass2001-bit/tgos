"""A loaded update gets the kernel parameters of its kargs.d also on a PC with local rpm-ostree changes (KI-08, E-130, D-060).

image/files/usr/libexec/tgos/tgos-update-kargs runs systemctl and rpm-ostree. Here a stand-in answers for them. It models what was read in
the source of rpm-ostree 2026.3 (`rpm-ostree upgrade` and `rpm-ostree kargs` build on the first deployment, the loaded one if there is
one; --append-if-missing compares whole words with the current parameters, --delete-if-present with the parameters before the change;
an unchanged result exits 77) and of bootc 1.17.1 (compute_apply_kargs_diff), see evidence/fixes/update-kargs/upstream-source.txt.
The deployments have the keys of rpm-ostree's JSON (evidence/M4/0.1.7/helper.txt). Every test runs twice: on a PC with local
rpm-ostree changes ("layered"), where a deployment's `checksum` is its layered commit, its `base-checksum` the version's commit, and every
change makes the layered commit again, `rpm-ostree kargs` included (KI-165); and on one without ("plain"), where `checksum` is the
version's commit and `rpm-ostree kargs` keeps it (rpm-ostree's rpmostreed-deployment-utils.cxx and rpmostree-sysroot-upgrader.cxx,
evidence/fixes/update-kargs-layered/README.md).
"""
import importlib.machinery
import importlib.util
import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

LAYERED = [True]


@pytest.fixture(autouse=True, params=[True, False], ids=["layered", "plain"])
def layering(request):
    LAYERED[0] = request.param
    yield request.param
    LAYERED[0] = True

REPO = Path(__file__).resolve().parents[1]
FILES = Path(os.environ.get("TGOS_TEST_IMAGE_FILES") or REPO / "image" / "files")
SCRIPT = FILES / "usr/libexec/tgos/tgos-update-kargs"
DROPINS = [FILES / f"usr/lib/systemd/system/{u}.service.d/30-tgos-update-kargs.conf" for u in ("uupd", "uupd-manual")]

LSM_OLD = "lsm=lockdown,capability,yama,selinux,bpf,landlock,ipe,integrity"
LSM_NEW = "lsm=lockdown,capability,yama,selinux,bpf,landlock,ipe,integrity,safesetid"
PROTECTED = ["lockdown=integrity", "module.sig_enforce=1", "sysctl.kernel.kexec_load_disabled=1", "intel_iommu=on",
             "amd_iommu=force_isolation", "iommu.passthrough=0", "iommu.strict=1", "efi=disable_early_pci_dma", LSM_OLD,
             "sysctl.kernel.yama.ptrace_scope=1", "sysctl.kernel.kptr_restrict=1", "sysctl.kernel.dmesg_restrict=1",
             "sysctl.kernel.unprivileged_bpf_disabled=1", "sysctl.kernel.perf_event_paranoid=2", "proc_mem.force_override=ptrace",
             "debugfs=off", "systemd.import_credentials=no",
             "ima_policy=critical_data", "module_blacklist=ryzen_smu", "tgos.mode=protected"]
NEW_IN_0_1_9 = ["systemd.import_credentials=no", "ima_policy=critical_data"]      # D-122, D-133 part 3
NEW_LATER = ["module_blacklist=ryzen_smu", "proc_mem.force_override=ptrace", "debugfs=off"]     # D-243, D-347, D-348
PROTECTED_0_1_8 = [w for w in PROTECTED if w not in NEW_IN_0_1_9 + NEW_LATER]
ROOT = ["root=UUID=0f0e0d0c-0b0a-4909-8807-060504030201", "rootflags=subvol=root", "rw"]


def module():
    sys.dont_write_bytecode, old = True, sys.dont_write_bytecode
    try:
        spec = importlib.util.spec_from_loader("update_kargs", importlib.machinery.SourceFileLoader("update_kargs", str(SCRIPT)))
        m = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(m)
        return m
    finally:
        sys.dont_write_bytecode = old


def toml(words, arches=None):
    body = "kargs = [" + ", ".join(json.dumps(w) for w in words) + "]\n"
    return body + (f"match-architectures = {json.dumps(arches)}\n" if arches else "")


def words(files):
    """bootc's get_kargs_in_root, read here on its own: every *.toml by sorted name, skipped if its match-architectures does not name
    x86_64, entries split at spaces."""
    import tomllib
    out = []
    for name in sorted(n for n in files if Path(n).suffix == ".toml"):
        doc = tomllib.loads(files[name])
        if "x86_64" in doc.get("match-architectures", ["x86_64"]):
            out += [w for e in doc["kargs"] for w in e.split()]
    return out


def key(word):
    k, eq, v = word.partition("=")
    return k.replace("-", "_"), eq, v


def bootc(kargs, old, new):
    """bootc 1.17.1's compute_apply_kargs_diff, ported word for word: remove_exact every dropped word, then add (append unless an equal
    word is there) every added one. Equal: the same value and the same name with '-' and '_' as one."""
    added = [w for w in new if not any(key(w) == key(o) for o in old)]
    removed = [w for w in old if not any(key(w) == key(n) for n in new)]
    out = list(kargs)
    for r in removed:
        out = [w for w in out if key(w) != key(r)]
    for a in added:
        if not any(key(a) == key(w) for w in out):
            out.append(a)
    return out


WORKS = "error: Transaction in progress: upgrade (uupd)\n You can cancel the current transaction with `rpm-ostree cancel`"
HELD = "error: System transaction in progress"


class PC:
    """rpm-ostree and the deployments' folders of one PC."""

    def __init__(self, tmp, kargsd, kargs, local_changes=None):
        self.tmp, self.state, self.calls, self.busy, self.vanish = tmp, "running", [], 0, False
        self.why = WORKS
        self.held = 0                                       # so many times `cleanup` finds ostree's lock with another program
        self.local = LAYERED[0] if local_changes is None else local_changes
        self.stage_kargs, self.commits = True, 0
        self.deps, self.kargs, self.files = [], {}, {}
        self.add("0.1.8", kargsd, kargs, booted=True)

    def folder(self, d):
        return self.tmp / "ostree/deploy" / d["osname"] / "deploy" / f"{d['checksum']}.{d['serial']}"

    def layered(self):
        """A new layered commit: rpm-ostree assembles the packages again on the version's commit (perform_local_assembly)."""
        self.commits += 1
        return f"{0xc0ffee0000 + self.commits:064x}"

    def add(self, version, kargsd, kargs, booted=False, staged=False, checksum=None):
        """checksum: the version's commit."""
        serial = max((d["serial"] for d in self.deps), default=-1) + 1
        commit = checksum or f"{len(self.deps) + 1:064x}"
        d = {"osname": "default", "checksum": self.layered() if self.local else commit, "serial": serial, "version": version,
             "booted": booted, "staged": staged, "pinned": False, "container-image-reference":
             "ostree-image-signed:docker://ghcr.io/mattgrass2001-bit/tgos:stable",
             "container-image-reference-digest": "sha256:" + f"{len(self.deps) + 1:064x}"}
        if self.local:
            d["base-checksum"] = commit
        f = self.folder(d) / "usr/lib/bootc/kargs.d"
        f.mkdir(parents=True, exist_ok=True)
        for name, text in (kargsd or {}).items():
            (f / name).write_text(text)
        self.kargs[(d["checksum"], serial)] = list(kargs)
        self.files[(d["checksum"], serial)] = dict(kargsd or {})
        self.deps = ([d] if staged else []) + [x for x in self.deps if not (staged and x.get("staged"))] + ([] if staged else [d])
        return d

    def of(self, d):
        return self.kargs[(d["checksum"], d["serial"])]

    def staged(self):
        return next((d for d in self.deps if d.get("staged")), None)

    def update(self, version, kargsd, by="rpm-ostree"):
        """The daily update loads a new version. rpm-ostree copies the parameters of the first deployment; bootc applies the kargs.d
        difference to those of the running one (its merge deployment)."""
        booted = next(d for d in self.deps if d["booted"])
        d = self.add(version, kargsd, self.of(self.deps[0]), staged=True)
        if by == "bootc":
            old = self.files[(booted["checksum"], booted["serial"])]
            self.kargs[(d["checksum"], d["serial"])] = bootc(self.of(booted), words(old), words(kargsd))
        return d

    def run(self, cmd, timeout=30):
        self.calls.append(cmd)
        ok = lambda out="", rc=0, err="": subprocess.CompletedProcess(cmd, rc, out, err)  # noqa: E731
        if cmd == ["systemctl", "is-system-running"]:
            return ok(self.state + "\n", 0 if self.state == "running" else 1)
        if cmd == ["rpm-ostree", "status", "--json"]:
            return ok(json.dumps({"deployments": self.deps}))
        if cmd == ["rpm-ostree", "cleanup", "--pending"]:          # every deployment before the running one, staged or not
            if self.held:
                self.held -= 1
                return ok("", 1, HELD)
            i = next(i for i, d in enumerate(self.deps) if d["booted"])
            self.deps = self.deps[i:]
            return ok()
        if cmd[:3] == ["rpm-ostree", "kargs", "--unchanged-exit-77"]:
            assert all(re.fullmatch(r"--(append-if-missing|delete-if-present)=\S+", a) for a in cmd[3:]), cmd
            if self.busy:
                self.busy -= 1
                return ok("", 1, self.why)
            if self.vanish:                                 # the loaded update goes away just before this command
                self.vanish = False
                self.deps = [d for d in self.deps if not d.get("staged")]
            base = self.deps[0]                            # rpmostree_syscore_get_origin_merge_deployment(): the first one
            before, now = self.of(base), list(self.of(base))
            for a in cmd[3:]:                               # kernel_arg_apply_patching: append-if-missing first, against the current list
                if a.startswith("--append-if-missing=") and a.split("=", 1)[1] not in now:
                    now.append(a.split("=", 1)[1])
            for a in cmd[3:]:                               # then delete-if-present, against the list before the change
                w = a.split("=", 1)[1]
                if a.startswith("--delete-if-present=") and w in before:
                    now.remove(w)
            if now == before:
                return ok("No changes.\n", 77)
            d = dict(base, staged=self.stage_kargs, booted=False, serial=max(x["serial"] for x in self.deps) + 1)
            if self.local:
                d["checksum"] = self.layered()
            self.folder(d).parent.mkdir(parents=True, exist_ok=True)
            os.symlink(self.folder(base), self.folder(d))
            self.kargs[(d["checksum"], d["serial"])] = now
            self.files[(d["checksum"], d["serial"])] = self.files[(base["checksum"], base["serial"])]
            self.deps = [d] + [x for x in self.deps if not x.get("staged")]   # a new staged deployment replaces the old one
            return ok()
        raise AssertionError(f"unexpected command {cmd}")

    def by_hand(self, *args):
        """The user runs `rpm-ostree kargs ...` on the loaded update."""
        r = self.run(["rpm-ostree", "kargs", "--unchanged-exit-77", *args])
        assert r.returncode == 0


@pytest.fixture
def uk(tmp_path, monkeypatch):
    m = module()
    monkeypatch.setattr(m, "DEPLOY", tmp_path / "ostree/deploy")
    monkeypatch.setattr(m, "STATE", tmp_path / "run/tgos")
    monkeypatch.setattr(m, "ARCH", "x86_64")
    monkeypatch.setattr(m, "PROTECTED_CONF", REPO / "data/protected-kargs.conf")        # in the image: /usr/lib/tgos/data/
    m.slept = []
    monkeypatch.setattr(m.time, "sleep", lambda s: m.slept.append(s))
    m.logged = []
    monkeypatch.setattr(m, "log", lambda prio, msg: m.logged.append((prio, msg)))
    return m


def on(uk, pc):
    uk.run = pc.run
    return pc


OURS = "10-tgos-protected.toml"
V8 = {OURS: toml(PROTECTED, ["x86_64"])}


def pc_with(uk, tmp_path, kargs=None, kargsd=V8):
    return on(uk, PC(tmp_path, kargsd, ROOT + PROTECTED if kargs is None else kargs))


def daily(uk, pc, version, kargsd, by="rpm-ostree", unit="uupd"):
    """One run of an updater: the drop-in's ExecStartPre, the update, its ExecStopPost."""
    assert uk.main(["x", "before", unit]) == 0
    pc.update(version, kargsd, by=by)
    return uk.main(["x", "apply", unit])


def kd(words):
    return {OURS: toml(words, ["x86_64"])}


# --- what a new version's kargs.d changes reaches the loaded update -------------------------------------------------------------------------
def test_a_parameter_that_the_new_version_adds_is_on_the_loaded_update(uk, tmp_path):
    pc = pc_with(uk, tmp_path)
    assert daily(uk, pc, "0.1.9", kd(PROTECTED + ["init_on_free=1"])) == 0
    assert pc.of(pc.staged()) == ROOT + PROTECTED + ["init_on_free=1"]
    assert any(p == 5 and "+init_on_free=1" in msg for p, msg in uk.logged)


def test_without_it_the_loaded_update_misses_the_parameter(uk, tmp_path):
    """What rpm-ostree did before (KI-08): the new version starts with the old parameters."""
    pc = pc_with(uk, tmp_path)
    pc.update("0.1.9", kd(PROTECTED + ["init_on_free=1"]))
    assert "init_on_free=1" not in pc.of(pc.staged())


def test_a_changed_parameter_is_replaced_not_doubled(uk, tmp_path):
    pc = pc_with(uk, tmp_path)
    daily(uk, pc, "0.1.9", kd([LSM_NEW if w == LSM_OLD else w for w in PROTECTED]))
    got = pc.of(pc.staged())
    assert LSM_NEW in got and LSM_OLD not in got and sum(w.startswith("lsm=") for w in got) == 1


def test_a_parameter_that_the_new_version_drops_goes(uk, tmp_path):
    pc = pc_with(uk, tmp_path, kargs=ROOT + PROTECTED + ["init_on_free=1"], kargsd=kd(PROTECTED + ["init_on_free=1"]))
    daily(uk, pc, "0.1.9", kd(PROTECTED))
    assert pc.of(pc.staged()) == ROOT + PROTECTED


def test_a_protected_parameter_goes_only_for_another_value_of_it(uk, tmp_path):
    """Unlike bootc: a parameter of data/protected-kargs.conf that the new version no longer names stays on the boot entry, and the
    journal says so. image/build/rollback-check.py lets this program pass only because of this (KNOWN_WORDS). A new value (lsm=) is
    applied as bootc does."""
    pc = pc_with(uk, tmp_path)
    by_bootc = PC(tmp_path / "bootc", V8, ROOT + PROTECTED)
    dropped = [w for w in PROTECTED if w not in ("iommu.strict=1", "lockdown=integrity")]
    by_bootc.update("0.1.9", kd(dropped), by="bootc")
    assert daily(uk, pc, "0.1.9", kd(dropped)) == 0
    assert pc.of(pc.staged()) == ROOT + PROTECTED
    assert "iommu.strict=1" not in by_bootc.of(by_bootc.staged())                    # bootc would have taken it away
    assert any(prio == 4 and "iommu.strict=1" in msg and "lockdown=integrity" in msg and "stay on its boot entry" in msg
               for prio, msg in uk.logged)
    assert not any("--delete-if-present=" in " ".join(c) for c in kargs_calls(pc))


def test_a_protected_parameter_with_another_value_is_replaced_while_a_dropped_one_stays(uk, tmp_path):
    pc = pc_with(uk, tmp_path)
    daily(uk, pc, "0.1.9", kd([LSM_NEW if w == LSM_OLD else w for w in PROTECTED if w != "iommu.strict=1"]))
    got = pc.of(pc.staged())
    assert LSM_OLD not in got and LSM_NEW in got and "iommu.strict=1" in got


def test_an_entry_of_0_1_8_gets_the_word_that_turns_credential_import_off(uk, tmp_path):
    """KI-146, D-122: 0.1.9 adds systemd.import_credentials=no to the protected words. A PC installed with 0.1.8 has every other
    protected word; the update brings the new one onto its loaded deployment. A value the user set by hand stays, as with bootc (the
    old kargs.d did not name it), and the new word comes after it, where systemd takes the last value; K-6 counts the user's word."""
    new = "systemd.import_credentials=no"
    old = [w for w in PROTECTED if w != new]
    pc = pc_with(uk, tmp_path, kargs=ROOT + old, kargsd=kd(old))
    assert daily(uk, pc, "0.1.9", kd(PROTECTED)) == 0
    got = pc.of(pc.staged())
    assert got[:-1] == ROOT + old and got[-1] == new
    assert any(p == 5 and "+" + new in msg for p, msg in uk.logged)
    pc = pc_with(uk, tmp_path / "by-hand", kargs=ROOT + old + ["systemd.import_credentials=yes"], kargsd=kd(old))
    assert daily(uk, pc, "0.1.9", kd(PROTECTED)) == 0
    got = pc.of(pc.staged())
    assert got[-2:] == ["systemd.import_credentials=yes", new]


def test_an_entry_of_0_1_8_gets_both_words_of_0_1_9(uk, tmp_path):
    """D-133 part 3: 0.1.9 also adds ima_policy=critical_data. A PC installed with 0.1.8 gets both new words with the update, in the
    list's order, after its own words; a policy word the user set by hand stays before it (IMA adds every word's rules)."""
    NEW = [w for w in PROTECTED if w in NEW_IN_0_1_9 + NEW_LATER]
    pc = pc_with(uk, tmp_path, kargs=ROOT + PROTECTED_0_1_8, kargsd=kd(PROTECTED_0_1_8))
    assert daily(uk, pc, "0.1.9", kd(PROTECTED)) == 0
    assert pc.of(pc.staged()) == ROOT + PROTECTED_0_1_8 + NEW
    assert all(any(p == 5 and "+" + w in msg for p, msg in uk.logged) for w in NEW)
    pc = pc_with(uk, tmp_path / "by-hand", kargs=ROOT + PROTECTED_0_1_8 + ["ima_policy=tcb"], kargsd=kd(PROTECTED_0_1_8))
    assert daily(uk, pc, "0.1.9", kd(PROTECTED)) == 0
    assert pc.of(pc.staged())[-1 - len(NEW):] == ["ima_policy=tcb"] + NEW


def test_every_protected_name_is_read_from_the_list(uk):
    names = uk.protected_keys()
    assert names == {uk.key(w) for w in PROTECTED} and "lsm" in names and "intel_iommu" in names


def test_a_parameter_the_user_removed_stays_removed(uk, tmp_path):
    """Like bootc, only what the new version changes is applied: this never puts back what the user took away."""
    mine = [w for w in ROOT + PROTECTED if w != "intel_iommu=on"] + ["amdgpu.ppfeaturemask=0xffffffff"]
    pc = pc_with(uk, tmp_path, kargs=mine)
    daily(uk, pc, "0.1.9", kd(PROTECTED + ["init_on_free=1"]))
    assert pc.of(pc.staged()) == mine + ["init_on_free=1"]


def test_the_bases_own_kargs_d_files_count_too(uk, tmp_path):
    pc = pc_with(uk, tmp_path)
    daily(uk, pc, "0.1.9", {OURS: toml(PROTECTED, ["x86_64"]), "10-bazzite-plymouth.toml": toml(["quiet", "rhgb"]),
                           "README": "not a toml file", "20-other-arch.toml": toml(["foo=1"], ["aarch64"])})
    assert pc.of(pc.staged()) == ROOT + PROTECTED + ["quiet", "rhgb"]


CASES = [
    ("adds", [PROTECTED + ["init_on_free=1"]], ROOT + PROTECTED),
    ("drops one of its own", [PROTECTED + ["init_on_free=1"], PROTECTED + ["page_alloc.shuffle=1"]], ROOT + PROTECTED),
    ("changes lsm", [[LSM_NEW if w == LSM_OLD else w for w in PROTECTED]], ROOT + PROTECTED),
    ("user removed one, new adds one", [PROTECTED + ["page_alloc.shuffle=1"]], ROOT + PROTECTED[1:]),
    ("user added one", [PROTECTED + ["init_on_free=1"]], ROOT + PROTECTED + ["nowatchdog"]),
    ("only the spelling changes", [[w.replace("intel_iommu", "intel-iommu") for w in PROTECTED]], ROOT + PROTECTED),
    ("nothing changes", [PROTECTED], ROOT + PROTECTED),
    # two updates without a restart in between (review finding 1)
    ("drops, then adds back", [[w for w in PROTECTED if w != "iommu.strict=1"], PROTECTED], ROOT + PROTECTED),
    ("adds, then drops again", [PROTECTED + ["init_on_free=1"], PROTECTED], ROOT + PROTECTED),
    ("lsm changes twice", [[LSM_NEW if w == LSM_OLD else w for w in PROTECTED],
                           [LSM_NEW + ",x" if w == LSM_OLD else w for w in PROTECTED]], ROOT + PROTECTED),
    ("adds, then the same again", [PROTECTED + ["init_on_free=1"]] * 2, ROOT + PROTECTED),
]


@pytest.mark.parametrize("case", CASES, ids=lambda c: c[0])
def test_the_rpm_ostree_path_ends_where_bootc_would(uk, tmp_path, case):
    """Two PCs on the same version with the same parameters: one updated by bootc, one by rpm-ostree and this program, one or more times
    without a restart."""
    _, versions, kargs = case
    by_bootc = PC(tmp_path / "bootc", V8, kargs)
    pc = on(uk, PC(tmp_path, V8, kargs))
    for i, words_of_it in enumerate(versions):
        by_bootc.update(f"0.1.{9 + i}", kd(words_of_it), by="bootc")
        assert daily(uk, pc, f"0.1.{9 + i}", kd(words_of_it)) == 0
    got, want = pc.of(pc.staged()), by_bootc.of(by_bootc.staged())
    # The same parameters; after two updates one may stand at another place (bootc starts again from the running version, rpm-ostree
    # from the loaded update), which the kernel does not mind: each name has one value.
    assert sorted(got) == sorted(want) and (got == want or len(versions) > 1)
    assert sum(w.startswith("lsm=") for w in got) == 1


def test_after_bootc_it_changes_nothing(uk, tmp_path):
    pc = pc_with(uk, tmp_path)
    assert uk.main(["x", "before", "uupd"]) == 0
    pc.update("0.1.9", kd(PROTECTED + ["init_on_free=1"]), by="bootc")
    serial, kargs = pc.staged()["serial"], list(pc.of(pc.staged()))
    assert uk.main(["x", "apply", "uupd"]) == 0
    assert (pc.staged()["serial"], pc.of(pc.staged())) == (serial, kargs) and kargs[-1] == "init_on_free=1"
    assert any(p == 6 and "already has" in msg for p, msg in uk.logged)


def test_an_update_loaded_by_hand_follows_the_running_versions_kargs_d(uk, tmp_path):
    """`sudo rpm-ostree upgrade` by hand loads 0.1.9 with the running version's parameters; the next daily run loads 0.1.10 on top."""
    pc = pc_with(uk, tmp_path)
    pc.update("0.1.9", kd([w for w in PROTECTED if w != "iommu.strict=1"]))
    by_bootc = PC(tmp_path / "bootc", V8, ROOT + PROTECTED)
    by_bootc.update("0.1.10", kd(PROTECTED + ["init_on_free=1"]), by="bootc")
    daily(uk, pc, "0.1.10", kd(PROTECTED + ["init_on_free=1"]))
    assert pc.of(pc.staged()) == by_bootc.of(by_bootc.staged())


# --- it never fights the user ---------------------------------------------------------------------------------------------------------------
def kargs_calls(pc):
    return [c for c in pc.calls if c[:2] == ["rpm-ostree", "kargs"]]


def test_a_change_the_user_made_to_the_loaded_update_stays(uk, tmp_path):
    """Review finding 2: the user takes a new parameter off the loaded update (it breaks their hardware, say). The next daily run, which
    finds nothing newer, must not put it back."""
    pc = pc_with(uk, tmp_path)
    daily(uk, pc, "0.1.9", kd(PROTECTED + ["init_on_free=1"]))
    pc.by_hand("--delete-if-present=init_on_free=1")
    n = len(kargs_calls(pc))
    assert uk.main(["x", "before", "uupd"]) == 0          # the next day: nothing newer is published
    assert uk.main(["x", "apply", "uupd"]) == 0
    assert "init_on_free=1" not in pc.of(pc.staged()) and len(kargs_calls(pc)) == n


def test_a_loaded_update_from_before_this_run_is_left_alone(uk, tmp_path):
    pc = pc_with(uk, tmp_path)
    pc.update("0.1.9", kd(PROTECTED + ["init_on_free=1"]))   # loaded by hand, then the daily run finds nothing newer
    assert uk.main(["x", "before", "uupd"]) == 0
    assert uk.main(["x", "apply", "uupd"]) == 0
    assert kargs_calls(pc) == []


def test_without_a_note_from_before_nothing_is_changed(uk, tmp_path):
    pc = pc_with(uk, tmp_path)
    pc.update("0.1.9", kd(PROTECTED + ["init_on_free=1"]))
    assert uk.main(["x", "apply", "uupd"]) == 0
    assert kargs_calls(pc) == [] and any(p == 4 and "no note" in msg for p, msg in uk.logged)


def test_each_updater_keeps_its_own_note(uk, tmp_path):
    pc = pc_with(uk, tmp_path)
    assert uk.main(["x", "before", "uupd"]) == 0
    pc.update("0.1.9", kd(PROTECTED + ["init_on_free=1"]))
    assert uk.main(["x", "before", "uupd-manual"]) == 0   # the updater app starts while the daily run is at work
    assert uk.main(["x", "apply", "uupd-manual"]) == 0    # it loaded nothing itself
    assert kargs_calls(pc) == []
    assert uk.main(["x", "apply", "uupd"]) == 0
    assert pc.of(pc.staged())[-1] == "init_on_free=1"


# --- when it does nothing, or something goes wrong ------------------------------------------------------------------------------------------
def test_nothing_loaded_nothing_done(uk, tmp_path):
    pc = pc_with(uk, tmp_path)
    assert uk.main(["x", "before", "uupd"]) == 0 and uk.main(["x", "apply", "uupd"]) == 0
    assert kargs_calls(pc) == []


def test_a_degraded_pc_is_not_taken_for_one_that_shuts_down(uk, tmp_path):
    pc = pc_with(uk, tmp_path)
    pc.state = "degraded"
    daily(uk, pc, "0.1.9", kd(PROTECTED + ["init_on_free=1"]))
    assert "init_on_free=1" in pc.of(pc.staged())


def test_nothing_while_the_pc_shuts_down(uk, tmp_path):
    pc = pc_with(uk, tmp_path)
    assert uk.main(["x", "before", "uupd"]) == 0
    pc.update("0.1.9", kd(PROTECTED + ["init_on_free=1"]))
    pc.state, n = "stopping", len(pc.calls)
    assert uk.main(["x", "apply", "uupd"]) == 0
    assert pc.calls[n:] == [["systemctl", "is-system-running"]]


def test_a_parameter_change_of_the_same_version_is_left_alone(uk, tmp_path):
    """`ujust tgos-restore-parameters` or `rpm-ostree kargs` during the run loads the same version with other parameters."""
    pc = pc_with(uk, tmp_path)
    assert uk.main(["x", "before", "uupd"]) == 0
    booted = pc.deps[0]
    pc.add("0.1.8", None, ROOT + PROTECTED + ["nowatchdog"], staged=True, checksum=booted.get("base-checksum") or booted["checksum"])
    assert uk.main(["x", "apply", "uupd"]) == 0
    assert kargs_calls(pc) == []


def test_nothing_when_the_running_version_is_not_the_next_start(uk, tmp_path):
    """Started from the boot menu: rpm-ostree takes the next start's parameters, bootc the running one's. Which kargs.d they follow is
    then not certain, so nothing is changed."""
    pc = pc_with(uk, tmp_path)
    pc.add("0.1.7", kd(PROTECTED[:-1]), ROOT + PROTECTED[:-1])
    pc.deps = [pc.deps[1], pc.deps[0]]                       # 0.1.7 is the next start, 0.1.8 runs
    daily(uk, pc, "0.1.9", kd(PROTECTED + ["init_on_free=1"]))
    assert kargs_calls(pc) == [] and any(p == 4 and "cannot be told" in msg for p, msg in uk.logged)


def test_another_os_is_left_alone(uk, tmp_path):
    pc = pc_with(uk, tmp_path)
    assert uk.main(["x", "before", "uupd"]) == 0
    d = pc.update("0.1.9", kd(PROTECTED + ["init_on_free=1"]))
    d["osname"] = "other"
    pc.folder(d).parent.mkdir(parents=True, exist_ok=True)
    os.symlink(pc.folder(dict(d, osname="default")), pc.folder(d))
    assert uk.main(["x", "apply", "uupd"]) == 0 and kargs_calls(pc) == []


def test_an_image_without_kargs_d_keeps_the_parameters_as_they_are(uk, tmp_path):
    # bootc then adds the old kargs.d's words again (bootc_kargs.rs, upstream-source.txt); a parameter that the user removed would
    # come back. Here nothing changes: such an image is not TGOS's, and tgos status names what is missing (D-060).
    pc = pc_with(uk, tmp_path)
    assert uk.main(["x", "before", "uupd"]) == 0
    d = pc.update("0.1.9", {})
    shutil.rmtree(pc.folder(d) / "usr/lib/bootc/kargs.d")
    assert uk.main(["x", "apply", "uupd"]) == 0
    assert kargs_calls(pc) == [] and pc.of(pc.staged()) == ROOT + PROTECTED


@pytest.mark.parametrize("bad", [
    "kargs = [\"init_on_free=1\"",                          # not TOML
    "kargs = [\"init_on_free=1\"]\nfoo = 1\n",              # a key bootc does not know
    "kargs = \"init_on_free=1\"\n",                          # not a list
    "kargs = [\"x=\\\"a b\\\"\"]\n",                         # a quoted value: not a plain word
    "kargs = [\"--delete=root\"]\n",                         # would be an option of rpm-ostree
    "kargs = [\"a\\\\b=1\"]\n",                              # a backslash
])
def test_a_kargs_d_it_cannot_read_changes_nothing(uk, tmp_path, bad):
    pc = pc_with(uk, tmp_path)
    assert daily(uk, pc, "0.1.9", {OURS: toml(PROTECTED, ["x86_64"]), "20-new.toml": bad}) == 1
    assert kargs_calls(pc) == [] and any(p == 3 for p, _ in uk.logged)


def test_a_missing_deployment_folder_is_not_read_as_no_parameters(uk, tmp_path):
    pc = pc_with(uk, tmp_path)
    assert uk.main(["x", "before", "uupd"]) == 0
    d = pc.update("0.1.9", kd(PROTECTED))
    shutil.rmtree(pc.folder(d))
    assert uk.main(["x", "apply", "uupd"]) == 1
    assert kargs_calls(pc) == []


@pytest.mark.parametrize("why", [WORKS, HELD], ids=["rpm-ostree works for another client", "another program holds ostree's lock"])
def test_it_waits_while_another_rpm_ostree_command_is_at_work(uk, tmp_path, why):
    """KI-283: the second refusal was taken for an error that stays, and the new version started without its kernel parameters."""
    pc = pc_with(uk, tmp_path)
    pc.busy, pc.why = 2, why
    assert daily(uk, pc, "0.1.9", kd(PROTECTED + ["init_on_free=1"])) == 0
    assert pc.of(pc.staged())[-1] == "init_on_free=1" and uk.slept == [10, 10]


def test_if_it_stays_busy_the_user_gets_the_exact_command(uk, tmp_path):
    pc = pc_with(uk, tmp_path)
    pc.busy = 99
    assert daily(uk, pc, "0.1.9", kd(PROTECTED + ["init_on_free=1"])) == 1
    assert len(kargs_calls(pc)) == 6 and len(uk.slept) == 5
    assert any(p == 4 and "sudo rpm-ostree kargs --append-if-missing=init_on_free=1" in msg for p, msg in uk.logged)


def test_a_failure_of_rpm_ostree_is_reported_with_the_way_out(uk, tmp_path):
    pc = pc_with(uk, tmp_path)
    assert uk.main(["x", "before", "uupd"]) == 0
    pc.update("0.1.9", kd(PROTECTED + ["init_on_free=1"]))
    real = pc.run
    uk.run = lambda cmd, timeout=30: subprocess.CompletedProcess(cmd, 1, "", "error: no space") if cmd[1:2] == ["kargs"] else real(cmd, timeout)
    assert uk.main(["x", "apply", "uupd"]) == 1
    assert any(p == 3 and "Before the restart, run: sudo rpm-ostree kargs --append-if-missing=init_on_free=1" in msg for p, msg in uk.logged)


def test_if_the_loaded_update_went_away_the_copy_of_the_running_version_is_removed(uk, tmp_path, layering):
    """Review finding 4: between rpm-ostree's status and its kargs the loaded update is removed (by the other updater's check of failed
    versions, or by the user). rpm-ostree then puts the change on a copy of the running version, which must not start. With layered
    packages that copy has a commit of its own, like a change the user makes with `rpm-ostree install`: it is not removed then, and the
    message says how to remove it (KI-165)."""
    pc = pc_with(uk, tmp_path)
    pc.vanish = True
    assert daily(uk, pc, "0.1.9", kd(PROTECTED + ["init_on_free=1"])) == 1
    assert any(p == 3 and "went away" in msg for p, msg in uk.logged)
    if layering:
        assert ["rpm-ostree", "cleanup", "--pending"] not in pc.calls
        assert pc.staged()["base-checksum"] == pc.deps[1]["base-checksum"] and pc.deps[1]["booted"]
        assert any(p == 3 and "sudo rpm-ostree cleanup --pending" in msg for p, msg in uk.logged)
    else:
        assert pc.staged() is None and ["rpm-ostree", "cleanup", "--pending"] in pc.calls


@pytest.mark.parametrize("held", [2, 99])
def test_the_copy_is_removed_once_the_lock_is_free(uk, tmp_path, held, layering):
    if layering:
        return                                              # that copy is left to the user (KI-165, the test above)
    pc = pc_with(uk, tmp_path)
    pc.vanish, pc.held = True, held
    assert daily(uk, pc, "0.1.9", kd(PROTECTED + ["init_on_free=1"])) == 1
    assert (pc.staged() is None) == (held == 2) and len(uk.slept) == (2 if held == 2 else 5)
    assert any("System transaction in progress" in msg and "run: sudo rpm-ostree cleanup --pending" in msg for p, msg in uk.logged if p == 3) == (held == 99)


@pytest.mark.parametrize("meanwhile", ["gone", "another version"])
def test_only_the_copy_of_the_running_version_is_removed(uk, tmp_path, meanwhile, layering):
    if layering:
        return
    pc = pc_with(uk, tmp_path)
    pc.vanish, pc.held = True, 1

    def then(s):                                            # in the wait before the second try
        uk.slept.append(s)
        pc.deps = pc.deps[next(i for i, d in enumerate(pc.deps) if d["booted"]):]
        if meanwhile == "another version":
            pc.add("0.2.0", kd(PROTECTED), pc.of(pc.deps[0]), staged=True, checksum="9" * 64)
    uk.time.sleep = then
    assert daily(uk, pc, "0.1.9", kd(PROTECTED + ["init_on_free=1"])) == 1
    assert uk.slept == [10] and sum(c == ["rpm-ostree", "cleanup", "--pending"] for c in pc.calls) == 1
    assert (pc.staged() is None) == (meanwhile == "gone")


@pytest.mark.parametrize("how", ["error", "time limit", "status"])
def test_another_failure_of_the_cleanup_is_named_and_not_tried_again(uk, tmp_path, layering, how):
    if layering:
        return
    pc = pc_with(uk, tmp_path)
    pc.vanish = True
    real, after_kargs = pc.run, []

    def run(cmd, timeout=30):
        if cmd[1:2] == ["kargs"]:
            after_kargs.append(cmd)
        if cmd == ["rpm-ostree", "cleanup", "--pending"]:
            if how == "time limit":
                raise subprocess.TimeoutExpired(cmd, timeout)
            return subprocess.CompletedProcess(cmd, 1, "", "error: No space left on device")
        if how == "status" and after_kargs and cmd[1:2] == ["status"]:
            after_kargs.append(cmd)
            if len(after_kargs) == 3:                       # the first one after the change is `apply`'s own
                return subprocess.CompletedProcess(cmd, 1, "", "error: the service is gone")
        return real(cmd, timeout)
    uk.run = run
    assert daily(uk, pc, "0.1.9", kd(PROTECTED + ["init_on_free=1"])) == 1 and uk.slept == []
    why = {"error": "No space left on device", "time limit": "TimeoutExpired", "status": "the service is gone"}[how]
    assert [m for p, m in uk.logged if p == 3 and why in m and "run: sudo rpm-ostree cleanup --pending" in m]


@pytest.mark.parametrize("meanwhile", ["gone", "another version"])
def test_the_parameters_of_one_version_never_go_to_another(uk, tmp_path, meanwhile):
    """rpm-ostree changes whatever starts next. While another program held the lock, it loaded another version: the next try would have changed that one."""
    pc = pc_with(uk, tmp_path)
    pc.busy, pc.why = 1, HELD

    def then(s):
        uk.slept.append(s)
        pc.deps = pc.deps[next(i for i, d in enumerate(pc.deps) if d["booted"]):]
        if meanwhile == "another version":
            pc.add("0.2.0", kd(PROTECTED), pc.of(pc.deps[0]), staged=True, checksum="9" * 64)
    uk.time.sleep = then
    assert daily(uk, pc, "0.1.9", kd(PROTECTED + ["init_on_free=1"])) == 1
    assert len(kargs_calls(pc)) == 1 and "init_on_free=1" not in pc.of(pc.deps[0])
    assert [m for p, m in uk.logged if p == 4 and "went away before its kernel parameters could be changed" in m]


def test_no_further_try_begins_while_the_pc_shuts_down(uk, tmp_path):
    pc = pc_with(uk, tmp_path)
    pc.busy = 99
    uk.time.sleep = lambda s: (uk.slept.append(s), setattr(pc, "state", "stopping"))
    assert daily(uk, pc, "0.1.9", kd(PROTECTED + ["init_on_free=1"])) == 1
    assert len(kargs_calls(pc)) == 1 and [m for p, m in uk.logged if "Before the restart, run: sudo rpm-ostree kargs" in m]


def test_a_status_that_fails_before_a_further_try_ends_with_the_parameters_and_the_command(uk, tmp_path):
    """What is loaded is not known then, so nothing is changed; the journal still names what is missing and how to add it."""
    pc = pc_with(uk, tmp_path)
    pc.busy, pc.why = 1, HELD
    real = uk.run

    def run(cmd, timeout=30):
        if cmd[:2] == ["rpm-ostree", "status"] and uk.slept and len(kargs_calls(pc)) == 1:
            return subprocess.CompletedProcess(cmd, 1, "", "error: Timeout was reached")
        return real(cmd, timeout)
    uk.run = run
    assert daily(uk, pc, "0.1.9", kd(PROTECTED + ["init_on_free=1"])) == 1 and len(kargs_calls(pc)) == 1
    assert [m for p, m in uk.logged if p == 4 and "Before the restart, run: sudo rpm-ostree kargs --append-if-missing=init_on_free=1" in m]


def test_errors_never_stop_an_update(uk):
    def broken(cmd, timeout=30):
        raise subprocess.TimeoutExpired(cmd, timeout)
    uk.run = broken
    assert uk.main(["x", "before", "uupd"]) == 1
    uk.run = lambda cmd, timeout=30: subprocess.CompletedProcess(cmd, 0 if cmd[0] == "systemctl" else 1, "running", "no daemon")
    assert uk.main(["x", "before", "uupd"]) == 1
    assert [p for p, _ in uk.logged] == [3, 3]


@pytest.mark.parametrize("argv", [[], ["apply"], ["before"], ["apply", "uupd", "x"], ["bogus", "uupd"], ["apply", "../x"], ["before", ""]])
def test_a_wrong_call_does_nothing(uk, argv):
    uk.run = lambda cmd, timeout=30: pytest.fail(f"ran {cmd}")
    assert uk.main(["x", *argv]) == 2
    assert not uk.STATE.exists()


def test_tgos_s_own_parameters_are_plain_words():
    """The program refuses a word it would not hand to rpm-ostree; TGOS's own list must never be such a word."""
    m = module()
    words = [w.split("#")[0].strip() for w in (REPO / "data/protected-kargs.conf").read_text().splitlines()]
    words = [w.replace("@LSM@", "lockdown,capability,yama,selinux,bpf,landlock,ipe,integrity") for w in words if w]
    assert len(words) > 10 and all(m.WORD.fullmatch(w) for w in words)


# --- how the image wires it in ----------------------------------------------------------------------------------------------------------
@pytest.mark.parametrize("dropin", DROPINS, ids=lambda p: p.parent.name)
def test_both_updaters_run_it_after_the_failed_updates_check(dropin):
    lines = [ln for ln in dropin.read_text().splitlines() if ln and not ln.startswith("#")]
    assert lines == ["[Service]", "ExecStartPre=-/usr/libexec/tgos/tgos-update-kargs before %N",
                     "ExecStopPost=-/usr/libexec/tgos/tgos-update-kargs apply %N", "TimeoutStopSec=600"]
    other = dropin.parent / "20-tgos-failed-updates.conf"
    assert other.exists() and sorted([other.name, dropin.name])[0] == other.name   # drop-ins apply in name order


def test_the_build_checks_the_script():
    build = (REPO / "image/build/build.sh").read_text()
    assert "/usr/libexec/tgos/tgos-update-kargs /usr/libexec/tgos/tgos-failed-updates /usr/bin/tgos; do" in build
    # and the image's own kargs.d must be readable by it, or the build stops; -B: no bytecode left in the image (review finding 3)
    assert 'python3 -I -B - <<\'PY\'\nimport importlib.machinery' in build
    assert 'words = m.kargs_d(pathlib.Path("/"))\nassert "tgos.mode=protected" in words, words\n' in build
    assert SCRIPT.stat().st_mode & 0o111 and SCRIPT.read_text().startswith("#!/usr/bin/python3 -I\n")


def rollback_check():
    rc = importlib.util.spec_from_loader("rollback_check", importlib.machinery.SourceFileLoader("rollback_check", str(REPO / "image/build/rollback-check.py")))
    m = importlib.util.module_from_spec(rc)
    rc.loader.exec_module(m)
    return m


def test_nothing_in_it_looks_like_a_rollback_to_the_build_check():
    m = rollback_check()
    for f in [SCRIPT, *DROPINS]:
        assert not m.COMMAND.search(f.read_text()), f


@pytest.mark.skipif(not sys.platform.startswith("linux"), reason="the build check runs on Linux")
def test_the_build_check_lets_it_pass_only_as_a_read_place(tmp_path):
    """The dev build of 2026-12-15 stopped here (GitHub run 49484626346): rollback-check.py reads `--delete-if-present={w}` as a program
    that may take a protected parameter away. It passes only through its KNOWN_WORDS entry, which rests on kept_protected()."""
    from test_update_source import bazzite_root
    m = rollback_check()
    root = bazzite_root(tmp_path)
    (root / "usr/libexec/tgos").mkdir(parents=True)
    shutil.copy(SCRIPT, root / "usr/libexec/tgos/tgos-update-kargs")
    assert m.check(root) == []
    m.KNOWN_WORDS.pop(("usr/libexec/tgos/tgos-update-kargs", ""))
    found = m.check(root)
    assert len(found) == 1 and "usr/libexec/tgos/tgos-update-kargs may take a protected kernel parameter away" in found[0], found


# --- KI-165: after `rpm-ostree kargs` the loaded update is found by its version, not by its layered commit -----------------------------------
def test_ki165_the_loaded_update_is_still_found_when_its_layered_commit_is_made_again(uk, tmp_path):
    """E-242 (VIRTUAL): with a package layered, 0.1.8's program logged "the loaded update ... went away" after a successful change,
    because `rpm-ostree kargs` assembles the layered commit again and the loaded update's `checksum` changes; its `base-checksum` does
    not. The update stayed loaded and started with the new parameter."""
    pc = on(uk, PC(tmp_path, V8, ROOT + PROTECTED, local_changes=True))
    assert daily(uk, pc, "0.1.9", kd(PROTECTED + ["init_on_free=1"])) == 0
    assert pc.of(pc.staged()) == ROOT + PROTECTED + ["init_on_free=1"]
    assert not any(p <= 3 for p, _ in uk.logged), uk.logged
    assert ["rpm-ostree", "cleanup", "--pending"] not in pc.calls
    assert uk.ident(pc.staged()) in uk.followed()


def test_ki165_a_loaded_update_that_rpm_ostree_did_not_stage_is_still_the_next_start(uk, tmp_path):
    """Should rpm-ostree write the changed deployment as a pending one rather than a staged one, it is still the next start."""
    pc = pc_with(uk, tmp_path)
    pc.stage_kargs = False
    assert daily(uk, pc, "0.1.9", kd(PROTECTED + ["init_on_free=1"])) == 0
    assert pc.deps[0]["staged"] is False and pc.deps[0]["booted"] is False
    assert pc.of(pc.deps[0]) == ROOT + PROTECTED + ["init_on_free=1"]
    assert not any(p <= 3 for p, _ in uk.logged), uk.logged


def test_ki165_another_version_as_the_next_start_is_still_an_error_and_is_not_removed(uk, tmp_path):
    """Between the change and the check another version became the next start (the other updater): an error, and that version is not
    removed, because it is not a copy of the running one."""
    pc = pc_with(uk, tmp_path)
    assert uk.main(["x", "before", "uupd"]) == 0
    pc.update("0.1.9", kd(PROTECTED + ["init_on_free=1"]))
    real = pc.run

    def other_updater(cmd, timeout=30):
        r = real(cmd, timeout)
        if cmd[1:2] == ["kargs"]:
            pc.update("0.1.10", kd(PROTECTED + ["init_on_free=1"]))
        return r
    uk.run = other_updater
    assert uk.main(["x", "apply", "uupd"]) == 1
    assert any(p == 3 and "went away" in msg for p, msg in uk.logged)
    assert ["rpm-ostree", "cleanup", "--pending"] not in pc.calls
    assert pc.deps[0]["version"] == "0.1.10"


def test_ki165_when_the_next_start_after_the_change_is_the_running_version_nothing_is_removed(uk, tmp_path):
    """The changed update was removed right after the change (by the user, or the other updater's check of failed versions): the
    running version is the next start again. An error, and `cleanup --pending` is not run, since nothing pending is left."""
    pc = pc_with(uk, tmp_path)
    assert uk.main(["x", "before", "uupd"]) == 0
    pc.update("0.1.9", kd(PROTECTED + ["init_on_free=1"]))
    real = pc.run

    def removed_after(cmd, timeout=30):
        r = real(cmd, timeout)
        if cmd[1:2] == ["kargs"]:
            pc.deps = [d for d in pc.deps if d["booted"] or not d.get("staged")]
        return r
    uk.run = removed_after
    assert uk.main(["x", "apply", "uupd"]) == 1
    assert pc.deps[0]["booted"] is True
    assert any(p == 3 and "went away" in msg for p, msg in uk.logged)
    assert ["rpm-ostree", "cleanup", "--pending"] not in pc.calls


def test_ki165_the_same_commit_under_another_os_name_is_not_the_loaded_update(uk, tmp_path):
    """After the change the next start is the same version's commit deployed under another OS name: not this update."""
    pc = pc_with(uk, tmp_path)
    assert uk.main(["x", "before", "uupd"]) == 0
    pc.update("0.1.9", kd(PROTECTED + ["init_on_free=1"]))
    real = pc.run

    def other_os(cmd, timeout=30):
        r = real(cmd, timeout)
        if cmd[1:2] == ["kargs"]:
            pc.deps[0] = dict(pc.deps[0], osname="other")
        return r
    uk.run = other_os
    assert uk.main(["x", "apply", "uupd"]) == 1
    assert any(p == 3 and "went away" in msg for p, msg in uk.logged)


def test_ki165_a_change_the_user_made_on_the_running_version_is_not_removed(uk, tmp_path):
    """Review of E-281: the loaded update went away after the change, and the next start is the running version with a package the user
    layered meanwhile (`rpm-ostree install`). Its commit is its own, its version the running one: it is not removed."""
    pc = on(uk, PC(tmp_path, V8, ROOT + PROTECTED, local_changes=True))
    assert uk.main(["x", "before", "uupd"]) == 0
    pc.update("0.1.9", kd(PROTECTED + ["init_on_free=1"]))
    real = pc.run

    def user_install(cmd, timeout=30):
        r = real(cmd, timeout)
        if cmd[1:2] == ["kargs"]:
            booted = next(d for d in pc.deps if d["booted"])
            pc.deps = [x for x in pc.deps if not x.get("staged")]
            pc.add("0.1.8", V8, ROOT + PROTECTED, staged=True, checksum=booted["base-checksum"])
        return r
    uk.run = user_install
    assert uk.main(["x", "apply", "uupd"]) == 1
    assert ["rpm-ostree", "cleanup", "--pending"] not in pc.calls
    assert pc.staged()["version"] == "0.1.8"
    assert any(p == 3 and "If you did not make it" in msg for p, msg in uk.logged)
