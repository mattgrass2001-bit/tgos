"""A loaded update gets the kernel parameters of its kargs.d also on a PC with local rpm-ostree changes (KI-08, E-130, D-060).

image/files/usr/libexec/tgos/tgos-update-kargs runs systemctl and rpm-ostree. Here a stand-in answers for them. It models what was read in
the source of rpm-ostree 2026.3 (`rpm-ostree upgrade` and `rpm-ostree kargs` build on the first deployment, the loaded one if there is
one; --append-if-missing compares whole words with the current parameters, --delete-if-present with the parameters before the change;
an unchanged result exits 77) and of bootc 1.17.1 (compute_apply_kargs_diff), see evidence/fixes/update-kargs/upstream-source.txt.
The deployments have the keys of rpm-ostree's JSON (evidence/M4/0.1.7/helper.txt).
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

REPO = Path(__file__).resolve().parents[1]
FILES = Path(os.environ.get("TGOS_TEST_IMAGE_FILES") or REPO / "image" / "files")
SCRIPT = FILES / "usr/libexec/tgos/tgos-update-kargs"
DROPINS = [FILES / f"usr/lib/systemd/system/{u}.service.d/30-tgos-update-kargs.conf" for u in ("uupd", "uupd-manual")]

LSM_OLD = "lsm=lockdown,capability,yama,selinux,bpf,landlock,ipe,integrity"
LSM_NEW = "lsm=lockdown,capability,yama,selinux,bpf,landlock,ipe,integrity,safesetid"
PROTECTED = ["lockdown=integrity", "module.sig_enforce=1", "sysctl.kernel.kexec_load_disabled=1", "intel_iommu=on",
             "amd_iommu=force_isolation", "iommu.passthrough=0", "iommu.strict=1", "efi=disable_early_pci_dma", LSM_OLD,
             "sysctl.kernel.yama.ptrace_scope=1", "sysctl.kernel.kptr_restrict=1", "sysctl.kernel.dmesg_restrict=1",
             "sysctl.kernel.unprivileged_bpf_disabled=1", "sysctl.kernel.perf_event_paranoid=2", "tgos.mode=protected"]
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


class PC:
    """rpm-ostree and the deployments' folders of one PC."""

    def __init__(self, tmp, kargsd, kargs, local_changes=True):
        self.tmp, self.state, self.calls, self.local = tmp, "running", [], local_changes
        self.deps, self.kargs, self.files = [], {}, {}
        self.add("0.1.8", kargsd, kargs, booted=True)

    def folder(self, d):
        return self.tmp / "ostree/deploy" / d["osname"] / "deploy" / f"{d['checksum']}.{d['serial']}"

    def add(self, version, kargsd, kargs, booted=False, staged=False, checksum=None):
        serial = max((d["serial"] for d in self.deps), default=-1) + 1
        d = {"osname": "default", "checksum": checksum or f"{len(self.deps) + 1:064x}", "serial": serial, "version": version,
             "booted": booted, "staged": staged, "pinned": False, "container-image-reference":
             "ostree-image-signed:docker://ghcr.io/mattgrass2001-bit/tgos:stable",
             "container-image-reference-digest": "sha256:" + f"{len(self.deps) + 1:064x}"}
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
        ok = lambda out="", rc=0: subprocess.CompletedProcess(cmd, rc, out, "")  # noqa: E731
        if cmd == ["systemctl", "is-system-running"]:
            return ok(self.state + "\n", 0 if self.state == "running" else 1)
        if cmd == ["rpm-ostree", "status", "--json"]:
            return ok(json.dumps({"deployments": self.deps}))
        if cmd[:3] == ["rpm-ostree", "kargs", "--unchanged-exit-77"]:
            assert all(re.fullmatch(r"--(append-if-missing|delete-if-present)=\S+", a) for a in cmd[3:]), cmd
            base = self.deps[0]                            # rpmostree_syscore_get_origin_merge_deployment(): the first one
            before, now = self.of(base), list(self.of(base))
            for a in cmd[3:]:
                if a.startswith("--append-if-missing=") and a.split("=", 1)[1] not in now:
                    now.append(a.split("=", 1)[1])
            for a in cmd[3:]:
                w = a.split("=", 1)[1]
                if a.startswith("--delete-if-present=") and w in before:
                    now.remove(w)
            if now == before:
                return ok("No changes.\n", 77)
            d = dict(base, staged=True, serial=max(x["serial"] for x in self.deps) + 1)
            self.folder(d).parent.mkdir(parents=True, exist_ok=True)
            os.symlink(self.folder(base), self.folder(d))
            self.kargs[(d["checksum"], d["serial"])] = now
            self.deps = [d] + [x for x in self.deps if not x.get("staged")]
            return ok()
        raise AssertionError(f"unexpected command {cmd}")


@pytest.fixture
def uk(tmp_path, monkeypatch):
    m = module()
    monkeypatch.setattr(m, "DEPLOY", tmp_path / "ostree/deploy")
    monkeypatch.setattr(m, "ARCH", "x86_64")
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


# --- what a new version's kargs.d changes reaches the loaded update -------------------------------------------------------------------------
def test_a_parameter_that_the_new_version_adds_is_on_the_loaded_update(uk, tmp_path):
    pc = pc_with(uk, tmp_path)
    pc.update("0.1.9", {OURS: toml(PROTECTED + ["init_on_free=1"], ["x86_64"])})
    assert uk.main(["x", "apply"]) == 0
    assert pc.of(pc.staged())[-1] == "init_on_free=1"
    assert pc.of(pc.staged()) == ROOT + PROTECTED + ["init_on_free=1"]
    assert any(p == 5 and "+init_on_free=1" in msg for p, msg in uk.logged)


def test_without_it_the_loaded_update_misses_the_parameter(uk, tmp_path):
    """What rpm-ostree did before (KI-08): the new version starts with the old parameters."""
    pc = pc_with(uk, tmp_path)
    pc.update("0.1.9", {OURS: toml(PROTECTED + ["init_on_free=1"], ["x86_64"])})
    assert "init_on_free=1" not in pc.of(pc.staged())


def test_a_changed_parameter_is_replaced_not_doubled(uk, tmp_path):
    pc = pc_with(uk, tmp_path)
    pc.update("0.1.9", {OURS: toml([LSM_NEW if w == LSM_OLD else w for w in PROTECTED], ["x86_64"])})
    uk.main(["x", "apply"])
    got = pc.of(pc.staged())
    assert LSM_NEW in got and LSM_OLD not in got and sum(w.startswith("lsm=") for w in got) == 1


def test_a_parameter_that_the_new_version_drops_goes(uk, tmp_path):
    pc = pc_with(uk, tmp_path)
    pc.update("0.1.9", {OURS: toml([w for w in PROTECTED if w != "iommu.strict=1"], ["x86_64"])})
    uk.main(["x", "apply"])
    assert "iommu.strict=1" not in pc.of(pc.staged()) and len(pc.of(pc.staged())) == len(ROOT + PROTECTED) - 1


def test_a_parameter_the_user_removed_stays_removed(uk, tmp_path):
    """Like bootc, only what the new version changes is applied: this never puts back what the user took away."""
    mine = [w for w in ROOT + PROTECTED if w != "intel_iommu=on"] + ["amdgpu.ppfeaturemask=0xffffffff"]
    pc = pc_with(uk, tmp_path, kargs=mine)
    pc.update("0.1.9", {OURS: toml(PROTECTED + ["init_on_free=1"], ["x86_64"])})
    uk.main(["x", "apply"])
    assert pc.of(pc.staged()) == mine + ["init_on_free=1"]


def test_the_bases_own_kargs_d_files_count_too(uk, tmp_path):
    pc = pc_with(uk, tmp_path)
    pc.update("0.1.9", {OURS: toml(PROTECTED, ["x86_64"]), "10-bazzite-plymouth.toml": toml(["quiet", "rhgb"]),
                        "README": "not a toml file", "20-other-arch.toml": toml(["foo=1"], ["aarch64"])})
    uk.main(["x", "apply"])
    assert pc.of(pc.staged()) == ROOT + PROTECTED + ["quiet", "rhgb"]


@pytest.mark.parametrize("case", [
    ("adds", PROTECTED + ["init_on_free=1"], ROOT + PROTECTED),
    ("drops", PROTECTED[:-1], ROOT + PROTECTED),
    ("changes lsm", [LSM_NEW if w == LSM_OLD else w for w in PROTECTED], ROOT + PROTECTED),
    ("user removed one, new adds one", PROTECTED + ["page_alloc.shuffle=1"], ROOT + PROTECTED[1:]),
    ("user added one", PROTECTED + ["init_on_free=1"], ROOT + PROTECTED + ["nowatchdog"]),
    ("only the spelling changes", [w.replace("intel_iommu", "intel-iommu") for w in PROTECTED], ROOT + PROTECTED),
    ("nothing changes", PROTECTED, ROOT + PROTECTED),
], ids=lambda c: c[0])
def test_the_rpm_ostree_path_ends_where_bootc_would(uk, tmp_path, case):
    """Two PCs on the same version with the same parameters: one updated by bootc, one by rpm-ostree and then this program."""
    _, new, kargs = case
    by_bootc = PC(tmp_path / "bootc", V8, kargs)
    by_bootc.update("0.1.9", {OURS: toml(new, ["x86_64"])}, by="bootc")
    pc = on(uk, PC(tmp_path, V8, kargs))
    pc.update("0.1.9", {OURS: toml(new, ["x86_64"])})
    assert uk.main(["x", "apply"]) == 0
    assert pc.of(pc.staged()) == by_bootc.of(by_bootc.staged())


def test_after_bootc_it_changes_nothing(uk, tmp_path):
    pc = pc_with(uk, tmp_path)
    pc.update("0.1.9", {OURS: toml(PROTECTED + ["init_on_free=1"], ["x86_64"])}, by="bootc")
    before = (pc.staged()["serial"], list(pc.of(pc.staged())))
    assert uk.main(["x", "apply"]) == 0
    assert (pc.staged()["serial"], pc.of(pc.staged())) == before
    assert any(p == 6 and "already has" in msg for p, msg in uk.logged)


# --- when it does nothing -----------------------------------------------------------------------------------------------------------------
def kargs_calls(pc):
    return [c for c in pc.calls if c[:2] == ["rpm-ostree", "kargs"]]


def test_nothing_loaded_nothing_done(uk, tmp_path):
    pc = pc_with(uk, tmp_path)
    assert uk.main(["x", "apply"]) == 0
    assert pc.calls == [["systemctl", "is-system-running"], ["rpm-ostree", "status", "--json"]]


def test_a_degraded_pc_is_not_taken_for_one_that_shuts_down(uk, tmp_path):
    pc = pc_with(uk, tmp_path)
    pc.state = "degraded"
    pc.update("0.1.9", {OURS: toml(PROTECTED + ["init_on_free=1"], ["x86_64"])})
    uk.main(["x", "apply"])
    assert "init_on_free=1" in pc.of(pc.staged())


def test_nothing_while_the_pc_shuts_down(uk, tmp_path):
    pc = pc_with(uk, tmp_path)
    pc.update("0.1.9", {OURS: toml(PROTECTED + ["init_on_free=1"], ["x86_64"])})
    pc.state = "stopping"
    assert uk.main(["x", "apply"]) == 0
    assert pc.calls == [["systemctl", "is-system-running"]]


def test_a_parameter_change_of_the_same_version_is_left_alone(uk, tmp_path):
    """`ujust tgos-restore-parameters` or `rpm-ostree kargs` by hand loads the same version with other parameters: the same kargs.d."""
    pc = pc_with(uk, tmp_path)
    booted = pc.deps[0]
    pc.add("0.1.8", None, ROOT + PROTECTED + ["nowatchdog"], staged=True, checksum=booted["checksum"])
    assert uk.main(["x", "apply"]) == 0
    assert kargs_calls(pc) == []


def test_nothing_when_the_running_version_is_not_the_next_start(uk, tmp_path):
    """Started from the boot menu: rpm-ostree took the next start's parameters, bootc the running one's. Which kargs.d they came with
    cannot be told, so nothing is changed."""
    pc = pc_with(uk, tmp_path)
    pc.add("0.1.7", {OURS: toml(PROTECTED[:-1], ["x86_64"])}, ROOT + PROTECTED[:-1])
    pc.deps = [pc.deps[1], pc.deps[0]]                       # 0.1.7 is the next start, 0.1.8 runs
    pc.deps[0]["booted"], pc.deps[1]["booted"] = False, True
    pc.update("0.1.9", {OURS: toml(PROTECTED + ["init_on_free=1"], ["x86_64"])})
    assert uk.main(["x", "apply"]) == 0
    assert kargs_calls(pc) == [] and any(p == 4 and "boot menu" in msg for p, msg in uk.logged)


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
    pc.update("0.1.9", {OURS: toml(PROTECTED, ["x86_64"]), "20-new.toml": bad})
    assert uk.main(["x", "apply"]) == 1
    assert kargs_calls(pc) == [] and any(p == 3 for p, _ in uk.logged)


def test_a_missing_deployment_folder_is_not_read_as_no_parameters(uk, tmp_path):
    pc = pc_with(uk, tmp_path)
    d = pc.update("0.1.9", {OURS: toml(PROTECTED, ["x86_64"])})
    shutil.rmtree(pc.folder(d))
    assert uk.main(["x", "apply"]) == 1
    assert kargs_calls(pc) == []


def test_a_failure_of_rpm_ostree_is_reported_with_the_way_out(uk, tmp_path):
    pc = pc_with(uk, tmp_path)
    pc.update("0.1.9", {OURS: toml(PROTECTED + ["init_on_free=1"], ["x86_64"])})
    real = pc.run
    uk.run = lambda cmd, timeout=30: subprocess.CompletedProcess(cmd, 1, "", "error: busy") if cmd[1:2] == ["kargs"] else real(cmd, timeout)
    assert uk.main(["x", "apply"]) == 1
    assert any(p == 3 and "ujust tgos-restore-parameters" in msg and "+init_on_free=1" in msg for p, msg in uk.logged)


def test_errors_never_stop_an_update(uk):
    def broken(cmd, timeout=30):
        raise subprocess.TimeoutExpired(cmd, timeout)
    uk.run = broken
    assert uk.main(["x", "apply"]) == 1
    uk.run = lambda cmd, timeout=30: subprocess.CompletedProcess(cmd, 0 if cmd[0] == "systemctl" else 1, "running", "no daemon")
    assert uk.main(["x", "apply"]) == 1
    assert [p for p, _ in uk.logged] == [3, 3]


@pytest.mark.parametrize("argv", [[], ["apply", "x"], ["bogus"]])
def test_a_wrong_call_does_nothing(uk, argv):
    uk.run = lambda cmd, timeout=30: pytest.fail(f"ran {cmd}")
    assert uk.main(["x", *argv]) == 2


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
    assert lines == ["[Service]", "ExecStopPost=-/usr/libexec/tgos/tgos-update-kargs apply", "TimeoutStopSec=600"]
    other = dropin.parent / "20-tgos-failed-updates.conf"
    assert other.exists() and sorted([other.name, dropin.name])[0] == other.name   # drop-ins apply in name order


def test_the_build_checks_the_script():
    build = (REPO / "image/build/build.sh").read_text()
    assert "/usr/libexec/tgos/tgos-update-kargs /usr/libexec/tgos/tgos-failed-updates /usr/bin/tgos; do" in build
    # and the image's own kargs.d must be readable by it, or the build stops
    assert 'words = m.kargs_d(pathlib.Path("/"))\nassert "tgos.mode=protected" in words, words\n' in build
    assert SCRIPT.stat().st_mode & 0o111 and SCRIPT.read_text().startswith("#!/usr/bin/python3 -I\n")


def test_nothing_in_it_looks_like_a_rollback_to_the_build_check():
    rc = importlib.util.spec_from_loader("rollback_check", importlib.machinery.SourceFileLoader("rollback_check", str(REPO / "image/build/rollback-check.py")))
    m = importlib.util.module_from_spec(rc)
    rc.loader.exec_module(m)
    for f in [SCRIPT, *DROPINS]:
        assert not m.COMMAND.search(f.read_text()), f
