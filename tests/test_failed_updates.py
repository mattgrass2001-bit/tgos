"""A version that greenboot took back is not loaded again by the daily update (image/files/usr/libexec/tgos/tgos-failed-updates, E-087).

The program runs rpm-ostree and journalctl. Here a stand-in answers for them with deployments shaped like rpm-ostree 2026.3's JSON (the keys
in evidence/M4/0.1.7/helper.txt), and greenboot's lines are those of greenboot 0.16.4 to 0.16.7 (src/main.rs, health_check;
evidence/fixes/failed-updates/greenboot-source.txt).
"""
import importlib.machinery
import importlib.util
import json
import os
import re
import stat
import subprocess
import sys
import time
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[1]
FILES = Path(os.environ.get("TGOS_TEST_IMAGE_FILES") or REPO / "image" / "files")
SCRIPT = FILES / "usr/libexec/tgos/tgos-failed-updates"
HOOK = FILES / "usr/lib/greenboot/green.d/50-tgos-failed-updates"
DROPINS = [FILES / f"usr/lib/systemd/system/{u}.service.d/20-tgos-failed-updates.conf" for u in ("uupd", "uupd-manual")]

LONG_FORM = re.compile(r"\b(?:is|are|does|do|did|could|has) not\b|\bcannot\b|\b(?:it|that|there) is\b")      # what the page Updates draws says isn't, doesn't, it's
GOOD, BAD, NEXT = "sha256:" + "a" * 64, "sha256:" + "b" * 64, "sha256:" + "c" * 64
REF = "ostree-image-signed:docker://ghcr.io/mattgrass2001-bit/tgos:stable"
# greenboot's lines in the journal of the start after its way back (src/main.rs): after failed health checks (BootState::PreviousRollback),
# and after GRUB started another version than the loaded one (BootState::GrubFallback, also a choice in the boot menu). The ids are the
# deployment ids that greenboot compares.
BACK = ("INFO  greenboot            > FALLBACK BOOT DETECTED! Default bootc deployment has been rolled back.\n"
        "INFO  greenboot::handler   > System detected as bootc")
GRUB = ("WARN  greenboot            > GRUB kernel fallback detected: expected deployment default-" + "b" * 64 + ".0, booted default-"
        + "a" * 64 + ".0\nINFO  greenboot            > GRUB kernel fallback detected - new deployment failed to boot\n"
        "INFO  greenboot            > Rollback to previous deployment completed successfully")
NORMAL = "INFO  greenboot            > greenboot health-check passed."
JOURNAL_CMD = ["journalctl", "-q", "-b", "0", "-u", "greenboot-healthcheck.service", "-o", "cat", "--no-pager"]


def module():
    """The script as a module, without leaving bytecode next to it (image/files is installed as it is)."""
    sys.dont_write_bytecode, old = True, sys.dont_write_bytecode
    try:
        spec = importlib.util.spec_from_loader("failed_updates", importlib.machinery.SourceFileLoader("failed_updates", str(SCRIPT)))
        m = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(m)
        return m
    finally:
        sys.dont_write_bytecode = old


def dep(version, digest, booted=False, staged=False, checksum=None):
    keys = ["base-commit-meta", "base-local-replacements", "base-remote-replacements", "base-removals", "id", "initramfs-args",
            "initramfs-etc", "osname", "packages", "pinned", "regenerate-initramfs", "requested-base-local-replacements",
            "requested-base-removals", "requested-local-fileoverride-packages", "requested-local-packages", "requested-packages",
            "serial", "timestamp", "unlocked"]
    d = {k: [] for k in keys} | {"pinned": False, "unlocked": "none", "osname": "default", "serial": 0, "timestamp": 1765000000}
    return d | {"version": version, "container-image-reference": REF, "container-image-reference-digest": digest,
                "booted": booted, "staged": staged, "checksum": checksum or digest[7:]}


# rpm-ostree's versions as TGOS writes them, and one commit time for all: TGOS images carry their Bazzite base's date, so the time cannot
# tell two versions apart (independent review, R-2).
def v(x, base="20261207"):
    return f"45.{base}-tgos.{x}"


# As `rpm-ostree cleanup` prints them: the words around them come from the client and the bus (rpmostree-builtin-cleanup.cxx, GLib's G_IO_ERROR_BUSY).
HELD = "error: cleanup: Invoking cleanup: GDBus.Error:org.gtk.GDBus.UnmappedGError.Quark._g_2dio_2derror_2dquark.Code26: System transaction in progress\n"
WORKS = "error: cleanup: Invoking cleanup: GDBus.Error:org.projectatomic.rpmostreed.Error.Failed: Transaction in progress: install cowsay\n You can cancel the current transaction with `rpm-ostree cancel`\n"


class PC:
    """rpm-ostree and journalctl of one PC, as far as the program asks them."""

    def __init__(self, deps, journal=NORMAL):
        self.deps, self.journal, self.calls = deps, journal, []
        self.state, self.working, self.service = "running", None, True   # systemctl is-system-running; an update still loading
        self.busy = False                                   # rpm-ostree works for another client (the updater app, for example)
        self.units = set()                                  # the updaters' units that run now (bootc's update is no rpm-ostree transaction)
        self.bootc, self.download_only, self.lock_file = True, True, None   # bootc can tell; it shows downloadOnly (newer bootc)
        self.held, self.why = 0, HELD                       # so many times rpm-ostree cannot begin and gives up at once, and what it says
        self.commits = {}                                   # what ostree answers about a commit with local changes, instead of its image's digest
        self.failed, self.bootc_says = set(), {}            # units that failed; what bootc says differently of the loaded deployment
        self.stages_meanwhile = None                        # (digest, version) loaded by someone else right before the lock
        self.registry = None                                # what the address names, as (digest, version), for `offered`
        self.uupd = ""                                      # what the updater's last run wrote to the journal
        self.releases = []                                  # what GitHub answers about the project's releases (KI-427)
        self.grubenv = {"boot_success": "1"}                # GRUB's environment, as grub2-editenv lists it (None: it cannot be read)

    def run(self, cmd, timeout=120):
        self.calls.append(cmd)
        if cmd[:3] == ["rpm-ostree", "status", "--json"]:
            if not self.service:                            # cannot be started while the PC shuts down
                raise subprocess.CalledProcessError(1, cmd, "", "error: Activation of org.projectatomic.rpmostree1 timed out")
            if self.working and self.working.get("stops_after") == self.working["steps"]:
                self.service = False                        # the service goes away in the middle of the wait
            if self.working:                                # rpm-ostree's service goes on without the updater; it ends a step later
                self.working["steps"] -= 1
                if self.working["steps"] < 0:
                    self.update(*self.working["update"])
                    self.working = None
            return json.dumps({"deployments": self.deps, "transaction": ["Upgrade", ":1.42", "/org/projectatomic/rpmostree1/default"]
                               if self.working or self.busy else None})
        if cmd[:3] == ["rpm-ostree", "cleanup", "--pending"]:
            # rpm-ostree removes every deployment that is not pinned and comes before the running one, not only a loaded update
            # (rpmostree_syscore_filter_deployments, src/daemon/rpmostree-sysroot-core.cxx; ostree's own "pending").
            if self.held:
                self.held -= 1
                raise subprocess.CalledProcessError(1, cmd, "", self.why)
            at = next(n for n, d in enumerate(self.deps) if d["booted"])
            self.deps = [d for d in self.deps[:at] if d.get("pinned")] + self.deps[at:]
            return ""
        if cmd[:3] == ["ostree", "admin", "set-default"] and len(cmd) == 4:
            # ostree's list has a loaded (staged) deployment first, as rpm-ostree's has. The entry moves to the top, and a loaded deployment
            # that is no longer first is dropped (ot-admin-builtin-set-default.c; ostree-sysroot-deploy.c, "silently dropped").
            i = int(cmd[3])
            moved = [self.deps[i]] + self.deps[:i] + self.deps[i + 1:]
            self.deps = moved[:1] + [d for d in moved[1:] if d.get("staged") is not True]
            return ""
        if cmd == ["/usr/bin/tgos", "bootentries", "regenerate", "--quiet"]:       # after the menu was turned around (review of D-460)
            self.general_entries_of = [d["checksum"] for d in self.deps]
            return ""
        if cmd == ["bootc", "status", "--format=json"]:
            # bootc reads ostree itself, without rpm-ostree's service. A deployment with local rpm-ostree changes has no image and is
            # "incompatible" (crates/lib/src/spec.rs, BootEntry; uupd's drv/system/system.go reads the same fields).
            if not self.bootc:
                raise subprocess.CalledProcessError(1, cmd, "", "error: Initializing storage")
            def entry(d):
                own = any(d.get(k) for k in ("requested-packages", "requested-local-packages", "requested-base-removals"))
                image = None if own else {"image": {"image": REF.split("docker://")[-1], "transport": "registry"},
                                          "version": d["version"], "timestamp": None, "imageDigest": d["container-image-reference-digest"],
                                          "architecture": "amd64"}
                out = {"image": image, "cachedUpdate": None, "incompatible": own, "pinned": bool(d.get("pinned")),
                       "ostree": {"stateroot": "default", "checksum": d["checksum"], "deploySerial": 0}}
                return out | ({"downloadOnly": d.get("finalization-locked") is True} if self.download_only else {})
            staged = next((d for d in self.deps if d.get("staged")), None)
            booted = next(d for d in self.deps if d["booted"])
            said = entry(staged) if staged else None
            if said is not None:                            # "image_": keys of the image to say differently
                said |= {k: v for k, v in self.bootc_says.items() if k != "image_"}
                if said["image"] is not None:
                    said["image"] |= self.bootc_says.get("image_", {})
            return json.dumps({"apiVersion": "org.containers.bootc/v1", "kind": "BootcHost",
                               "status": {"staged": said, "booted": entry(booted), "rollback": None}})
        if cmd[:2] == ["ostree", "rev-parse"] and cmd[2].endswith("^"):   # the commit with local changes: its parent is the image's commit
            d = next((d for d in self.deps if d["checksum"] == cmd[2][:-1]), None)
            if d is None or not d.get("requested-packages"):
                raise subprocess.CalledProcessError(1, cmd, "", f"error: Commit {cmd[2][:-1]} has no parent")
            return "ba5e" + d["container-image-reference-digest"][11:] + "\n"
        if cmd[:3] == ["ostree", "show", "--print-metadata-key=ostree.manifest-digest"]:
            d = next((d for d in self.deps if "ba5e" + d["container-image-reference-digest"][11:] == cmd[3]), None)
            own = next((d for d in self.deps if d["checksum"] == cmd[3]), None)
            if own is not None and own.get("requested-packages") and not own.get("in-the-image"):     # rpm-ostree's own commit has other metadata
                raise subprocess.CalledProcessError(1, cmd, "", "error: No such metadata key 'ostree.manifest-digest'\n")
            d = own or d
            return self.commits.get(d["checksum"], f"'{d['container-image-reference-digest']}'") + "\n"
        if cmd[:3] == ["ostree", "admin", "lock-finalization"]:
            # ot-admin-builtin-lock-finalization.c: the loaded deployment's data gets "locked" (or loses it with --unlock), and ostree's
            # mark in /run is written (or removed; ostree_sysroot_change_finalization); ostree-finalize-staged then does not write a
            # locked deployment into the boot menu.
            if self.stages_meanwhile:                       # another deployment is loaded right before the lock
                self.update(*self.stages_meanwhile)
                self.stages_meanwhile = None
            staged = next((d for d in self.deps if d.get("staged")), None)
            if staged is None:
                raise subprocess.CalledProcessError(1, cmd, "", "error: No staged deployment")
            lock = cmd[3:] != ["--unlock"]
            staged["finalization-locked"] = lock
            if self.lock_file is not None:
                self.lock_file.parent.mkdir(parents=True, exist_ok=True)
                self.lock_file.touch() if lock else self.lock_file.unlink(missing_ok=True)
            return "Staged deployment is now " + ("finalization locked\n" if lock else "queued to apply on shutdown\n")
        if cmd == JOURNAL_CMD:
            return self.journal
        if cmd == ["grub2-editenv", "/boot/grub2/grubenv", "list"]:   # E-224: whether GRUB's count of starts ended
            if getattr(self, "grubenv", None) is None:
                raise subprocess.CalledProcessError(1, cmd, "", "error: cannot open /boot/grub2/grubenv")
            return "".join(f"{k}={v}\n" for k, v in self.grubenv.items())
        if cmd[0] == "curl":                                # KI-427: the page of releases
            assert cmd[1] == "-q" and cmd[-1].startswith("https://api.github.com/repos/mattgrass2001-bit/tgos/releases?") and cmd[cmd.index("--proto") + 1] == "=https"
            assert "-sSf" in cmd and int(cmd[cmd.index("--max-time") + 1]) <= 10 and timeout <= 15             # a shutdown that begins now waits for it
            if isinstance(self.releases, Exception):
                raise self.releases
            return self.releases if isinstance(self.releases, str) else json.dumps(self.releases)
        if cmd[0] == "skopeo" and self.registry is not None:
            return json.dumps({"Digest": self.registry[0], "Labels": {"org.opencontainers.image.version": self.registry[1]}})
        raise AssertionError(f"unexpected command {cmd}")

    def ask(self, cmd, timeout=10):
        self.calls.append(cmd)
        if cmd[:2] == ["systemctl", "show"]:                # E-223: what `status` asks of the daily update's units
            unit, props = cmd[2], [c.removeprefix("--property=") for c in cmd[3:] if c.startswith("--property=")]
            said = getattr(self, "shows", {}).get(unit, {"LoadState": "not-found"})
            return "".join(f"{k}={said.get(k, '')}\n" for k in props)
        if cmd[:2] == ["systemctl", "is-active"]:           # a unit in self.units is "active", unless self.unit_state names its state
            return "".join((getattr(self, "unit_state", {}).get(u, "active") if u in self.units else "failed" if u in self.failed else "inactive")
                           + "\n" for u in cmd[2:])
        if cmd[0] == "journalctl":                          # D-387: what uupd's last run wrote (`tried`)
            assert cmd[2] in ("--unit=uupd.service", "--unit=uupd-manual.service") and "--invocation=0" in cmd
            return self.uupd
        assert cmd == ["systemctl", "is-system-running"] and timeout
        return self.state + "\n"

    def update(self, digest, version):
        """What the daily update does: it loads the newest image of the address for the next start, unless that already starts."""
        if digest not in {d["container-image-reference-digest"] for d in self.deps if d["booted"] or d.get("staged")}:
            self.deps = [dep(version, digest, staged=True)] + [d for d in self.deps if not d.get("staged")]
            if self.lock_file is not None:                  # a new loaded deployment removes ostree's mark ("Also remove the lock")
                self.lock_file.unlink(missing_ok=True)

    def next_start(self):
        """A loaded deployment whose finalization is locked is not written into the boot menu at the shutdown."""
        return next(d for d in self.deps if not d.get("finalization-locked"))["container-image-reference-digest"]


@pytest.fixture
def fu(tmp_path, monkeypatch):
    m = module()
    monkeypatch.setattr(m, "STATE", tmp_path / "var/lib/tgos/failed-updates.json")
    monkeypatch.setattr(m, "BEFORE", tmp_path / "run/tgos")
    monkeypatch.setattr(m, "LOCKED", tmp_path / "run/ostree/staged-deployment-locked", raising=False)   # since E-173
    m.logged = []
    monkeypatch.setattr(m, "log", lambda prio, msg: m.logged.append((prio, msg)))
    clock = {"now": 1000.0}                                 # the waits at shutdown take no real time
    monkeypatch.setattr(m, "time", type("T", (), {"monotonic": staticmethod(lambda: clock["now"]),
                                                  "sleep": staticmethod(lambda s: clock.__setitem__("now", clock["now"] + s)),
                                                  "time": staticmethod(time.time), "localtime": staticmethod(time.localtime), "strftime": staticmethod(time.strftime),
                                                  "gmtime": staticmethod(time.gmtime)}))
    m.clock = clock
    return m


def on(fu, pc):
    fu.run, fu.ask = pc.run, pc.ask
    return pc


def listed(fu):
    return [e["digest"] for e in fu.load()]


# --- recording what greenboot took back ---------------------------------------------------------------------------------------------------------------------------------------
def test_a_version_that_greenboot_took_back_is_listed(fu):
    on(fu, PC([dep("0.1.8", GOOD, booted=True), dep("0.1.9", BAD)], journal=BACK))
    assert fu.main(["x", "record"]) == 0
    assert listed(fu) == [BAD]
    e = fu.load()[0]
    assert e["version"] == "0.1.9" and e["came_back_to"] == "0.1.8" and "FALLBACK BOOT DETECTED" in e["greenboot"]
    assert any(p == 4 and "failed its start-up health check" in msg and "sudo bootc upgrade" in msg for p, msg in fu.logged)
    assert stat.S_IMODE(fu.STATE.stat().st_mode) == 0o644


def test_a_version_grub_did_not_start_is_not_listed(fu):
    """greenboot cannot tell a version GRUB could not start from a choice in the boot menu, and makes both permanent. Neither is noted:
    a person who picked the older version in the menu has not seen the new one fail."""
    on(fu, PC([dep("0.1.8", GOOD, booted=True), dep("0.1.9", BAD)], journal=GRUB))
    assert fu.main(["x", "record"]) == 0
    assert listed(fu) == [] and not fu.STATE.exists()
    assert any(p == 6 and "not noted" in msg for p, msg in fu.logged)


def test_an_update_loaded_already_is_not_taken_for_the_failed_version(fu):
    on(fu, PC([dep("0.1.10", NEXT, staged=True), dep("0.1.8", GOOD, booted=True), dep("0.1.9", BAD)], journal=BACK))
    fu.main(["x", "record"])
    assert listed(fu) == [BAD]


def test_a_normal_start_lists_nothing(fu):
    on(fu, PC([dep("0.1.9", BAD, booted=True), dep("0.1.8", GOOD)]))
    fu.main(["x", "record"])
    assert listed(fu) == [] and not fu.STATE.exists()


def test_only_this_starts_journal_is_read(fu):
    """greenboot's line from an earlier start must not count again: the program asks for this start (-b 0) and greenboot's unit only,
    and the stand-in answers that exact question and no other."""
    pc = on(fu, PC([dep("0.1.8", GOOD, booted=True), dep("0.1.9", BAD)], journal=BACK))
    fu.main(["x", "record"])
    assert [c for c in pc.calls if c[0] == "journalctl"] == [JOURNAL_CMD]


def test_greenboots_line_without_the_deployment_type_counts_too(fu):
    on(fu, PC([dep("0.1.8", GOOD, booted=True), dep("0.1.9", BAD)], journal="FALLBACK BOOT DETECTED! Cannot determine the deployment type."))
    fu.main(["x", "record"])
    assert listed(fu) == [BAD]


def test_nothing_is_noted_when_the_running_version_does_not_start_next(fu):
    """greenboot's way back makes the running version the next start. If something else starts next, the second choice may well be the
    running version itself, which must never be listed."""
    on(fu, PC([dep("0.1.9", BAD), dep("0.1.8", GOOD, booted=True)], journal=BACK))
    fu.main(["x", "record"])
    assert listed(fu) == []
    assert any(p == 4 and "nothing noted" in msg for p, msg in fu.logged)


def test_the_same_image_with_other_kernel_parameters_is_not_listed(fu):
    on(fu, PC([dep("0.1.8", GOOD, booted=True), dep("0.1.8", GOOD, checksum="other")], journal=BACK))
    fu.main(["x", "record"])
    assert listed(fu) == []
    assert any("nothing noted" in msg for _, msg in fu.logged)


def test_a_listed_version_that_starts_healthy_comes_off_the_list(fu):
    on(fu, PC([dep("0.1.8", GOOD, booted=True), dep("0.1.9", BAD)], journal=BACK))
    fu.main(["x", "record"])
    on(fu, PC([dep("0.1.9", BAD, booted=True), dep("0.1.8", GOOD)]))        # tried again by hand, and it worked
    fu.main(["x", "record"])
    assert listed(fu) == []
    assert any("started healthy now" in msg for _, msg in fu.logged)


def test_a_version_is_listed_once(fu):
    for _ in range(3):
        on(fu, PC([dep("0.1.8", GOOD, booted=True), dep("0.1.9", BAD)], journal=BACK))
        fu.main(["x", "record"])
    assert listed(fu) == [BAD]


def test_a_list_that_does_not_fit_on_the_disk_leaves_the_old_one_and_nothing_else(fu, monkeypatch):
    """The daily update tries it every day: a file that is left each time would fill a full disk further."""
    fu.save([{"digest": BAD}])

    def full(doc, f, **_):
        f.write('{"format"')
        raise OSError(28, "No space left on device")
    monkeypatch.setattr(fu.json, "dump", full)
    with pytest.raises(OSError):
        fu.save([{"digest": BAD}, {"digest": NEXT}])
    assert listed(fu) == [BAD] and [f.name for f in fu.STATE.parent.iterdir()] == [fu.STATE.name]


def test_the_list_keeps_the_newest_entries(fu):
    digests = [f"sha256:{i:064x}" for i in range(fu.KEEP + 5)]
    for d in digests:
        on(fu, PC([dep("0.1.8", GOOD, booted=True), dep("x", d)], journal=BACK))
        fu.main(["x", "record"])
    assert listed(fu) == digests[-fu.KEEP:]


# --- the note for the desktop (E-222, D-110) ------------------------------------------------------------------------------------------------------------------------------------
# greenboot says that it went back only in /etc/motd.d, which a terminal shows and the desktop does not. record leaves a note at every healthy
# start, which `tgos-dashboard --update-notice` shows at the login (src/tgos/dashboard/notice.py, tests/test_login_notice.py).
DESK_BOOT = "6d1a7c58-0b7e-4f5e-9a35-2f1c0e8b9d41"


@pytest.fixture
def desk(fu, tmp_path, monkeypatch):
    boot = tmp_path / "proc/boot_id"
    boot.parent.mkdir()
    boot.write_text(DESK_BOOT + "\n")
    monkeypatch.setattr(fu, "BOOT_ID", boot)
    return fu


def told(fu):
    return json.loads(fu.note_file().read_text())


def test_the_desktop_is_told_that_greenboot_went_back(desk):
    on(desk, PC([dep("45.20261214-tgos.0.1.8", GOOD, booted=True), dep("45.20261214-tgos.0.1.9", BAD)], journal=BACK))
    assert desk.main(["x", "record"]) == 0 and listed(desk) == [BAD]
    assert told(desk) == {"format": "tgos-update-notice/1", "boot_id": DESK_BOOT, "kind": "went_back", "left": "0.1.9", "now": "0.1.8"}
    assert desk.note_file() == desk.BEFORE / "update-notice.json"
    assert stat.S_IMODE(desk.note_file().stat().st_mode) == 0o644 and stat.S_IMODE(desk.BEFORE.stat().st_mode) == 0o755
    assert sorted(f.name for f in desk.BEFORE.iterdir()) == ["update-notice.json"]          # no temporary file is left


def test_the_desktop_is_told_that_grub_started_the_previous_version(desk):
    """greenboot made the running version the next start, so the second entry is the update that did not start. The list stays empty:
    a choice in the boot menu looks the same."""
    on(desk, PC([dep("0.1.8", GOOD, booted=True), dep("0.1.9", BAD)], journal=GRUB))
    assert desk.main(["x", "record"]) == 0 and listed(desk) == []
    assert told(desk) | {"boot_id": ""} == {"format": "tgos-update-notice/1", "boot_id": "", "kind": "not_started", "left": "0.1.9",
                                            "now": "0.1.8"}
    on(desk, PC([dep("0.1.9", BAD), dep("0.1.8", GOOD, booted=True)], journal=GRUB))     # greenboot's own step failed: done here (KI-192)
    desk.main(["x", "record"])
    assert (told(desk)["kind"], told(desk)["left"], told(desk)["now"]) == ("not_started", "0.1.9", "0.1.8")


def test_a_normal_start_tells_the_desktop_that_nothing_happened(desk):
    """The note comes at every healthy start, so that the notice knows that this start was looked at and need not wait any longer."""
    on(desk, PC([dep("0.1.9", BAD, booted=True), dep("0.1.8", GOOD)]))
    desk.main(["x", "record"])
    assert told(desk) == {"format": "tgos-update-notice/1", "boot_id": DESK_BOOT, "kind": "none", "left": "", "now": "0.1.9"}


@pytest.mark.parametrize("deps, left", [
    ([dep("0.1.9", BAD), dep("0.1.8", GOOD, booted=True)], ""),                            # the running version does not start next
    ([dep("0.1.8", GOOD, booted=True), dep("0.1.8", GOOD, checksum="other")], ""),         # the same image: nothing to skip
])
def test_a_way_back_that_lists_nothing_is_told_without_saying_that_updates_skip_it(desk, deps, left):
    """greenboot went back all the same: the desktop is told, as a way back that's not on the list (review F-2)."""
    on(desk, PC(deps, journal=BACK))
    desk.main(["x", "record"])
    assert listed(desk) == [] and (told(desk)["kind"], told(desk)["left"], told(desk)["now"]) == ("went_back_unlisted", left, "0.1.8")


def test_a_list_that_cannot_be_saved_still_tells_the_desktop(desk, monkeypatch):
    """A full or read-only /var: the version is not on the list, so the desktop is told only that greenboot went back, and record
    fails as before, so that the journal says why (review F-1)."""
    on(desk, PC([dep("0.1.8", GOOD, booted=True), dep("0.1.9", BAD)], journal=BACK))

    def full(entries):
        raise OSError(28, "No space left on device")
    monkeypatch.setattr(desk, "save", full)
    assert desk.main(["x", "record"]) == 1 and listed(desk) == []
    assert (told(desk)["kind"], told(desk)["left"], told(desk)["now"]) == ("went_back_unlisted", "0.1.9", "0.1.8")
    assert any(p == 3 and "No space left" in msg for p, msg in desk.logged)


def test_a_version_listed_before_counts_as_listed_when_the_list_cannot_be_saved(desk, monkeypatch):
    """The failed version is on the list on disk from an earlier way back; this run's change (the running version, listed too, comes off
    because it started healthy) cannot be saved. Updates still skip the failed version, and the desktop may say so."""
    desk.STATE.parent.mkdir(parents=True)
    desk.STATE.write_text(json.dumps({"format": desk.FORMAT, "entries": [{"digest": GOOD}, {"digest": BAD}]}))
    on(desk, PC([dep("0.1.8", GOOD, booted=True), dep("0.1.9", BAD)], journal=BACK))
    monkeypatch.setattr(desk, "save", lambda entries: (_ for _ in ()).throw(OSError(30, "Read-only file system")))
    assert desk.main(["x", "record"]) == 1
    assert listed(desk) == [GOOD, BAD] and told(desk)["kind"] == "went_back"


def test_two_builds_of_one_version_are_told_apart(desk):
    """Two developer builds have the same version number; the notice names the start of each digest (review F-4)."""
    on(desk, PC([dep("45.1-tgos.0.1.9", GOOD, booted=True), dep("45.2-tgos.0.1.9", BAD)], journal=BACK))
    desk.main(["x", "record"])
    assert (told(desk)["left"], told(desk)["now"]) == (f"0.1.9 (build {BAD[7:19]})", f"0.1.9 (build {GOOD[7:19]})")
    on(desk, PC([dep("45.1-tgos.0.1.8", GOOD, booted=True), dep("45.2-tgos.0.1.9", BAD)], journal=BACK))
    desk.main(["x", "record"])
    assert (told(desk)["left"], told(desk)["now"]) == ("0.1.9", "0.1.8")


def test_a_version_tried_again_by_hand_that_fails_again_is_told_again(desk):
    on(desk, PC([dep("0.1.8", GOOD, booted=True), dep("0.1.9", BAD)], journal=BACK))
    desk.main(["x", "record"])
    desk.note_file().unlink()
    desk.main(["x", "record"])                                                             # listed already: still on the list
    assert listed(desk) == [BAD] and told(desk)["kind"] == "went_back"


def test_a_note_that_cannot_be_written_changes_nothing_else(desk, tmp_path, monkeypatch):
    on(desk, PC([dep("0.1.8", GOOD, booted=True), dep("0.1.9", BAD)], journal=BACK))
    monkeypatch.setattr(desk, "BOOT_ID", tmp_path / "no-such-file")
    assert desk.main(["x", "record"]) == 0 and listed(desk) == [BAD]                       # the list is kept all the same
    assert not desk.note_file().exists()
    assert any(p == 4 and "note for the desktop could not be written" in msg for p, msg in desk.logged)
    monkeypatch.setattr(desk, "BOOT_ID", tmp_path / "proc/boot_id")
    desk.BEFORE.mkdir(parents=True, exist_ok=True)
    desk.note_file().mkdir()                                                               # something else in the way
    assert desk.main(["x", "record"]) == 0
    assert sorted(f.name for f in desk.BEFORE.iterdir()) == ["update-notice.json"]          # the temporary file went again


def test_the_note_is_what_the_notice_reads(desk):
    """The two ends together: the note that record writes gives the notice's text."""
    from tgos.dashboard import notice
    on(desk, PC([dep("45.20261214-tgos.0.1.8", GOOD, booted=True), dep("45.20261214-tgos.0.1.9", BAD)], journal=BACK))
    desk.main(["x", "record"])
    assert desk.NOTE_FORMAT == notice.UPDATE_FORMAT
    assert notice.update_notice_for(told(desk)).body.startswith("The update 0.1.9 didn't pass its checks at the start, so this PC "
                                                                "runs 0.1.8 again.")
    on(desk, PC([dep("0.1.8", GOOD, booted=True), dep("0.1.9", BAD)], journal=GRUB))
    desk.main(["x", "record"])
    assert notice.update_notice_for(told(desk)).title == "TGOS started the previous version"
    on(desk, PC([dep("0.1.9", BAD, booted=True), dep("0.1.8", GOOD)]))
    desk.main(["x", "record"])
    assert notice.update_notice_for(told(desk)) is None


# --- the first start of a newer version is told too (E-311, D-156) --------------------------------------------------------------------------------------------------------------------
def noted(fu):
    return json.loads(fu.last_file().read_text())


def started(fu, deps, journal=NORMAL):
    on(fu, PC(deps, journal=journal))
    assert fu.main(["x", "record"]) == 0
    return told(fu)["kind"], told(fu)["left"], told(fu)["now"]


def test_the_first_start_of_a_newer_version_is_told_once(desk):
    old, new = dep(v("0.1.8"), GOOD), dep(v("0.1.9"), BAD)
    assert started(desk, [dep(v("0.1.8"), GOOD, booted=True)]) == ("none", "", "0.1.8")
    assert noted(desk) == {"format": "tgos-last-start/1", "digest": GOOD, "version": v("0.1.8"), "entry": desk.entry_of(old)}
    assert desk.last_file() == desk.STATE.parent / "last-start.json" and stat.S_IMODE(desk.last_file().stat().st_mode) == 0o644
    assert started(desk, [new | {"booted": True}, old]) == ("updated", "0.1.8", "0.1.9")
    assert started(desk, [new | {"booted": True}, old]) == ("none", "", "0.1.9")          # its second start
    assert noted(desk)["digest"] == BAD and listed(desk) == []


def test_the_first_start_with_this_program_takes_the_boot_menus_other_version_for_the_one_before(desk):
    """An update from 0.1.8, which has no such file: the version before is the boot menu's other one. A fresh installation has none."""
    assert started(desk, [dep(v("0.1.9"), BAD, booted=True), dep(v("0.1.8"), GOOD)]) == ("updated", "0.1.8", "0.1.9")
    desk.last_file().unlink()
    assert started(desk, [dep(v("0.1.9"), BAD, booted=True)]) == ("none", "", "0.1.9")
    desk.last_file().unlink()
    assert started(desk, [dep(v("0.1.9"), BAD, booted=True), dep("45.20261207", NEXT)]) == ("none", "", "0.1.9")   # from stock Bazzite


def test_going_back_is_no_update_and_the_next_version_after_it_is(desk):
    old, new = dep(v("0.1.8"), GOOD), dep(v("0.1.9"), BAD)
    started(desk, [new | {"booted": True}, old])
    assert started(desk, [old | {"booted": True}, new]) == ("none", "", "0.1.8") and noted(desk)["digest"] == GOOD
    assert started(desk, [dep(v("0.1.10"), NEXT, booted=True), old]) == ("updated", "0.1.8", "0.1.10")            # not 0.1.9: 0.1.10 > 0.1.8
    started(desk, [dep(v("0.1.9"), BAD, booted=True)])
    assert started(desk, [dep(v("0.1.10"), NEXT, booted=True), new]) == ("updated", "0.1.9", "0.1.10")            # as numbers, not as text


def test_a_start_chosen_once_in_the_boot_menu_is_neither_told_nor_noted(desk):
    old, new = dep(v("0.1.8"), GOOD), dep(v("0.1.9"), BAD)
    started(desk, [new | {"booted": True}, old])
    assert started(desk, [new, old | {"booted": True}])[0] == "none" and noted(desk)["digest"] == BAD
    assert started(desk, [new | {"booted": True}, old])[0] == "none"                      # and back to the usual one: no update either


def test_developer_builds_and_changes_of_the_same_version_are_not_told(desk):
    started(desk, [dep(v("0.1.9"), GOOD, booted=True)])
    assert started(desk, [dep(v("0.1.9", base="20261214"), BAD, booted=True), dep(v("0.1.9"), GOOD)])[0] == "none"
    assert noted(desk)["digest"] == BAD
    assert started(desk, [dep(v("0.1.9", base="20261214"), BAD, booted=True, checksum="d" * 64)])[0] == "none"    # a layered package


def test_what_greenboot_did_is_told_before_an_update(desk):
    """The update 0.1.10 failed, and 0.1.9, new here since the last noted start, runs again: one notice, the more important one."""
    pinned = dep(v("0.1.8"), GOOD)
    started(desk, [pinned | {"booted": True}])
    assert started(desk, [dep(v("0.1.9"), BAD, booted=True), dep(v("0.1.10"), NEXT), pinned], journal=BACK) == ("went_back", "0.1.10", "0.1.9")
    assert noted(desk)["digest"] == BAD


@pytest.mark.parametrize("text", ["{not json", "[]", '{"format": "tgos-last-start/0", "digest": "%s", "version": "%s"}' % (GOOD, v("0.1.8")),
                                  '{"format": "tgos-last-start/1", "digest": 7, "version": ["0.1.8"]}'])
def test_a_damaged_note_of_the_last_start_tells_nothing_and_is_written_new(desk, text):
    desk.last_file().parent.mkdir(parents=True)
    desk.last_file().write_text(text)
    assert started(desk, [dep(v("0.1.9"), BAD, booted=True), dep(v("0.1.8"), GOOD)])[0] == "none"
    assert noted(desk)["digest"] == BAD


def test_a_last_start_that_cannot_be_noted_is_not_told_at_every_start(desk, monkeypatch):
    """/var is full: the file can be read and not written. The update is told once, at the first start that can note it."""
    deps = [dep(v("0.1.9"), BAD, booted=True), dep(v("0.1.8"), GOOD)]
    started(desk, [dep(v("0.1.8"), GOOD, booted=True)])
    write = desk.write_json

    def full(path, doc):
        if path == desk.last_file():
            raise OSError(28, "No space left on device")
        write(path, doc)
    monkeypatch.setattr(desk, "write_json", full)
    assert started(desk, deps)[0] == "none" and started(desk, deps)[0] == "none" and noted(desk)["digest"] == GOOD
    assert any(p == 4 and "could not be written" in msg for p, msg in desk.logged)
    monkeypatch.setattr(desk, "write_json", write)
    assert started(desk, deps)[0] == "updated" and started(desk, deps)[0] == "none"


def test_a_version_that_is_no_longer_on_the_pc_is_not_named_as_the_one_before(desk):
    """0.1.9 noted itself; the person went back to 0.1.8, which has no such program, and 0.1.10 came (review UP-4)."""
    started(desk, [dep(v("0.1.9"), BAD, booted=True), dep(v("0.1.8"), GOOD)])
    assert started(desk, [dep(v("0.1.10"), NEXT, booted=True), dep(v("0.1.8"), GOOD)]) == ("updated", "0.1.8", "0.1.10")
    desk.last_file().write_text(json.dumps({"format": desk.LAST_FORMAT, "digest": BAD, "version": v("0.1.9")}))
    assert started(desk, [dep(v("0.2.0"), NEXT, booted=True), dep("45.20261207", GOOD)])[0] == "none"      # stock Bazzite ran in between


def test_the_note_of_an_update_is_what_the_notice_reads(desk):
    from tgos.dashboard import notice
    started(desk, [dep(v("0.1.9"), BAD, booted=True), dep(v("0.1.8"), GOOD)])
    n = notice.update_notice_for(told(desk))
    assert n.title == "TGOS was updated to 0.1.9" and n.body.startswith("This PC ran 0.1.8 before. ") and n.page == "updates"


# --- the end of the count of starts (KI-10, D-112, E-224) -----------------------------------------------------------------------------------
# `arm` started greenboot's count of starts at the shutdown that wrote the update into the boot menu. The update never passed greenboot's
# check, and at the end of the count GRUB started entry 1 and set boot_counter=-1. greenboot saw another deployment than its trigger's
# ("GRUB kernel fallback detected"), made the running version the default one, and its check passed; green.d runs `record` before greenboot
# clears the count.
def test_a_version_that_did_not_finish_starting_goes_on_the_list(desk):
    pc = on(desk, PC([dep("45.20261214-tgos.0.1.8", GOOD, booted=True), dep("45.20261215-tgos.0.1.9", BAD)], journal=GRUB))
    pc.grubenv = {"boot_success": "0", "boot_counter": "-1", "tgos_counted": BAD}
    assert desk.main(["x", "record"]) == 0 and listed(desk) == [BAD]
    entry = desk.load()[0]
    assert entry["why"] == "count" and entry["came_back_to"] == "45.20261214-tgos.0.1.8" and "GRUB kernel fallback detected" in entry["greenboot"]
    assert (told(desk)["kind"], told(desk)["left"], told(desk)["now"]) == ("count_ended", "0.1.9", "0.1.8")
    assert any("did not finish starting on this PC" in m and prio == 4 for prio, m in desk.logged)
    assert not any("not noted on the list" in m for _, m in desk.logged)
    assert ["grub2-editenv", "/boot/grub2/grubenv", "list"] in pc.calls


@pytest.mark.parametrize("grubenv", [{"boot_success": "1"}, {"boot_success": "0", "boot_counter": "2"}, {"boot_counter": "0"},
                                     {"boot_counter": "-1 "}, {}])
def test_grubs_choice_while_the_count_has_not_ended_stays_off_the_list(desk, grubenv):
    """A choice of the previous version in the boot menu, or a kernel GRUB could not load, while starts are still counted: D-036 as before.
    tgos_counted names the update, so that only the count decides."""
    pc = on(desk, PC([dep("0.1.8", GOOD, booted=True), dep("0.1.9", BAD)], journal=GRUB))
    pc.grubenv = grubenv | {"tgos_counted": BAD}
    assert desk.main(["x", "record"]) == 0 and listed(desk) == []
    assert told(desk)["kind"] == "not_started"


def test_an_unreadable_grub_environment_counts_as_no_ended_count(desk):
    pc = on(desk, PC([dep("0.1.8", GOOD, booted=True), dep("0.1.9", BAD)], journal=GRUB))
    pc.grubenv = None
    assert desk.main(["x", "record"]) == 0 and listed(desk) == [] and told(desk)["kind"] == "not_started"
    assert any(prio == 4 and "whether the count of starts ended is not known" in m for prio, m in desk.logged)


@pytest.mark.parametrize("journal", [NORMAL, BACK])
def test_grubs_minus_one_counts_only_after_grubs_choice(desk, journal):
    """boot_counter=-1 without greenboot's GRUB line: nothing new (greenboot's own way back, or a start without a trigger). After
    greenboot's own way back only tgos_counted is read (review R-1 of E-273), never the count."""
    pc = on(desk, PC([dep("0.1.8", GOOD, booted=True), dep("0.1.9", BAD)], journal=journal))
    pc.grubenv = {"boot_counter": "-1"}
    desk.main(["x", "record"])
    assert told(desk)["kind"] == ("went_back" if journal == BACK else "none")
    assert "why" not in (desk.load() or [{}])[0]


def test_an_ended_count_that_cannot_be_saved_is_told_without_the_list(desk, monkeypatch):
    pc = on(desk, PC([dep("0.1.8", GOOD, booted=True), dep("0.1.9", BAD)], journal=GRUB))
    pc.grubenv = {"boot_counter": "-1", "tgos_counted": BAD}

    def full(entries):
        raise OSError(28, "No space left on device")
    monkeypatch.setattr(desk, "save", full)
    assert desk.main(["x", "record"]) == 1 and listed(desk) == []
    assert (told(desk)["kind"], told(desk)["left"]) == ("count_ended_unlisted", "0.1.9")


def test_an_ended_count_of_the_same_image_lists_nothing(desk):
    pc = on(desk, PC([dep("0.1.8", GOOD, booted=True), dep("0.1.8", GOOD, checksum="other")], journal=GRUB))
    pc.grubenv = {"boot_counter": "-1", "tgos_counted": GOOD}
    desk.main(["x", "record"])
    assert listed(desk) == [] and (told(desk)["kind"], told(desk)["left"]) == ("not_started", "")


# --- the running version becomes the first entry where greenboot's own way back does not make it that (KI-192, D-158) -----------------
OLD = "sha256:" + "0" * 64
VLC, FIRST = "c" * 64, ["ostree", "admin", "set-default"]


def grub_says(expected, booted=GOOD, after="Rollback to previous deployment completed successfully"):
    """greenboot 0.16.6's lines (src/main.rs, detect_grub_fallback and BootState::GrubFallback), with its ids: an image's digest, or
    rpm-ostree's checksum."""
    return (f"WARN  greenboot            > GRUB kernel fallback detected: expected deployment {expected}, booted {booted}\n"
            "INFO  greenboot            > GRUB kernel fallback detected - new deployment failed to boot\n"
            "INFO  greenboot            > Making GRUB fallback permanent by rolling back to the currently booted deployment\n"
            f"INFO  greenboot            > {after}")


REFUSED = "Failed to make GRUB fallback permanent: Rollback with 'bootc' failed with status: exit status: 1"


def test_after_bootcs_refusal_the_version_that_works_is_made_the_first_entry(desk):
    """An update with the first extra package on a PC that ran TGOS's image as it is: bootc does not go back from a version with local
    changes. greenboot sets no trigger for it either; `arm` does, with the checksum (KI-186, D-162)."""
    pc = on(desk, PC([dep(v("0.1.9"), BAD, checksum=VLC) | {"requested-packages": ["vlc"]}, dep(v("0.1.8"), GOOD, booted=True)],
                     journal=grub_says(VLC, after=REFUSED)))
    pc.grubenv = {"boot_success": "0", "boot_counter": "-1", "tgos_counted": VLC}
    assert desk.main(["x", "record"]) == 0
    assert [c for c in pc.calls if c[:3] == FIRST] == [[*FIRST, "1"]]
    assert [d["checksum"] for d in pc.deps] == [GOOD[7:], VLC] and pc.deps[0]["booted"]
    assert listed(desk) == [BAD] and (told(desk)["kind"], told(desk)["left"], told(desk)["now"]) == ("count_ended", "0.1.9", "0.1.8")
    assert any(prio == 5 and "is the boot menu's first entry now" in m for prio, m in desk.logged)


@pytest.mark.parametrize("expected", [BAD, "e" * 64])
def test_with_three_entries_the_one_that_did_not_start_is_listed_and_not_the_oldest(desk, expected):
    """rpm-ostree puts the entry AFTER the running one first: 0.1.7, pinned, starts next, then come 0.1.9, which failed, and 0.1.8, which runs."""
    pc = on(desk, PC([dep(v("0.1.7"), OLD) | {"pinned": True}, dep(v("0.1.9"), BAD, checksum="e" * 64), dep(v("0.1.8"), GOOD, booted=True)],
                     journal=grub_says(expected, "f" * 64)))
    pc.grubenv = {"boot_counter": "-1", "tgos_counted": expected}
    assert desk.main(["x", "record"]) == 0
    assert [d["version"] for d in pc.deps] == [v("0.1.8"), v("0.1.7"), v("0.1.9")]
    assert listed(desk) == [BAD] and (told(desk)["kind"], told(desk)["left"], told(desk)["now"]) == ("count_ended", "0.1.9", "0.1.8")


def test_a_package_that_does_not_start_lists_nothing_and_is_undone(desk):
    """The same image with and without the package: the image must stay allowed, and 0.1.7 is not blamed."""
    pc = on(desk, PC([dep(v("0.1.7"), OLD) | {"pinned": True}, dep(v("0.1.8"), GOOD, checksum=VLC), dep(v("0.1.8"), GOOD, booted=True)],
                     journal=grub_says(VLC)))
    pc.grubenv = {"boot_counter": "-1", "tgos_counted": VLC}
    assert desk.main(["x", "record"]) == 0 and pc.deps[0]["booted"]
    assert listed(desk) == [] and (told(desk)["kind"], told(desk)["left"]) == ("count_ended_unlisted", "")
    assert any(prio == 4 and "another entry of the same image" in m and "with other local changes did not finish" in m for prio, m in desk.logged)


def test_a_version_is_not_listed_while_another_entry_has_its_image(desk):
    """Second review, 3a: 0.1.8 with a kernel parameter did not start four times, and 0.1.7 was chosen: 0.1.8 without it may work."""
    deps = [dep(v("0.1.8"), GOOD, checksum=VLC), dep(v("0.1.8"), GOOD), dep(v("0.1.7"), OLD, booted=True)]
    pc = on(desk, PC(deps, journal=grub_says(VLC)))
    pc.grubenv = {"boot_counter": "-1", "tgos_counted": VLC}
    assert desk.main(["x", "record"]) == 0 and listed(desk) == [] and told(desk)["kind"] == "count_ended_unlisted"
    # A copy that an update has loaded again is no such entry: it would fail again.
    deps = [dep(v("0.1.8"), GOOD, staged=True, checksum="d" * 64), dep(v("0.1.8"), GOOD, checksum=VLC), dep(v("0.1.7"), OLD, booted=True)]
    pc = on(desk, PC(deps, journal=grub_says(VLC)))
    pc.grubenv = {"boot_counter": "-1", "tgos_counted": VLC}
    assert desk.main(["x", "record"]) == 0 and listed(desk) == [GOOD]


def test_a_version_without_an_image_is_not_listed_and_said_so(desk):
    pc = on(desk, PC([dep(v("0.1.8"), GOOD, booted=True), dep(v("0.1.9"), "", checksum=VLC), dep("x", "", checksum="d" * 64)], journal=grub_says(VLC)))
    pc.grubenv = {"boot_counter": "-1", "tgos_counted": VLC}
    assert desk.main(["x", "record"]) == 0 and listed(desk) == [] and (told(desk)["kind"], told(desk)["left"]) == ("count_ended_unlisted", "")
    assert any("it has no image that updates could skip" in m for _, m in desk.logged)
    pc.grubenv = {"boot_counter": "-1", "tgos_counted": "running:" + VLC}
    assert desk.main(["x", "record"]) == 0 and (told(desk)["kind"], told(desk)["left"]) == ("start_count_ended", "")
    pc.grubenv = {}
    desk.logged.clear()
    assert desk.main(["x", "record"]) == 0 and (told(desk)["kind"], told(desk)["left"]) == ("not_started", "")
    assert not any("Nothing is put on the list" in m for _, m in desk.logged)


def test_an_update_loaded_while_ostree_waited_moves_the_places_and_the_order_is_set_again(desk):
    """Second review, 1: between reading the list and ostree's own look at it, an update is loaded, and place 1 is another version."""
    pc = on(desk, PC([dep(v("0.1.9"), BAD), dep(v("0.1.8"), GOOD, booted=True)], journal=grub_says(BAD)))
    real, late = pc.run, [True]

    def run(cmd, timeout=30):
        if cmd[:3] == FIRST:
            assert timeout == 120                           # ostree waits for its lock while an update works
            if late.pop() if late else False:
                pc.update(NEXT, v("0.1.10"))
        return real(cmd, timeout)
    desk.run = run
    assert desk.main(["x", "record"]) == 0 and pc.deps[0]["booted"] and [c for c in pc.calls if c[:3] == FIRST] == [[*FIRST, "1"], [*FIRST, "1"]]


@pytest.mark.parametrize("exc", [OSError(2, "ostree"), ValueError("no JSON"), KeyError("deployments")])
def test_an_error_while_the_order_is_set_changes_nothing_else(desk, monkeypatch, exc):
    pc = on(desk, PC([dep(v("0.1.9"), BAD), dep(v("0.1.8"), GOOD, booted=True)], journal=grub_says(BAD)))
    pc.grubenv = {"boot_counter": "-1", "tgos_counted": BAD}
    real = desk.loaded

    def loaded(deps):
        raise exc
    monkeypatch.setattr(desk, "loaded", loaded)
    assert desk.main(["x", "record"]) == 0 and listed(desk) == [BAD] and real
    assert any(prio == 4 and "could not be made the boot menu's first entry" in m for prio, m in desk.logged)


def test_the_order_is_left_alone_without_greenboots_line_or_with_a_version_loaded(desk):
    """A version chosen in the boot menu runs once only. And with a version loaded, set-default would drop that."""
    pc = on(desk, PC([dep("0.1.9", BAD), dep("0.1.8", GOOD, booted=True)], journal=NORMAL))
    desk.main(["x", "record"])
    assert not [c for c in pc.calls if c[:3] == FIRST] and told(desk)["kind"] == "none"
    pc = on(desk, PC([dep("0.1.10", NEXT, staged=True), dep("0.1.9", BAD), dep("0.1.8", GOOD, booted=True)], journal=grub_says(BAD)))
    desk.main(["x", "record"])
    assert not [c for c in pc.calls if c[:3] == FIRST] and (told(desk)["kind"], told(desk)["left"]) == ("not_started", "0.1.9")
    pc = on(desk, PC([dep("0.1.8", GOOD, booted=True), dep("0.1.9", BAD)], journal=grub_says(BAD)))      # greenboot's step worked
    desk.main(["x", "record"])
    assert not [c for c in pc.calls if c[:3] == FIRST]


@pytest.mark.parametrize("how", ["fails", "does nothing"])
def test_an_order_that_cannot_be_changed_is_said_and_the_rest_goes_on(desk, how):
    pc = on(desk, PC([dep(v("0.1.9"), BAD, checksum=VLC), dep(v("0.1.8"), GOOD, booted=True)], journal=grub_says(VLC, after=REFUSED)))
    pc.grubenv = {"boot_counter": "-1", "tgos_counted": VLC}
    real = pc.run

    def run(cmd, timeout=120):
        if cmd[:3] == FIRST:
            if how == "fails":
                raise subprocess.CalledProcessError(1, cmd, "", "error: no")
            return ""
        return real(cmd, timeout)
    desk.run = run
    assert desk.main(["x", "record"]) == 0 and listed(desk) == [BAD] and told(desk)["kind"] == "count_ended"
    assert any(prio == 4 and "first entry" in m and ("(error: no)" if how == "fails" else "the next start runs 45.20261207-tgos.0.1.9") in m
               for prio, m in desk.logged)


def test_a_version_that_greenboots_line_names_and_that_is_gone_is_not_guessed(desk):
    for deps in ([], [dep("0.1.7", OLD)], [dep("0.1.9", BAD, staged=True)]):
        on(desk, PC([d for d in deps if d["staged"]] + [dep("0.1.8", GOOD, booted=True)] + [d for d in deps if not d["staged"]], journal=grub_says(BAD)))
        assert desk.main(["x", "record"]) == 0 and listed(desk) == [] and (told(desk)["kind"], told(desk)["left"]) == ("not_started", "")
    on(desk, PC([dep("0.1.8", GOOD, booted=True), dep("0.1.9", BAD)], journal=grub_says(GOOD)))           # the running one: greenboot never says so
    assert desk.main(["x", "record"]) == 0 and told(desk)["left"] == ""


@pytest.mark.parametrize("grubenv", [{"boot_counter": "-1"}, {"boot_counter": "-1", "tgos_counted": NEXT},
                                     {"boot_counter": "-1", "tgos_counted": ""}])
def test_an_end_of_a_count_for_another_version_is_not_this_ones(desk, grubenv):
    """Review of E-224, F5: a -1 stays in GRUB's environment until a check passes. It counts only when tgos_counted names the version left:
    otherwise a later update that never started would be listed as one that did not finish starting."""
    pc = on(desk, PC([dep("0.1.8", GOOD, booted=True), dep("0.1.9", BAD)], journal=GRUB))
    pc.grubenv = grubenv
    desk.main(["x", "record"])
    assert listed(desk) == [] and told(desk)["kind"] == "not_started"


def test_on_the_rpm_ostree_path_the_count_names_the_checksum(desk):
    # greenboot names deployments there by rpm-ostree's checksum, and `arm` copies greenboot's id.
    pc = on(desk, PC([dep("0.1.8", GOOD, booted=True), dep("0.1.9", BAD, checksum="e" * 64)], journal=GRUB))
    pc.grubenv = {"boot_counter": "-1", "tgos_counted": "e" * 64}
    desk.main(["x", "record"])
    assert listed(desk) == [BAD] and told(desk)["kind"] == "count_ended"


def test_a_version_that_did_not_finish_starting_is_kept_out_and_named_so(fu, capsys):
    fu.STATE.parent.mkdir(parents=True)
    fu.STATE.write_text(json.dumps({"format": fu.FORMAT, "entries": [
        {"digest": BAD, "version": "45.20261215-tgos.0.1.9", "failed_at": "2026-12-15T09:00:00Z", "why": "count"}]}))
    pc = on(fu, PC([dep("0.1.8", GOOD, booted=True), dep("0.1.7", NEXT)]))
    daily_update(fu, pc, BAD, "0.1.9")
    assert pc.next_start() == GOOD
    assert any("which did not finish starting on this PC on 2026-12-15T09:00:00Z, so that GRUB started the previous version" in m
               for _, m in fu.logged)
    pc.shows = TIMER_ON
    fu.SOURCE = REPO / "data/update-source.json"
    fu.main(["x", "status"])
    assert f"  - 0.1.9 ({BAD[7:19]}), didn't finish starting here on 2026-12-15" in capsys.readouterr().out.splitlines()


def test_a_version_that_did_not_finish_starting_comes_off_the_list_when_it_starts_healthy(fu):
    fu.STATE.parent.mkdir(parents=True)
    fu.STATE.write_text(json.dumps({"format": fu.FORMAT, "entries": [{"digest": BAD, "version": "0.1.9", "why": "count"}]}))
    on(fu, PC([dep("0.1.9", BAD, booted=True), dep("0.1.8", GOOD)]))
    assert fu.main(["x", "record"]) == 0 and listed(fu) == []


# --- the end of the count of the running version's next starts (KI-151, D-135, E-273) ----------------------------------------------------
# `arm-next` started greenboot's count for the version that ran at a shutdown with nothing loaded (tgos_counted=running:<greenboot's id>).
# Its starts stopped before greenboot's check (a Protected Gaming Mode start that cannot check its files, KI-151), GRUB started entry 1
# at the end of the count, and greenboot's fallback step made the running version the default. That version is told, not listed.
def test_a_version_whose_next_starts_stopped_is_told_and_not_listed(desk):
    pc = on(desk, PC([dep("45.20261214-tgos.0.1.8", GOOD, booted=True), dep("45.20261215-tgos.0.1.9", BAD)], journal=GRUB))
    pc.grubenv = {"boot_success": "0", "boot_counter": "-1", "tgos_counted": "running:" + BAD}
    assert desk.main(["x", "record"]) == 0 and listed(desk) == []
    assert (told(desk)["kind"], told(desk)["left"], told(desk)["now"]) == ("start_count_ended", "0.1.9", "0.1.8")
    assert any(prio == 4 and "did not finish starting, several times in a row" in m and "KI-151" in m and "not put on the list" in m
               for prio, m in desk.logged)
    assert not any("not noted on the list" in m for _, m in desk.logged)


def test_on_the_rpm_ostree_path_the_count_of_next_starts_names_the_checksum(desk):
    pc = on(desk, PC([dep("0.1.8", GOOD, booted=True), dep("0.1.9", BAD, checksum="e" * 64)], journal=GRUB))
    pc.grubenv = {"boot_counter": "-1", "tgos_counted": "running:" + "e" * 64}
    desk.main(["x", "record"])
    assert listed(desk) == [] and told(desk)["kind"] == "start_count_ended"


@pytest.mark.parametrize("grubenv", [{"boot_counter": "2", "tgos_counted": "running:" + BAD},
                                     {"boot_counter": "-1", "tgos_counted": "running:" + NEXT},
                                     {"boot_counter": "-1", "tgos_counted": "running:"},
                                     {"boot_counter": "-1", "tgos_counted": "running" + BAD},
                                     {"boot_counter": "-1", "tgos_counted": "running:running:" + BAD}])
def test_another_count_or_one_that_has_not_ended_is_grubs_choice_as_before(desk, grubenv):
    pc = on(desk, PC([dep("0.1.8", GOOD, booted=True), dep("0.1.9", BAD)], journal=GRUB))
    pc.grubenv = grubenv
    desk.main(["x", "record"])
    assert listed(desk) == [] and told(desk)["kind"] == "not_started"


def test_the_end_of_a_count_of_next_starts_without_greenboots_grub_line_is_not_read(desk):
    pc = on(desk, PC([dep("0.1.8", GOOD, booted=True), dep("0.1.9", BAD)]))
    pc.grubenv = {"boot_counter": "-1", "tgos_counted": "running:" + BAD}
    desk.main(["x", "record"])
    assert told(desk)["kind"] == "none" and listed(desk) == []


def test_the_count_of_next_starts_ending_is_what_the_notice_reads(desk):
    from tgos.dashboard import notice
    pc = on(desk, PC([dep("45.20261214-tgos.0.1.8", GOOD, booted=True), dep("45.20261215-tgos.0.1.9", BAD)], journal=GRUB))
    pc.grubenv = {"boot_counter": "-1", "tgos_counted": "running:" + BAD}
    desk.main(["x", "record"])
    shown = notice.update_notice_for(told(desk))
    assert shown.title == "TGOS started the previous version" and shown.body.startswith("Version 0.1.9 didn't finish starting")


# Review R-1 of E-273: with arm-next's trigger set, greenboot's own way back after failed checks at the end of the count (the trigger is
# set: "Boot counter exhausted and next-deployment-id is set") also ends the count of a version that passed the check on this PC before.
# greenboot removes boot_counter and its trigger then, not tgos_counted. That version is told, not listed, as for a count without a check.
@pytest.mark.parametrize("checksum_path", [False, True])
def test_greenboots_way_back_at_the_end_of_a_count_of_next_starts_is_told_and_not_listed(desk, checksum_path):
    left = dep("45.20261215-tgos.0.1.9", BAD, checksum="e" * 64)
    pc = on(desk, PC([dep("45.20261214-tgos.0.1.8", GOOD, booted=True), left], journal=BACK))
    pc.grubenv = {"boot_success": "0", "tgos_counted": "running:" + ("e" * 64 if checksum_path else BAD)}
    assert desk.main(["x", "record"]) == 0 and listed(desk) == [] and not desk.STATE.exists()
    assert (told(desk)["kind"], told(desk)["left"], told(desk)["now"]) == ("start_count_ended", "0.1.9", "0.1.8")
    assert any(prio == 4 and "failed greenboot's start-up check in each of the counted starts" in m and "not put on the list" in m
               and "D-135" in m for prio, m in desk.logged)
    assert not any("did not finish starting" in m or "failed its start-up health check" in m for _, m in desk.logged)


@pytest.mark.parametrize("grubenv", [{"boot_success": "0"}, {"tgos_counted": BAD}, {"tgos_counted": "running:" + GOOD},
                                     {"tgos_counted": "running:" + NEXT}, {"tgos_counted": "running:"}, {"tgos_counted": "running" + BAD},
                                     None])
def test_greenboots_way_back_from_anything_but_a_count_of_next_starts_lists_the_version_as_before(desk, grubenv):
    """No name, `arm`'s name (an update), arm-next's name of another version (the running one, or one that is gone), or an environment
    that cannot be read: greenboot's way back after failed checks lists the version (D-036)."""
    pc = on(desk, PC([dep("0.1.8", GOOD, booted=True), dep("0.1.9", BAD)], journal=BACK))
    pc.grubenv = grubenv
    assert desk.main(["x", "record"]) == 0 and listed(desk) == [BAD] and told(desk)["kind"] == "went_back"
    assert (grubenv is None) == any("whether greenboot's way back ended a count of next starts is not known" in m for _, m in desk.logged)


def test_greenboots_way_back_from_the_same_image_says_so(desk):
    pc = on(desk, PC([dep("0.1.8", GOOD, booted=True), dep("0.1.8", GOOD, checksum="other")], journal=BACK))
    pc.grubenv = {"tgos_counted": "running:" + GOOD}
    desk.main(["x", "record"])
    assert listed(desk) == [] and told(desk)["kind"] == "went_back_unlisted"


# --- what updates do on this PC: ujust tgos-updates status (E-223, D-111) -----------------------------------------------------------------------------------------------------
# Read only: `ujust tgos-updates` without a word follows the tested versions, which changes a held PC or one on the developer builds.
# uupd.timer and uupd.service as Universal Blue ships them (evidence/fixes/updates-status/sources/): a timer at 04:00, a oneshot service.
TIMER_ON = {"uupd.timer": {"LoadState": "loaded", "UnitFileState": "enabled", "ActiveState": "active",
                           "NextElapseUSecRealtime": "Wed 2026-12-16 04:00:00 CST"},
            "uupd.service": {"LoadState": "loaded", "ActiveState": "inactive", "SubState": "dead", "Result": "success",
                             "ExecMainExitTimestamp": "Tue 2026-12-15 04:03:12 CST"}}
CHANGE = ("To change it: `ujust tgos-updates back`, `hold`, `dev`, `nvidia` or `desktop`, as section 6 of TGOS's guide \"Installing, updating "
          "and recovering TGOS\" says; `ujust tgos-updates` alone follows the tested versions again.")
NOT_OURS = ", which isn't an address that TGOS publishes to; `ujust tgos-updates` brings the PC back to the tested versions"
UNSIGNED = " WITHOUT a check of TGOS's signature (`ujust tgos-updates` sets the signed address again)"


def ref(at, transport="ostree-image-signed:docker://"):
    return transport + "ghcr.io/mattgrass2001-bit/" + at


def looked(fu, capsys, deps, shows=TIMER_ON, rc=0, pc=None):
    pc = on(fu, pc or PC(deps))
    pc.shows = shows
    fu.SOURCE = REPO / "data/update-source.json"
    assert fu.main(["x", "status"]) == rc
    out = capsys.readouterr().out
    assert not fu.BEFORE.exists()                                                          # nothing is written
    for c in pc.calls:                                                                     # and nothing but questions are asked
        assert c[:3] == ["rpm-ostree", "status", "--json"] or c[:2] in (["systemctl", "show"], ["systemctl", "is-active"]), c
    return out.splitlines()


def test_status_says_what_updates_do_and_changes_nothing(fu, capsys):
    lines = looked(fu, capsys, [dep("45.20261214-tgos.0.1.8", GOOD, booted=True), dep("45.20261207-tgos.0.1.7", BAD)])
    assert not fu.STATE.exists()
    assert lines == ["What updates do on this PC. Nothing is changed.",
                     "Running: TGOS 0.1.8",
                     "Updates follow: the tested versions of the desktop image.",
                     "Nothing is loaded for the next start.",
                     "Versions that updates skip: none.",
                     "Daily update: on, next run Wed 2026-12-16 04:00:00 CST; last run ended Tue 2026-12-15 04:03:12 CST, without an error.",
                     CHANGE]


@pytest.mark.parametrize("at, says", [
    (ref("tgos:stable"), "the tested versions of the desktop image"),
    (ref("tgos-nvidia:stable"), "the tested versions of the NVIDIA image"),
    (ref("tgos:0.1.8"), "nothing newer: held on version 0.1.8 of the desktop image (`ujust tgos-updates` ends that)"),
    (ref("tgos-nvidia:0.1.8"), "nothing newer: held on version 0.1.8 of the NVIDIA image (`ujust tgos-updates` ends that)"),
    (ref("tgos-dev:latest"), "the developer builds of the desktop image, made before any test has run on them (`ujust tgos-updates dev`)"),
    (ref("tgos-nvidia-dev:latest"), "the developer builds of the NVIDIA image, made before any test has run on them (`ujust tgos-updates dev`)"),
    # a digest names one build, with or without a tag (review L1): nothing newer comes
    (ref("tgos-dev@" + GOOD), f"nothing newer: held on one developer build of the desktop image, {GOOD[7:19]} (`ujust tgos-updates dev` ends that)"),
    (ref("tgos-dev:latest@" + GOOD), f"nothing newer: held on one developer build of the desktop image, {GOOD[7:19]} (`ujust tgos-updates dev` ends that)"),
    (ref("tgos@" + GOOD), f"nothing newer: held on one build of the desktop image, {GOOD[7:19]} (`ujust tgos-updates` ends that)"),
    (ref("tgos:stable@" + GOOD), f"nothing newer: held on one build of the desktop image, {GOOD[7:19]} (`ujust tgos-updates` ends that)"),
    (ref("tgos-nvidia-dev@" + GOOD), f"nothing newer: held on one developer build of the NVIDIA image, {GOOD[7:19]} (`ujust tgos-updates dev` ends that)"),
    # an address without the signature check (review L1): rpm-ostree's own transports
    (ref("tgos:stable", "ostree-unverified-registry:"), "the tested versions of the desktop image" + UNSIGNED),
    (ref("tgos:stable", "ostree-unverified-image:docker://"), "the tested versions of the desktop image" + UNSIGNED),
    (ref("tgos-dev:latest", "ostree-unverified-registry:"),
     "the developer builds of the desktop image, made before any test has run on them (`ujust tgos-updates dev`)" + UNSIGNED),
    (ref("tgos:0.1.8", "ostree-unverified-registry:"), "nothing newer: held on version 0.1.8 of the desktop image (`ujust tgos-updates` ends that)" + UNSIGNED),
    (ref("tgos@" + GOOD, "ostree-unverified-registry:"), f"nothing newer: held on one build of the desktop image, {GOOD[7:19]} (`ujust tgos-updates` ends that)" + UNSIGNED),
    # addresses that the recipe never writes
    (ref("tgos:latest"), "ghcr.io/mattgrass2001-bit/tgos:latest" + NOT_OURS),
    (ref("tgos:0.1.8-rc1"), "ghcr.io/mattgrass2001-bit/tgos:0.1.8-rc1" + NOT_OURS),
    (ref("tgos-dev:0.1.8"), "ghcr.io/mattgrass2001-bit/tgos-dev:0.1.8" + NOT_OURS),
    (ref("tgos-dev"), "ghcr.io/mattgrass2001-bit/tgos-dev" + NOT_OURS),
    (ref("tgos-dev:stable"), "ghcr.io/mattgrass2001-bit/tgos-dev:stable" + NOT_OURS),
    (ref("tgos:dev"), "ghcr.io/mattgrass2001-bit/tgos:dev" + NOT_OURS),
    (ref("tgos-extra:stable"), "ghcr.io/mattgrass2001-bit/tgos-extra:stable" + NOT_OURS),
    (ref("tgos-nvidia-open:stable"), "ghcr.io/mattgrass2001-bit/tgos-nvidia-open:stable" + NOT_OURS),   # Bazzite's name; never published
    (ref("tgos@sha256:abc"), "ghcr.io/mattgrass2001-bit/tgos@sha256:abc" + NOT_OURS),
    (ref("tgos:stable@sha256:" + "a" * 63), "ghcr.io/mattgrass2001-bit/tgos:stable@sha256:" + "a" * 63 + NOT_OURS),
])
def test_status_names_the_address_in_words(fu, capsys, at, says):
    lines = looked(fu, capsys, [dep("45.20261214-tgos.0.1.8", GOOD, booted=True) | {"container-image-reference": at}])
    assert lines[2] == f"Updates follow: {says}.", lines[2]


def test_status_reads_a_registry_with_a_port(fu, capsys, tmp_path):
    """A registry's port is not a tag: only the address's last part has one (a lab registry, for example)."""
    fu.SOURCE = tmp_path / "update-source.json"
    fu.SOURCE.write_text(json.dumps({"desktop": "localhost:5000/tgos", "nvidia-open": "localhost:5000/tgos-nvidia", "tag": "stable"}))
    for at, says in (("localhost:5000/tgos:stable", "the tested versions of the desktop image"),
                     ("localhost:5000/tgos@" + GOOD, f"nothing newer: held on one build of the desktop image, {GOOD[7:19]} (`ujust tgos-updates` ends that)"),
                     ("localhost:5000/tgos", "localhost:5000/tgos" + NOT_OURS)):
        d = dep("45.20261214-tgos.0.1.8", GOOD, booted=True) | {"container-image-reference": "ostree-image-signed:docker://" + at}
        assert fu.follows(d, json.loads(fu.SOURCE.read_text())) == says


def test_status_of_a_pc_that_runs_no_tgos_image(fu, capsys):
    bazzite = dep("43.20261201", GOOD, booted=True) | {"container-image-reference": "ostree-image-signed:docker://ghcr.io/ublue-os/bazzite:stable"}
    lines = looked(fu, capsys, [bazzite])
    assert lines[1:3] == ["Running: 43.20261201 (not a TGOS version)", "Updates follow: ghcr.io/ublue-os/bazzite:stable" + NOT_OURS + "."]
    lines = looked(fu, capsys, [dep("45.20261214-tgos.0.1.8", GOOD, booted=True) | {"container-image-reference": None}])
    assert lines[2] == "Updates follow: no container image" + NOT_OURS + "."
    lines = looked(fu, capsys, [dep(None, GOOD, booted=True)])
    assert lines[1] == "Running: an unknown version (not a TGOS version)"


def test_status_names_a_loaded_update_and_another_next_start(fu, capsys):
    held = {"container-image-reference": ref("tgos:0.1.9")}
    lines = looked(fu, capsys, [dep("45.20261215-tgos.0.1.9", NEXT, staged=True) | held, dep("45.20261214-tgos.0.1.8", GOOD, booted=True)])
    assert lines[3] == ("Loaded for the next start: TGOS 0.1.9. A restart starts it. Updates then follow: nothing newer: held on version 0.1.9 "
                        "of the desktop image (`ujust tgos-updates` ends that).")
    lines = looked(fu, capsys, [dep("45.20261207-tgos.0.1.7", BAD), dep("45.20261214-tgos.0.1.8", GOOD, booted=True)])
    assert lines[3] == "The next start runs TGOS 0.1.7, not the version that runs now. Updates then follow: the tested versions of the desktop image."


def test_status_tells_developer_builds_apart_by_their_digest(fu, capsys):
    """All developer builds carry one version number (the recipe's own note): which one starts next is told by the deployment, not by its
    number (review M4)."""
    dev = {"container-image-reference": ref("tgos-dev:latest")}
    lines = looked(fu, capsys, [dep("45.20261214-tgos.0.1.9", NEXT) | dev, dep("45.20261214-tgos.0.1.9", GOOD, booted=True) | dev])
    assert lines[1] == f"Running: TGOS 0.1.9 pre-release (build {GOOD[7:19]})"
    assert lines[3] == (f"The next start runs TGOS 0.1.9 pre-release (build {NEXT[7:19]}), not the version that runs now. Updates then follow: the developer "
                        "builds of the desktop image, made before any test has run on them (`ujust tgos-updates dev`).")
    lines = looked(fu, capsys, [dep("45.20261214-tgos.0.1.9", NEXT, staged=True) | dev, dep("45.20261214-tgos.0.1.9", GOOD, booted=True) | dev])
    assert lines[3].startswith(f"Loaded for the next start: TGOS 0.1.9 pre-release (build {NEXT[7:19]}). A restart starts it.")


def test_status_says_when_the_next_start_is_the_same_build(fu, capsys):
    """`hold` moves to the version's own tag: the same image under another address. Other kernel parameters give the same image, too."""
    lines = looked(fu, capsys, [dep("45.20261214-tgos.0.1.8", GOOD, staged=True) | {"container-image-reference": ref("tgos:0.1.8")},
                                dep("45.20261214-tgos.0.1.8", GOOD, booted=True)])
    assert lines[3] == ("Loaded for the next start: the same build as now, with other packages, another address or other kernel parameters. A restart starts it. "
                        "Updates then follow: nothing newer: held on version 0.1.8 of the desktop image (`ujust tgos-updates` ends that).")
    lines = looked(fu, capsys, [dep("45.20261214-tgos.0.1.8", GOOD, checksum="d" * 64), dep("45.20261214-tgos.0.1.8", GOOD, booted=True)])
    assert lines[3] == ("The next start runs the same build as now, with other packages, another address or other kernel parameters. Updates then follow: "
                        "the tested versions of the desktop image.")
    lines = looked(fu, capsys, [dep("45.20261214-tgos.0.1.8", GOOD, booted=True), dep("45.20261214-tgos.0.1.8", GOOD, checksum="d" * 64)])
    assert lines[3] == "Nothing is loaded for the next start."
    no_digest = {"container-image-reference-digest": None}                                 # without digests nothing is "the same build"
    lines = looked(fu, capsys, [dep("45.20261214-tgos.0.1.7", BAD) | no_digest, dep("45.20261214-tgos.0.1.8", GOOD, booted=True) | no_digest])
    assert lines[3].startswith("The next start runs TGOS 0.1.7, not the version that runs now.")


@pytest.mark.parametrize("units, state", [({"uupd.service"}, "activating"), ({"uupd-manual.service"}, "active"),
                                          ({"bootc-fetch-apply-updates.service"}, "deactivating"), ({"uupd.service"}, "reloading"),
                                          ({"uupd.service"}, "refreshing")])
def test_status_says_when_an_update_runs(fu, capsys, units, state):
    pc = PC([dep("45.20261214-tgos.0.1.8", GOOD, booted=True)])
    pc.units, pc.unit_state = units, dict.fromkeys(units, state)
    lines = looked(fu, capsys, None, TIMER_ON | {"uupd.service": TIMER_ON["uupd.service"] | {"ActiveState": state, "SubState": "start"}}, pc=pc)
    assert lines[4] == "An update is running right now."
    assert lines[6] == "Daily update: on, next run Wed 2026-12-16 04:00:00 CST; it runs now."


def test_status_says_when_rpm_ostree_works_for_an_update(fu, capsys):
    pc = PC([dep("45.20261214-tgos.0.1.8", GOOD, booted=True)])
    pc.busy = True
    assert looked(fu, capsys, None, pc=pc)[4] == "An update is running right now."


def test_status_does_not_guess_when_systemctl_does_not_answer(fu, capsys):
    """`updating()` takes "cannot tell" for "busy", which is right before a change and wrong in a report (review M1)."""
    for fault in (FileNotFoundError("systemctl"), subprocess.TimeoutExpired(["systemctl"], 10)):
        pc = PC([dep("45.20261214-tgos.0.1.8", GOOD, booted=True)])
        def ask(cmd, timeout=10, fault=fault, pc=pc):
            pc.calls.append(cmd)
            raise fault
        on(fu, pc)
        fu.ask = ask
        fu.SOURCE = REPO / "data/update-source.json"
        assert fu.main(["x", "status"]) == 0
        lines = capsys.readouterr().out.splitlines()
        assert "An update is running right now." not in lines
        assert lines[4] == "Whether an update runs right now cannot be told: systemctl does not answer."
        assert lines[6] == "Daily update: its timer (uupd.timer) isn't on this system, or systemd doesn't answer."


@pytest.mark.parametrize("fault, why", [(subprocess.TimeoutExpired(["rpm-ostree"], 30), "took too long to answer"),
                                        (subprocess.CalledProcessError(1, ["rpm-ostree"]), "gave an error"),
                                        (FileNotFoundError("rpm-ostree"), "gave an error"),
                                        (ValueError("Expecting value"), "gave an error")])
def test_status_says_plainly_when_rpm_ostree_does_not_answer(fu, capsys, fault, why):
    """No exception's text for a person (review M2)."""
    def run(cmd, timeout=30):
        raise fault
    fu.run = run
    assert fu.main(["x", "status"]) == 1
    assert capsys.readouterr().out.splitlines() == [
        "What updates do on this PC. Nothing is changed.",
        f"The state of updates can't be read right now: the system's update service (rpm-ostree) {why}. Try again in a minute. If it's the same then, restart the PC. "
        "If that doesn't help either, run `ujust tgos-updates repair` in Terminal.",
        f"The help page: {fu.HELP_PAGE}"]
    assert fu.logged == []


def test_status_lists_the_skipped_versions_and_why(fu, capsys):
    fu.STATE.parent.mkdir(parents=True)
    fu.STATE.write_text(json.dumps({"format": fu.FORMAT, "entries": [
        {"digest": BAD, "version": "45.20261214-tgos.0.1.9", "failed_at": "2026-12-14T10:00:00Z", "came_back_to": "0.1.8"},
        {"digest": NEXT, "version": "45.20261215-tgos.0.1.10", "failed_at": "2026-12-15T09:00:00Z", "by": "user"},
        {"digest": GOOD}, {"digest": "md5:x"}, "not an entry"]}))
    before = fu.STATE.read_text()
    lines = looked(fu, capsys, [dep("45.20261214-tgos.0.1.8", GOOD, booted=True)])
    assert lines[4:9] == ["Versions that updates skip:",
                          f"  - 0.1.9 ({BAD[7:19]}), failed its start-up checks here on 2026-12-14",
                          f"  - 0.1.10 ({NEXT[7:19]}), left with `ujust tgos-updates back` on 2026-12-15",
                          f"  - an unknown version ({GOOD[7:19]}), failed its start-up checks here",
                          "To take the newest version all the same: `sudo bootc upgrade`, then restart."]
    assert lines[9].startswith("Daily update:")
    assert fu.STATE.read_text() == before


def test_the_command_that_takes_a_skipped_version_fits_the_pc(fu):
    """bootc refuses with local rpm-ostree changes, and rpm-ostree refuses an older version without a word more."""
    plain = dep(v("0.1.9"), GOOD, booted=True)
    package, older = plain | {"requested-packages": ["vlc"]}, {"digest": BAD, "version": v("0.1.7"), "by": "older"}
    left, unnamed = {"digest": NEXT, "version": v("0.1.10"), "by": "user"}, {"digest": NEXT}
    source = json.loads((REPO / "data/update-source.json").read_text())
    assert [fu.take_anyway(*x, source) for x in (([], package), ([left], plain), ([left], package), ([unnamed], plain))] == ["", "sudo bootc upgrade", "sudo rpm-ostree upgrade", "sudo bootc upgrade"]


def test_no_command_is_named_that_loads_an_older_version_or_nothing(fu, capsys):
    """The page called the older version that D-304 refuses "the newest" and named the command that loads it: what somebody who holds the PC back would want (review of E-760)."""
    source = json.loads((REPO / "data/update-source.json").read_text())
    pc, held = dep(v("0.1.9"), GOOD, booted=True), dep(v("0.1.9"), GOOD, booted=True) | {"container-image-reference": f"ostree-image-signed:docker://{source['desktop']}:0.1.9"}
    older, left, old = {"digest": BAD, "version": v("0.1.7"), "by": "older", "came_back_to": v("0.1.9")}, {"digest": NEXT, "version": v("0.1.10"), "by": "user"}, {"digest": BAD, "version": v("0.1.8")}
    package = {"requested-packages": ["vlc"]}
    for entries, running in (([older], pc), ([left, older], pc), ([older], pc | package), ([left], held), ([old], pc), ([old], pc | package)):
        assert fu.take_anyway(entries, running, source) == "", (entries, running)
    fu.STATE.parent.mkdir(parents=True)
    fu.STATE.write_text(json.dumps({"format": fu.FORMAT, "entries": [], "offered": [older]}))
    lines = looked(fu, capsys, [pc])
    assert any("older than 0.1.9" in x for x in lines) and not any("To take the newest version" in x for x in lines), lines


def test_status_says_how_to_see_a_list_it_cannot_read(fu, capsys):
    fu.STATE.mkdir(parents=True)                                                           # reading it fails, as for a folder only root may read
    lines = looked(fu, capsys, [dep("45.20261214-tgos.0.1.8", GOOD, booted=True)])
    assert lines[4] == (f"Versions that updates skip: {fu.STATE} cannot be read as this user; `sudo /usr/libexec/tgos/tgos-failed-updates status` "
                        "shows them.")


@pytest.mark.parametrize("text", ["{not json", json.dumps({"format": "tgos-failed-updates/0", "entries": []}), json.dumps(["sha256:" + "b" * 64])])
def test_status_says_when_the_list_is_damaged(fu, capsys, text):
    """A damaged list counts as empty for the daily update; the person is told so instead of reading "none" (review L2)."""
    fu.STATE.parent.mkdir(parents=True)
    fu.STATE.write_text(text)
    lines = looked(fu, capsys, [dep("45.20261214-tgos.0.1.8", GOOD, booted=True)])
    assert lines[4] == f"Versions that updates skip: none, because {fu.STATE} is damaged; while it is, updates skip nothing."
    assert fu.STATE.read_text() == text


ON = TIMER_ON["uupd.timer"]
RAN = TIMER_ON["uupd.service"]


@pytest.mark.parametrize("timer, service, says", [
    # the timer: enabled (on after a restart) and active (on now) are two things; `systemctl disable` without --now changes only the first (review M3)
    ({**ON, "UnitFileState": "disabled", "ActiveState": "inactive"}, RAN,
     "switched off (uupd.timer is disabled); `sudo systemctl enable --now uupd.timer` turns it on again; last run ended Tue "
     "2026-12-15 04:03:12 CST, without an error"),
    ({**ON, "UnitFileState": "disabled"}, RAN,
     "on until the next restart, then off (uupd.timer is disabled), next run Wed 2026-12-16 04:00:00 CST; last run ended"),
    ({**ON, "UnitFileState": "", "ActiveState": "inactive"}, RAN, "switched off (uupd.timer is not enabled);"),
    ({**ON, "ActiveState": "inactive"}, RAN, "on from the next start (it isn't running now); last run ended"),
    ({**ON, "UnitFileState": "enabled-runtime"}, RAN, "on, next run Wed 2026-12-16 04:00:00 CST;"),
    ({**ON, "UnitFileState": "static"}, RAN, "on, next run"),
    ({**ON, "LoadState": "masked", "UnitFileState": "masked", "ActiveState": "inactive"}, RAN,
     "switched off (uupd.timer is masked), so no update comes by itself. To turn it on again, run `sudo systemctl unmask uupd.timer` in Terminal, then restart the PC."),
    ({**ON, "LoadState": "masked", "UnitFileState": "masked-runtime"}, RAN, "switched off (uupd.timer is masked), so no update comes by itself. To turn it on again, run `sudo systemctl unmask uupd.timer` in Terminal, then restart the PC."),
    ({"LoadState": "not-found"}, RAN, "its timer (uupd.timer) isn't on this system, or systemd doesn't answer."),
    ({}, {}, "its timer (uupd.timer) isn't on this system, or systemd doesn't answer."),
    ({**ON, "NextElapseUSecRealtime": ""}, RAN, "on; last run ended Tue 2026-12-15 04:03:12 CST, without an error."),
    # the service itself may be switched off too: then the timer starts nothing
    (ON, {**RAN, "LoadState": "masked"}, "switched off (uupd.service is masked), so no update comes by itself. To turn it on again, run `sudo systemctl unmask uupd.service` in Terminal, then restart the PC."),
    ({**ON, "ActiveState": "failed"}, {**RAN, "LoadState": "masked"}, "switched off (uupd.service is masked), so no update comes by itself. To turn it on again, run `sudo systemctl unmask uupd.service` in Terminal, then restart the PC."),
    # the service: its last run, or that it runs now
    (ON, {**RAN, "ActiveState": "failed", "SubState": "failed", "Result": "exit-code"},
     "on, next run Wed 2026-12-16 04:00:00 CST; last run ended Tue 2026-12-15 04:03:12 CST, with an error."),
    (ON, {**RAN, "Result": ""}, "last run ended Tue 2026-12-15 04:03:12 CST."),
    (ON, {**RAN, "ExecMainExitTimestamp": ""}, "on, next run Wed 2026-12-16 04:00:00 CST; no run since the PC started."),
    (ON, {**RAN, "ActiveState": "activating", "SubState": "auto-restart", "Result": "exit-code"},
     "on, next run Wed 2026-12-16 04:00:00 CST; its last run failed, and it tries again within a minute."),
    (ON, {**RAN, "ActiveState": "activating", "SubState": "start"}, "; it runs now."),
    (ON, {**RAN, "ActiveState": "active", "SubState": "exited"}, "; it runs now."),
    (ON, {**RAN, "ActiveState": "deactivating", "SubState": "stop-sigterm"}, "; it runs now."),
    (ON, {**RAN, "ActiveState": "reloading"}, "; it runs now."),
])
def test_status_says_what_the_daily_update_does(fu, capsys, timer, service, says):
    lines = looked(fu, capsys, [dep("45.20261214-tgos.0.1.8", GOOD, booted=True)], {"uupd.timer": timer, "uupd.service": service})
    daily = next(ln for ln in lines if ln.startswith("Daily update: "))
    assert says in daily, daily


def test_status_without_the_address_file_or_a_running_version(fu, capsys, tmp_path):
    pc = on(fu, PC([dep("45.20261214-tgos.0.1.8", GOOD, booted=True)]))
    pc.shows = TIMER_ON
    fu.SOURCE = tmp_path / "no-such-file.json"
    assert fu.main(["x", "status"]) == 0
    out = capsys.readouterr().out
    assert f"({fu.SOURCE} cannot be read: " in out and "Updates follow: ghcr.io/mattgrass2001-bit/tgos:stable" + NOT_OURS + "." in out
    assert looked(fu, capsys, [dep("45.20261214-tgos.0.1.8", GOOD)], rc=1)[1:] == ["rpm-ostree names no running version.", f"The help page: {fu.HELP_PAGE}"]
    assert looked(fu, capsys, [], rc=1)[1:] == ["rpm-ostree names no running version.", f"The help page: {fu.HELP_PAGE}"]


def test_status_needs_no_root_and_no_password(fu, capsys, monkeypatch):
    monkeypatch.setattr(fu.os, "geteuid", lambda: 1000)
    assert looked(fu, capsys, [dep("45.20261214-tgos.0.1.8", GOOD, booted=True)])[0] == "What updates do on this PC. Nothing is changed."


# --- the same for the dashboard's Updates page: status --json (E-310, D-155) ------------------------------------------------------------------------------------------------------
def page(fu, capsys, deps, rc=0, pc=None, shows=TIMER_ON):
    pc = on(fu, pc or PC(deps))
    pc.shows = shows
    fu.SOURCE = REPO / "data/update-source.json"
    assert fu.main(["x", "status", "--json"]) == rc
    out = capsys.readouterr().out
    assert out.count("\n") == 1 and not fu.BEFORE.exists()
    for c in pc.calls:                                                                     # read only, as `status` is
        assert c[:3] == ["rpm-ostree", "status", "--json"] or c[:2] in (["systemctl", "show"], ["systemctl", "is-active"]), c
    return json.loads(out)


def test_the_page_gets_what_status_says_and_what_back_would_do(fu, capsys, monkeypatch):
    monkeypatch.setattr(fu.os, "geteuid", lambda: 1000)                                    # the dashboard is no root program
    doc = page(fu, capsys, [dep(v("0.1.9"), BAD, booted=True), dep(v("0.1.8"), GOOD, checksum="e" * 64)])
    assert doc == {
        "format": "tgos-updates-status/1", "source_error": "", "error": "", "running": "TGOS 0.1.9",
        "follows": "the tested versions of the desktop image", "loaded": None, "next": None, "updating": False, "not_written": "", "check": "", "lost": "",
        "skipped_list": "read", "skipped": [], "take": "", "daily": "Daily update: on, next run Wed 2026-12-16 04:00:00 CST; last run ended Tue 2026-12-15 04:03:12 CST, without an error.",
        "trouble": "", "back": {"possible": True, "leave": "0.1.9", "keep": "0.1.8", "restart": True, "drop": False, "missing": "", "accounts": "", "again": "", "held": "", "instead": "", "done": False, "failed": False,
                 "digest": BAD, "checksum": "e" * 64 + ".0", "drop_checksum": ""}}
    assert not fu.STATE.exists() and fu.logged == []


def test_back_names_the_extra_packages_that_the_older_version_does_not_have(fu, capsys, monkeypatch):
    """tgos-keep-version (D-157) keeps a version from before `rpm-ostree install`: going back to it leaves the package behind."""
    newer = dep(v("0.1.9"), BAD, booted=True) | {"requested-packages": ["vlc", "htop"]}
    older = dep(v("0.1.8"), GOOD, checksum="e" * 64) | {"requested-packages": ["htop"]}
    assert page(fu, capsys, [newer, older])["back"]["missing"] == "package vlc"
    monkeypatch.setattr(fu, "status", lambda: {"deployments": [newer, older]})
    monkeypatch.setattr(fu, "reply", lambda q: False)
    assert fu.back() == 1
    assert "Not in 0.1.8: package vlc. If you still need any of it, make the change again there" in capsys.readouterr().out
    newer["booted"], older["booted"] = False, True                    # the older one runs: nothing is left behind
    assert page(fu, capsys, [newer, older])["back"]["missing"] == ""
    assert fu.back() == 1
    assert "Not in" not in capsys.readouterr().out


def test_back_names_the_packages_of_a_loaded_copy_too(fu, capsys):
    """Review L2: the loaded copy of the version to leave has the newest changes, and it is dropped."""
    old = dep(v("0.1.8"), GOOD, checksum="e" * 64)
    copy = dep(v("0.1.9"), BAD, staged=True, checksum="d" * 64) | {"requested-packages": ["vlc"]}
    b = page(fu, capsys, [copy, dep(v("0.1.9"), BAD, booted=True), old])["back"]
    assert (b["restart"], b["drop"], b["missing"]) == (True, True, "package vlc")
    b = page(fu, capsys, [copy, old | {"booted": True}, dep(v("0.1.9"), BAD)])["back"]
    assert (b["restart"], b["drop"], b["missing"]) == (False, True, "package vlc")


def test_back_finds_the_third_entry_when_the_first_is_the_running_version_with_a_package(fu, capsys):
    """Review M4: 0.1.9 with an extra package does not start, 0.1.9 without it was chosen in the boot menu (ostree:1), and 0.1.8 is ostree:2."""
    deps = [dep(v("0.1.9"), BAD, checksum="d" * 64), dep(v("0.1.9"), BAD, booted=True), dep(v("0.1.8"), GOOD, checksum="e" * 64) | {"pinned": True}]
    b = page(fu, capsys, deps)["back"]
    assert (b["possible"], b["leave"], b["keep"], b["restart"]) == (True, "0.1.9", "0.1.8", True)
    pc = on(fu, PC(deps))
    assert fu.back_now(BAD, "e" * 64 + ".0") == 0 and pc.deps[0]["checksum"] == "e" * 64 and listed(fu) == [BAD]
    # ... and from ostree:2 the same version is kept, without a restart.
    capsys.readouterr()
    deps = [deps[0], deps[1] | {"booted": False}, deps[2] | {"booted": True}]
    b = page(fu, capsys, deps)["back"]
    assert (b["possible"], b["leave"], b["keep"], b["restart"]) == (True, "0.1.9", "0.1.8", False)


def test_a_listed_version_does_not_hide_an_older_one_that_is_not(fu, capsys):
    """Second review, 2: 0.1.9 was left, 0.1.10 came before the restart, and 0.1.8 is pinned by hand."""
    fu.save([{"digest": BAD, "version": v("0.1.9"), "by": "user"}])
    deps = [dep(v("0.1.10"), NEXT, booted=True), dep(v("0.1.9"), BAD), dep(v("0.1.8"), GOOD, checksum="e" * 64) | {"pinned": True}]
    b = page(fu, capsys, deps)["back"]
    assert (b["possible"], b["leave"], b["keep"]) == (True, "0.1.10", "0.1.8")
    pc = on(fu, PC(deps))
    # Asked by somebody who may not read the list: the question named 0.1.9.
    assert fu.back_now(NEXT, BAD[7:] + ".0") == 1 and pc.deps[0]["booted"] and "is one that updates skip on this PC" in (out := capsys.readouterr().out)
    assert "0.1.8" in out and f"sudo {fu.SELF} back" in out
    assert fu.back_now(NEXT, "e" * 64 + ".0") == 0 and pc.deps[0]["checksum"] == "e" * 64
    capsys.readouterr()
    b = page(fu, capsys, [dep(v("0.1.10"), NEXT), deps[2], dep(v("0.1.9"), BAD, booted=True)])["back"]       # 0.1.9 was started once more
    assert not b["possible"] and "To go back to 0.1.8, start that one from the boot menu" in b["why"]
    assert fu.back() == 1 and "Start version 45.20261207-tgos.0.1.8 (" in capsys.readouterr().out
    b = page(fu, capsys, [dep(v("0.1.10"), NEXT, booted=True), dep(v("0.1.9"), BAD)])["back"]
    assert not b["possible"] and b["why"] == "Updates skip the older version, 0.1.9, on this PC, so there's no good version to go back to."


def test_back_says_how_to_keep_the_running_one_of_two_entries_of_one_version(fu, capsys, monkeypatch):
    on(fu, PC([dep(v("0.1.9"), BAD, checksum="d" * 64), dep(v("0.1.9"), BAD, booted=True)]))
    says = "The next start runs 0.1.9 with other packages or kernel parameters than now. If the one that runs now works, `sudo /usr/libexec/tgos/tgos-failed-updates put-first`"
    assert fu.back() == 1 and says in capsys.readouterr().out
    # ... and beside the question, when there is an older version too (second review, 3b): 0.1.9 without the package may well work.
    monkeypatch.setattr(fu, "reply", lambda q: False)
    deps = [dep(v("0.1.9"), BAD, checksum="d" * 64), dep(v("0.1.9"), BAD, booted=True), dep(v("0.1.8"), GOOD) | {"pinned": True}]
    on(fu, PC(deps))
    assert fu.back() == 1 and says in capsys.readouterr().out
    assert says in page(fu, capsys, deps)["back"]["instead"]
    # Something loaded: set-default would drop it, so nothing is offered.
    on(fu, PC([dep(v("0.1.9"), BAD, staged=True, checksum="e" * 64), *deps]))
    assert fu.back() == 1 and "put-first" not in capsys.readouterr().out
    on(fu, PC([dep(v("0.1.10"), NEXT, staged=True), *deps[:2]]))
    assert fu.back() == 1 and capsys.readouterr().out.startswith("There is no other version in the boot menu")


def slow_at(pc, *turns):
    """rpm-ostree's status does not come in time at these TURNS (1: the first question)."""
    run, asked = pc.run, []

    def slow(cmd, timeout=30):
        if cmd[:2] == ["rpm-ostree", "status"]:
            asked.append(cmd)
            if len(asked) in turns:
                raise subprocess.TimeoutExpired(cmd, timeout)
        return run(cmd, timeout)
    return slow


@pytest.mark.parametrize("turns, done", [([1], False), ([2], False), ([3], True), (range(3, 99), True)], ids=["first", "right before the move", "after the move", "never again after it"])
def test_going_back_while_the_update_system_is_slow_does_all_of_it_or_nothing(fu, monkeypatch, capsys, turns, done):
    """E-760: the window showed Python's TimeoutExpired, and a slow answer after the move left the version off the list, so that the next daily update brought it back."""
    pc = on(fu, PC([dep(v("0.1.10"), BAD, booted=True), dep(v("0.1.9"), GOOD, checksum="e" * 64)]))
    fu.run = slow_at(pc, *turns)
    counted = []
    monkeypatch.setattr(fu, "count_again", lambda turning_to=None: counted.append(turning_to))
    monkeypatch.setattr(fu.os, "geteuid", lambda: 0)
    rc = fu.main(["x", "back-now", BAD, "e" * 64 + ".0"])
    said = capsys.readouterr().out
    assert (rc, pc.next_start() == GOOD, listed(fu) == [BAD]) == ((0, True, True) if done else (1, False, False))
    assert said.startswith("Done. Restart the computer now: ") if done else said == fu.NO_ANSWER + "\n"
    assert not counted or counted[-1] is None                                                # whatever was counted for the move is counted anew after it


def test_nobody_who_asks_to_go_back_is_answered_with_python(fu, monkeypatch, capsys):
    journal = []
    monkeypatch.setattr(fu.syslog, "syslog", lambda prio, msg: journal.append(msg))
    pc = on(fu, PC([dep(v("0.1.10"), BAD, booted=True), dep(v("0.1.9"), GOOD)]))
    monkeypatch.setattr(fu.os, "geteuid", lambda: 0)
    for word in (["back"], ["put-first"], ["back-now", BAD, "a" * 64 + ".0"]):
        fu.run = slow_at(pc, 1)
        assert fu.main(["x", *word]) == 1 and capsys.readouterr().out == fu.NO_ANSWER + "\n"
    assert journal == []
    monkeypatch.setattr(fu, "plan", lambda *_: 1 / 0)
    assert fu.main(["x", "back"]) == 1
    assert capsys.readouterr().out == "That didn't work. `ujust tgos-updates status` in Terminal shows what starts next.\n"
    assert journal == ["back: ZeroDivisionError('division by zero')"] and fu.logged == []


def test_a_way_back_is_noted_although_the_update_system_is_slow_at_first(desk):
    """E-760. `record` ended at the first slow answer, and nothing was listed, told or counted, also not later (locks of 18 to 66 s: KI-281)."""
    pc = on(desk, PC([dep(v("0.1.9"), GOOD, booted=True), dep(v("0.1.10"), BAD)], journal=BACK))
    desk.run = slow_at(pc, 1, 2)
    assert desk.main(["x", "record"]) == 0 and listed(desk) == [BAD] and told(desk)["kind"] == "went_back"
    desk.run = slow_at(pc, *range(1, 99))                                                      # it never answers: that is said, and the start goes on
    assert desk.main(["x", "record"]) == 1 and "TimeoutExpired" in desk.logged[-1][1]


def test_what_the_page_sends_to_back_now_is_what_back_now_accepts(fu, capsys, monkeypatch):
    """Both ends together: the two versions of the page's document are the arguments that the root part takes, and it does it."""
    from tgos.dashboard import updates
    from tgos.dashboard.actions import CommandResult
    deps = [dep(v("0.1.9"), BAD, booted=True), dep(v("0.1.8"), GOOD, checksum="e" * 64)]
    pc = PC(deps)
    seen = updates.view(CommandResult(updates.STATUS_COMMAND, 0, json.dumps(page(fu, capsys, deps, pc=pc)), ""))
    assert seen.back == "possible" and fu.STATUS_FORMAT == updates.STATUS_FORMAT
    pkexec, program, *args = updates.back_command(seen)
    assert (pkexec, program) == ("/usr/bin/pkexec", "/usr/libexec/tgos/tgos-failed-updates") and program == fu.SELF
    monkeypatch.setattr(fu.os, "geteuid", lambda: 0)
    assert fu.main(["x", *args]) == 0 and pc.next_start() == GOOD and listed(fu) == [BAD]
    capsys.readouterr()
    after = page(fu, capsys, None, pc=PC(pc.deps))
    assert after["next"] == {"version": "TGOS 0.1.8", "same": False, "follows": "the tested versions of the desktop image"}
    assert after["back"]["done"] is True and after["back"]["restart"] is True and after["skipped"][0].startswith(f"0.1.9 ({BAD[7:19]}), left with")
    restart(pc)
    after = page(fu, capsys, None, pc=PC(pc.deps))
    assert after["running"] == "TGOS 0.1.8" and after["next"] is None
    assert after["back"]["done"] is True and after["back"]["restart"] is False


def test_the_page_offers_to_keep_the_older_version_that_the_boot_menu_started(fu, capsys):
    b = page(fu, capsys, [dep(v("0.1.9"), BAD), dep(v("0.1.8"), GOOD, booted=True)])["back"]
    assert (b["possible"], b["keep"], b["leave"], b["restart"], b["done"]) == (True, "0.1.8", "0.1.9", False, False)


def test_the_page_hears_what_is_in_effect_already_and_by_whom(fu, capsys):
    """greenboot went back and listed 0.1.9: nothing is left to do, and the page must not ask for a password for it (review UP-7). Where the
    newer version still starts next, `back` has something to do, whoever listed it."""
    good, bad = dep(v("0.1.8"), GOOD, booted=True), dep(v("0.1.9"), BAD)
    for entry, done, failed in (({"digest": BAD, "version": v("0.1.9")}, False, True), ({"digest": BAD, "by": "user"}, True, False),
                                ({"digest": NEXT, "by": "user"}, False, False)):
        fu.save([entry])
        b = page(fu, capsys, [good, bad])["back"]
        assert (b["possible"], b["done"], b["failed"]) == (True, done, failed), entry
        b = page(fu, capsys, [bad, good])["back"]
        assert (b["possible"], b["done"], b["failed"]) == (True, False, False), entry


def test_the_page_says_that_a_loaded_change_of_the_version_to_leave_goes(fu, capsys):
    b = page(fu, capsys, [dep(v("0.1.9"), BAD, staged=True, checksum="c" * 64), dep(v("0.1.9"), BAD, booted=True), dep(v("0.1.8"), GOOD)])["back"]
    assert b["possible"] is True and b["drop"] is True


def test_the_page_hears_of_a_loaded_update_and_waits_for_it(fu, capsys):
    doc = page(fu, capsys, [dep(v("0.1.10"), NEXT, staged=True), dep(v("0.1.9"), BAD, booted=True), dep(v("0.1.8"), GOOD)])
    assert doc["loaded"] == {"version": "TGOS 0.1.10", "same": False, "follows": "the tested versions of the desktop image"} and doc["next"] is None
    assert doc["back"] == {"possible": False, "why": "TGOS 0.1.10 is loaded for the next start. Restart the PC first: it may fix the trouble."}


@pytest.mark.parametrize("deps, says", [
    ([dep(v("0.1.9"), BAD, booted=True)], "There's no other version on this PC to go back to yet. After the next update, 0.1.9 stays"),
    ([dep(v("0.1.9"), BAD, checksum="d" * 64), dep(v("0.1.9"), BAD, booted=True)], "tries it four times at every restart before it comes back to this one. There's no other version on this PC"),
    ([dep(v("0.1.9"), BAD, booted=True), dep(v("0.1.9"), NEXT)], "TGOS can't tell which"),
    ([dep(v("0.1.9"), "", booted=True), dep(v("0.1.8"), GOOD)], "Updates can't skip version 0.1.9"),
    ([dep(v("0.1.8"), GOOD, staged=True, checksum="d" * 64), dep(v("0.1.9"), BAD, booted=True), dep(v("0.1.8"), GOOD)], "A change of 0.1.8 is loaded"),
    ([dep(v("0.1.9"), BAD, booted=True), dep(v("0.1.8"), GOOD) | {"container-image-reference": ref("tgos:0.1.8")}],
     "The other version, 0.1.8, gets its updates from another place than 0.1.9"),
])
def test_the_page_hears_why_there_is_no_way_back(fu, capsys, deps, says):
    """In words for a page: there "Nothing changed" would answer a question that nobody asked."""
    b = page(fu, capsys, deps)["back"]
    assert b["possible"] is False and says in b["why"] and "othing changed" not in b["why"], b
    assert not LONG_FORM.search(b["why"]), b["why"]


def test_the_page_hears_of_a_skipped_older_version_and_of_a_running_update(fu, capsys):
    fu.save([{"digest": GOOD, "by": "user"}])
    deps = [dep(v("0.1.9"), BAD, booted=True), dep(v("0.1.8"), GOOD)]
    assert page(fu, capsys, deps)["back"]["why"].startswith("Updates skip the older version, 0.1.8, on this PC, so ")
    for busy in ({"busy": True}, {"units": {"uupd.service"}}):
        pc = PC(deps)
        vars(pc).update(busy)
        doc = page(fu, capsys, None, pc=pc)
        assert doc["updating"] is True and doc["back"] == {"possible": False, "why": "An update is running right now. When it has finished, "
                                                                                     "this page shows whether this PC can go back."}
    pc = PC(deps)
    ask_, pc.ask = pc.ask, lambda cmd, timeout=10: "" if cmd[:2] == ["systemctl", "show"] else (_ for _ in ()).throw(OSError("no bus"))
    doc = page(fu, capsys, None, pc=pc)                                                    # what cannot be told is not called an update
    assert doc["updating"] is None and doc["back"]["why"].startswith("You can go back only while no update is running")
    pc.busy = True                                                                         # rpm-ostree itself says that one runs
    doc = page(fu, capsys, None, pc=pc)
    assert doc["updating"] is True and doc["back"]["why"].startswith("An update is running right now.") and ask_


@pytest.mark.parametrize("spoil, says", [(lambda p: p.mkdir(parents=True), "unreadable"),
                                         (lambda p: (p.parent.mkdir(parents=True), p.write_text("{not json")), "damaged"),
                                         (lambda p: (p.parent.mkdir(parents=True), p.write_text('{"format": "x", "entries": []}')), "damaged")])
def test_the_page_hears_that_the_list_cannot_be_read(fu, capsys, spoil, says):
    spoil(fu.STATE)
    doc = page(fu, capsys, [dep(v("0.1.9"), BAD, booted=True), dep(v("0.1.8"), GOOD)])
    assert (doc["skipped_list"], doc["skipped"], doc["back"]["possible"]) == (says, [], True)


def test_the_page_hears_that_nothing_can_be_said(fu, capsys):
    doc = page(fu, capsys, [dep(v("0.1.9"), BAD)], rc=1)
    assert doc["error"] == "rpm-ostree names no running version." and "back" not in doc
    pc = PC([])
    pc.service = False
    doc = page(fu, capsys, None, rc=1, pc=pc)
    assert doc["error"].startswith("The state of updates can't be read right now: the system's update service (rpm-ostree) gave an error. ")


# --- updates that do not come (D-387) -----------------------------------------------------------------------------------------------------------------------------------------
# uupd's own lines, from runs of the base image's uupd 1.5.10 with a stand-in for the system bus and for bootc (E-760).
CAME = '{"level":"INFO","msg":"System module has completed.","module":"system","status":"finished","exit_code":0,"output":"System module has completed."}\n'
METERED = '{"level":"INFO","msg":"Skipping updates, network is metered"}\n'
FAILED_RUN = {**RAN, "ActiveState": "failed", "SubState": "failed", "Result": "exit-code"}


def put_off(error):
    return json.dumps({"level": "ERROR", "msg": "Hardware checks failed", "error": error}) + "\n"


def gave_up(output):
    return "".join(json.dumps({"level": "ERROR", "module": "system", "exit_code": 1} | more) + "\n" for more in (
        {"msg": "System module has failed.", "status": "finished", "output": "System module has failed."},
        {"msg": "module_fail", "context": "System Update", "status": "failed", "output": output, "cli": ""}))


OFFLINE = put_off("Network, returned error: network not online")
UNSIGNED_UPDATE = gave_up("error: Pulling: Source image rejected: A signature was required, but no signature exists\n")


@pytest.fixture
def days(desk, monkeypatch):
    """A PC on which the daily update runs and which starts once a day, at a date that the test sets."""
    pc = on(desk, PC([dep(v("0.1.9"), GOOD, booted=True), dep(v("0.1.8"), BAD)]))
    pc.shows, pc.day = TIMER_ON, 20000
    desk.SOURCE = REPO / "data/update-source.json"
    monkeypatch.setattr(desk.time, "time", staticmethod(lambda: pc.day * 86400.0 + 3600))
    desk.write_json(desk.last_file(), {"format": desk.LAST_FORMAT, "digest": GOOD, "version": v("0.1.9")})

    def live(n, said, result="exit-code", step=1):
        """N days, on each of which uupd writes SAID; what the login is told each day."""
        out = []
        monkeypatch.setenv("SERVICE_RESULT", result)
        for _ in range(n):
            pc.day, pc.uupd = pc.day + step, said
            assert desk.main(["x", "before", "uupd"]) == 0 and desk.main(["x", "after", "uupd"]) == 0
            assert desk.main(["x", "record"]) == 0
            out.append(told(desk))
        return out
    pc.live = live
    return pc


def kinds(notes):
    return [n["kind"] for n in notes]


def test_weeks_without_an_update_are_told_once_a_week_with_the_reason(days):
    said = days.live(35, OFFLINE)
    assert [n for n, k in enumerate(kinds(said), 1) if k != "none"] == [15, 22, 29]
    assert said[14] == {"format": "tgos-update-notice/1", "boot_id": DESK_BOOT, "kind": "no_updates", "left": "", "now": "0.1.9", "weeks": 2,
                        "trouble": "The last update didn't run, because this PC wasn't fully online. To try now, run `ujust update` in Terminal."}
    from tgos.dashboard import notice
    n = notice.update_notice_for(said[28])
    assert (n.title, n.body, n.page) == ("The daily update hasn't worked for 4 weeks", "This PC still runs 0.1.9. " + said[14]["trouble"].replace("`", '"'), "updates")


@pytest.mark.parametrize("said, result, why, step", [
    (METERED, "success", "marked as metered", "To update anyway, run `ujust update`"),
    (OFFLINE, "exit-code", "wasn't fully online", "`ujust update`"),
    (put_off("Battery, returned error: battery percent below 20, detected battery percent: 11"), "exit-code", "saving its battery", "plug the PC in"),
    (put_off("Battery, returned error: current power profile is set to 'power-saver'"), "exit-code", "saving its battery", "plug the PC in"),
    (put_off("Network, returned error: network is busy, with above 700000 bytes received (2400000)"), "exit-code", "busy", "`ujust update`"),
    (gave_up("error: Staging: Writing content object: min-free-space-percent '3%' would be exceeded, at least 1.2 GB requested"), "exit-code", "the disk is full", "Free some space"),
    (gave_up("error: write: No space left on device"), "exit-code", "the disk is full", "Free some space"),
    (gave_up("error: Get \"https://ghcr.io/v2/\": dial tcp: lookup ghcr.io: no such host"), "exit-code", "couldn't be reached", "`ujust update`"),
    (UNSIGNED_UPDATE, "exit-code", "signature on it couldn't be verified", "Restart the PC"),
    (gave_up("error: Could not depsolve transaction; 1 problem detected:\n Problem: conflicting requests"), "exit-code", "a package that you added", "rpm-ostree uninstall NAME"),
    # another maker's key, or a certificate that a hotel's network put in between: neither is TGOS's signature (review of E-760)
    (gave_up("error: package some-app-1.2-1.x86_64 cannot be verified and repo some-app is GPG enabled: /var/cache/x.rpm could not be verified.\n digests SIGNATURES NOT OK"), "exit-code",
     "a package that you added", "rpm-ostree status"),
    (gave_up('error: Get "https://ghcr.io/v2/": tls: failed to verify certificate: x509: invalid signature: parent certificate cannot sign this kind of certificate'), "exit-code",
     "couldn't be reached", "`ujust update`"),
    (gave_up('error: loading trust policy: invalid policy in "/etc/containers/policy.json": Unknown key "comment"'), "exit-code", "rules for signed updates are damaged", "Restart the PC, then run `ujust update` in Terminal."),
    # the proxy's own words, through which bootc and rpm-ostree load images; `skopeo copy` alone puts "Source image rejected" before them
    (gave_up('error: Pulling: Creating importer: failed to invoke method OpenImage: Signature for identity "ghcr.io/mattgrass2001-bit/tgos-dev:latest" is not accepted\n'), "exit-code", "couldn't be verified", "Restart the PC."),
    (gave_up("error: Pulling: None of the signatures were accepted, reasons: Signature for identity x is not accepted; y\n"), "exit-code", "couldn't be verified", "Restart the PC."),
    (gave_up("error: something that nobody has seen yet"), "exit-code", "The last update didn't work.", "To see why, run `ujust update`"),
    (gave_up("error: Reading deployment 0: No such metadata object 3f0a.commit"), "exit-code", "update system is damaged", "ujust tgos-updates repair"),
    (gave_up("error: Upgrading: Missing base image ref ostree/container/blob/sha256_3A_1f"), "exit-code", "update system is damaged", "ujust tgos-updates repair"),
    (gave_up("error: Switching: Switching (ostree): Staging: Pruning images: Input/output error"), "exit-code", "update system is damaged", "ujust tgos-updates repair"),
    (gave_up("error: Switching: Switching (ostree): Importing: Checking out layer 5b12: Opening content object 4316: Couldn't find file object '4316'"), "exit-code", "update system is damaged", "ujust tgos-updates repair"),
    (gave_up("error: Upgrading: Listing refs: Invalid rev "), "exit-code", "update system is damaged", "ujust tgos-updates repair"),
    ("", "exit-code", "The last update didn't work.", "To see why, run `ujust update`"),                                        # uupd did not even begin
])
def test_the_notice_and_the_page_say_the_same_reason_and_step(desk, days, capsys, said, result, why, step):
    note = days.live(15, said, result)[-1]
    assert note["kind"] == "no_updates" and why in note["trouble"] and step in note["trouble"] and note["trouble"].isprintable() and len(note["trouble"]) <= 270
    days.shows = {**TIMER_ON, "uupd.service": RAN if result == "success" else FAILED_RUN}
    assert desk.main(["x", "status", "--json"]) == 0
    doc = json.loads(capsys.readouterr().out)
    assert doc["trouble"].replace(" TGOS tries again by itself.", "") == note["trouble"]
    assert doc["daily"].endswith("last run ended Tue 2026-12-15 04:03:12 CST" + (", with an error." if result != "success" else "."))
    assert desk.main(["x", "status"]) == 0 and doc["trouble"] in capsys.readouterr().out.splitlines()
    from tgos.dashboard import updates
    from tgos.dashboard.actions import CommandResult
    assert updates.view(CommandResult([], 0, json.dumps(doc), "")).news() == [doc["trouble"]]
    days.live(1, CAME, "success")
    assert desk.main(["x", "status", "--json"]) == 0 and json.loads(capsys.readouterr().out)["trouble"] == ""


def test_one_sentence_about_the_last_update_and_not_two(desk, days, capsys):
    """/boot was full at the shutdown, and the daily run after that was offline: two reasons for "the last update", with two steps (review of E-760)."""
    days.live(15, OFFLINE)
    doc = json.loads(desk.note_file().read_text())
    desk.note_file().write_text(json.dumps(doc | {"why": desk.FULL["/boot"]}))
    assert desk.main(["x", "status", "--json"]) == 0
    seen = json.loads(capsys.readouterr().out)
    assert "/boot" in seen["not_written"] and seen["trouble"] == ""


def test_a_pc_that_asked_and_had_the_newest_version_is_never_told(days):
    assert set(kinds(days.live(60, CAME, "success"))) == {"none"}
    assert set(kinds(days.live(13, OFFLINE) + days.live(1, CAME, "success") + days.live(13, OFFLINE))) == {"none"}               # one good run ends the row
    assert set(kinds(days.live(40, CAME + gave_up("x").replace('"system"', '"flatpak"')))) == {"none"}                          # only the apps failed


def test_nobody_is_told_of_updates_that_a_person_switched_off_or_holds(desk, days):
    held = [d | {"container-image-reference": ref("tgos:0.1.9")} for d in days.deps]
    for change in ({"shows": {**TIMER_ON, "uupd.timer": {**ON, "UnitFileState": "disabled"}}}, {"shows": {**TIMER_ON, "uupd.timer": {**ON, "UnitFileState": "masked"}}},
                   {"shows": {**TIMER_ON, "uupd.service": {**RAN, "LoadState": "masked"}}}, {"deps": held}, {"shows": {}}):
        was = dict(vars(days))
        vars(days).update(change)
        assert set(kinds(days.live(20, OFFLINE))) == {"none"}, change
        vars(days).update(shows=was["shows"], deps=was["deps"])
    assert kinds(days.live(1, OFFLINE)) == ["no_updates"]                                       # on again: now it matters


def release(number, day, **more):
    """A release as GitHub's API names it, with what is read of it."""
    return {"tag_name": f"v{number}", "name": f"TGOS {number}", "draft": False, "prerelease": True, "body": "x", "published_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(day * 86400))} | more


def test_a_server_that_goes_on_naming_an_old_version_is_told_after_two_weeks(desk, days, capsys):
    """KI-427 (b), D-396: uupd's run works each day and finds nothing newer, so it notes no error."""
    days.releases = [release("0.1.10", 20020.5), release("0.1.9", 19990)]
    notes = days.live(40, CAME, "success")
    assert [n for n, k in enumerate(kinds(notes), 1) if k != "none"] == [36]                    # out at noon of day 20, found on day 22, told 14 days later
    assert notes[35]["kind"] == "no_updates" and notes[35]["weeks"] == 2
    from tgos.dashboard import notice
    n = notice.update_notice_for(notes[35])
    assert (n.title, n.body) == ("The daily update hasn't worked for 2 weeks", "This PC still runs 0.1.9. A newer version of TGOS is out, but the update server didn't offer it at the last update. "
                                 "The help page on the Updates page of TGOS Security says how to load it.")
    days.shows = {**TIMER_ON, "uupd.service": RAN}
    assert desk.main(["x", "status", "--json"]) == 0
    seen = json.loads(capsys.readouterr().out)
    assert seen["trouble"].startswith("A newer version of TGOS is out") and "TGOS tries again by itself." in seen["trouble"] and "successfully" not in seen["daily"]
    held, days.deps = days.deps, [days.deps[0] | {"container-image-reference": ref("tgos:0.1.9")}, *days.deps[1:]]
    assert desk.main(["x", "status", "--json"]) == 0 and json.loads(capsys.readouterr().out)["trouble"] == ""         # on hold since the last run: nothing newer is wanted
    days.deps = held
    days.deps.insert(0, dep(v("0.1.10"), NEXT, staged=True))                                    # it came after all
    assert kinds(days.live(1, CAME, "success")) == ["none"] and desk.tries()["why"] == ""


@pytest.mark.parametrize("change", [
    {"releases": []}, {"releases": [release("0.1.9", 1)]}, {"releases": [release("0.1.8", 1)]}, {"releases": [release("0.1.10", 1, draft=True)]},
    {"releases": [release("0.1.10", 1, name="TGOS 0.1.10 (withdrawn)")]}, {"releases": [release("0.1.10", 1, name="TGOS 0.1.10 (Withdrawn)")]}, {"releases": [release("0.1.10", 1, tag_name="installer-0.1.10")]}, {"releases": [release("0.1.10", 1, tag_name="v0.1.10-rc1")]}, {"releases": [release("0.1.10", 99999)]},
    {"releases": subprocess.CalledProcessError(6, "curl", "", "curl: (6) Could not resolve host")}, {"releases": subprocess.TimeoutExpired("curl", 40)}, {"releases": "<html>"}, {"releases": "{}"},
    {"releases": {"message": "API rate limit exceeded"}}, {"releases": [None]}, {"releases": [{"tag_name": "v9.9.9"}]},
    {"deps": [dep(v("0.1.9"), GOOD, booted=True) | {"container-image-reference": ref("tgos:0.1.9")}]},
    {"deps": [dep(v("0.1.9"), GOOD, booted=True) | {"container-image-reference": ref("tgos-dev:latest")}]},
    {"deps": [dep(v("0.1.9"), GOOD, booted=True) | {"container-image-reference": "ostree-unverified-registry:example.org/x:latest"}]},
    {"deps": [dep("45.20261207", GOOD, booted=True)]}, {"deps": [dep(v("0.1.10"), NEXT), dep(v("0.1.9"), GOOD, booted=True)]}, {"entries": [{"digest": BAD, "version": v("0.1.10")}]}, {"entries": [{"digest": BAD, "version": ""}]}],
    ids=["no releases", "the running one", "an older one", "a draft", "withdrawn", "Withdrawn", "another tag", "a trial version", "from tomorrow", "no network", "no answer", "no JSON", "another shape", "a refusal", "nothing", "half an entry",
         "on hold", "developer builds", "another address", "no number", "it is there, and an older one was started", "it failed here", "one without a number failed here"])
def test_a_pc_that_has_what_it_can_get_is_told_nothing(desk, days, change):
    days.releases = [release("0.1.10", 1)]
    if "entries" in change:
        desk.save(change["entries"])
    vars(days).update({k: x for k, x in change.items() if k != "entries"})
    assert set(kinds(days.live(30, CAME, "success"))) == {"none"} and desk.tries()["why"] == ""
    if "deps" in change and len(change["deps"]) == 1:       # nobody is asked where the answer means nothing
        assert not any(c[0] == "curl" for c in days.calls)


def test_an_added_package_that_is_updated_every_week_does_not_hide_it(desk, days):
    """`rpm-ostree upgrade` loads the running version anew then, with the same digest."""
    days.releases = [release("0.1.10", 1)]
    told_on, alone = [], days.deps
    for day in range(1, 31):
        days.deps = [dep(v("0.1.9"), GOOD, staged=True) | {"requested-packages": ["code"]}, *alone] if day % 7 == 3 else alone
        told_on += [day] * (kinds(days.live(1, CAME, "success")) != ["none"])
    assert told_on == [15, 22, 29]


@pytest.mark.parametrize("there", ["in the boot menu", "on the list", "stock Bazzite on the list"])
def test_a_developer_build_with_the_same_number_does_not_hide_it(desk, days, there):
    days.releases = [release("0.1.10", 1)]
    if there == "in the boot menu":
        days.deps.append(dep(v("0.1.10"), BAD) | {"container-image-reference": ref("tgos-dev:latest")})
    else:
        desk.save([{"digest": BAD, "version": v("0.1.10"), "image": ref("tgos-dev:latest")} if there == "on the list" else {"digest": BAD, "version": "45.20261207", "image": "ostree-image-signed:docker://ghcr.io/ublue-os/bazzite:stable"}])
    assert kinds(days.live(15, CAME, "success"))[-1] == "no_updates"


def test_nobody_says_what_the_server_offered_when_it_was_not_asked(desk, days):
    """uupd's own setting (`modules.system.disable`) leaves the system out. Its log has no line of it then, and the run succeeds."""
    days.releases = [release("0.1.10", 1)]
    assert set(kinds(days.live(30, CAME.replace('"system"', '"flatpak"'), "success"))) == {"none"} and not any(c[0] == "curl" for c in days.calls)


@pytest.mark.parametrize("said, result, why", [(CAME, "success", "behind"), (OFFLINE, "exit-code", "offline")])
def test_a_run_that_finds_another_one_at_work_does_not_begin_anew(desk, days, said, result, why):
    """uupd 1.5.10 ends with success then, and this is all it writes."""
    days.releases = [release("0.1.10", 1)]
    days.live(8, said, result)
    was = desk.tries()
    days.live(1, '{"level":"INFO","msg":"An update is already in progress. Please wait for it to complete."}\n', "success")
    assert desk.tries() == was and was["why"] == why


@pytest.mark.parametrize("image", ["tgos-dev:latest", "tgos-nvidia:latest"])
def test_a_pc_whose_first_entry_follows_another_address_is_told_nothing(desk, days, image):
    """The older version was started from the boot menu. rpm-ostree asks for the first entry's address, so nobody asked for the running one's."""
    days.releases = [release("0.1.10", 1)]
    days.deps.insert(0, dep(v("0.1.10"), NEXT) | {"container-image-reference": ref(image)})
    assert set(kinds(days.live(20, CAME, "success"))) == {"none"} and desk.tries()["why"] == ""


def test_the_newest_release_counts_and_not_one_that_was_skipped_before(desk, days):
    desk.save([{"digest": BAD, "version": v("0.1.10")}])
    days.releases = [release("0.1.11", 1), release("0.1.10", 1)]
    assert "no_updates" in kinds(days.live(16, CAME, "success"))
    desk.save([{"digest": BAD, "version": v("0.1.11")}])
    assert set(kinds(days.live(30, CAME, "success"))) == {"none"}                               # and 0.1.10, which is older than the skipped one, is none either


def test_a_day_without_an_answer_does_not_begin_anew(desk, days):
    days.releases = [release("0.1.10", 1)]
    days.live(8, CAME, "success")
    days.releases = subprocess.CalledProcessError(28, "curl", "", "timed out")
    days.live(3, CAME, "success")
    days.releases = [release("0.1.10", 1)]
    assert kinds(days.live(5, CAME, "success"))[-2:] == ["no_updates", "none"]


def test_only_what_the_page_said_stays_without_an_answer(desk, days):
    """After days offline the first answerless day says nothing about versions. A run that failed keeps its own reason, and the page is not asked."""
    days.live(3, OFFLINE)
    days.releases = subprocess.CalledProcessError(28, "curl", "", "timed out")
    days.live(1, CAME, "success")
    assert desk.tries()["why"] == ""
    days.releases, asked = [release("0.1.10", 1)], sum(c[0] == "curl" for c in days.calls)
    days.live(1, OFFLINE)
    assert desk.tries()["why"] == "offline" and sum(c[0] == "curl" for c in days.calls) == asked


def test_a_run_that_ends_at_a_shutdown_does_not_begin_anew(desk, days):
    days.releases = [release("0.1.10", 1)]
    days.live(8, CAME, "success")
    since, days.state = desk.tries()["since"], "stopping"
    days.live(1, CAME, "success")
    assert (desk.tries()["why"], desk.tries()["since"]) == ("behind", since)
    days.state, days.deps = "running", [dep(v("0.1.10"), NEXT, booted=True), dep(v("0.1.9"), GOOD)]           # a version came after all, and starts
    assert desk.main(["x", "record"]) == 0 and not desk.tries_file().exists() and told(desk)["kind"] == "updated"


def test_a_shutdown_does_not_wait_for_the_page_of_releases(desk, days):
    days.releases, days.state = [release("0.1.10", 1)], "stopping"
    days.live(1, CAME, "success")
    assert not any(c[0] == "curl" for c in days.calls)


def test_a_pc_that_was_off_or_had_a_wrong_clock_begins_anew(desk, days):
    assert set(kinds(days.live(5, OFFLINE) + days.live(1, OFFLINE, step=60) + days.live(13, OFFLINE))) == {"none"}
    assert kinds(days.live(1, OFFLINE)) == ["no_updates"]
    assert set(kinds(days.live(1, OFFLINE, step=-900) + days.live(13, OFFLINE))) == {"none"}
    assert kinds(days.live(1, OFFLINE)) == ["no_updates"]
    days.day += 60                                                                             # nothing has tried since: the next run decides
    desk.main(["x", "record"])
    assert told(desk)["kind"] == "none"
    assert set(kinds(days.live(5, OFFLINE, step=7))) == {"none", "no_updates"}                 # a PC that is on once a week


def test_a_new_version_ends_the_row_and_other_news_of_the_start_go_first(desk, days):
    days.live(14, OFFLINE)
    days.deps = [dep(v("0.1.10"), NEXT, booted=True), dep(v("0.1.9"), GOOD)]
    desk.note_file().unlink()                                                                   # a new start: /run is empty
    assert kinds(days.live(1, OFFLINE)) == ["updated"] and not desk.tries_file().exists()
    assert set(kinds(days.live(14, OFFLINE))) == {"none"}
    days.journal = BACK
    assert kinds(days.live(1, OFFLINE)) == ["went_back"]                                        # one notice per start (D-110)
    days.journal = NORMAL
    assert kinds(days.live(1, OFFLINE)) == ["no_updates"]


def test_an_update_that_every_shutdown_cuts_short_is_told(desk, days, monkeypatch):
    monkeypatch.setenv("EXIT_STATUS", "TERM")
    for _ in range(15):
        days.day, days.state = days.day + 1, "stopping"
        monkeypatch.setenv("SERVICE_RESULT", "success")                                         # what systemd says of a program that ended by SIGTERM
        desk.main(["x", "after", "uupd"])
    days.state = "running"
    desk.main(["x", "record"])
    assert told(desk)["kind"] == "no_updates" and "wasn't finished yet when this PC was switched off" in told(desk)["trouble"]
    was = desk.tries_file().read_text()
    desk.main(["x", "after", "uupd"])                                                          # stopped by hand: that says nothing
    assert desk.tries_file().read_text() == was


@pytest.mark.parametrize("text", ["", "{", "[]", '{"format": "tgos-update-tries/1", "why": "offline"}', '{"format": "tgos-update-tries/1", "why": "x", "since": 1, "last": 2, "told": 0}'])
def test_a_damaged_note_of_the_runs_begins_anew(desk, days, text):
    desk.tries_file().write_text(text)
    assert kinds(days.live(1, OFFLINE)) == ["none"] and desk.tries()["why"] == "offline"


def test_an_error_while_a_run_is_noted_changes_nothing_else(desk, days, monkeypatch):
    def broken(*_a, **_k):
        raise RuntimeError("anything")
    monkeypatch.setattr(desk, "judged", broken)
    desk.save([{"digest": BAD, "version": v("0.1.10")}])
    assert daily_update(desk, days, BAD, v("0.1.10")) == 0 and days.next_start() == GOOD
    monkeypatch.setattr(desk, "overdue", broken)
    assert desk.main(["x", "record"]) == 0 and told(desk)["kind"] == "none"


DAMAGED = "The last update didn't work, because this PC's update system is damaged. Restart the PC and run `ujust update` in Terminal. If that ends with an error, run `ujust tgos-updates repair`."
STORE = "error: Staging: Reading base commit: No such metadata object 3f0a.commit"


@pytest.fixture
def no_rpm_ostree(desk, days, tmp_path, monkeypatch):
    """Two weeks of failed updates, and then a start in which rpm-ostree gives no answer: a record is missing in ostree's store, or rpm-ostree itself crashes (KI-609, RR-09)."""
    entry = tmp_path / "sysroot/ostree/deploy/default/deploy/77aa.0"
    (tmp_path / "sysroot/ostree/boot.1.0/default/55bb").mkdir(parents=True)
    entry.mkdir(parents=True)
    (tmp_path / "sysroot/ostree/boot.1").symlink_to("boot.1.0")
    (tmp_path / "sysroot/ostree/boot.1/default/55bb/0").symlink_to("../../../deploy/default/deploy/77aa.0")
    (tmp_path / "cmdline").write_text("BOOT_IMAGE=(hd0,gpt2)/x root=UUID=1 rw ostree=/ostree/boot.1/default/55bb/0 quiet\n")
    (tmp_path / "os-release").write_text(f'NAME="TGOS"\nOSTREE_VERSION="{v("0.1.9")}"\n')             # with the quotes that image/build/branding.py writes
    monkeypatch.setattr(desk, "CMDLINE", tmp_path / "cmdline")
    monkeypatch.setattr(desk, "SYSROOT", str(tmp_path / "sysroot"))
    monkeypatch.setattr(desk, "OS_RELEASE", tmp_path / "os-release")
    monkeypatch.setattr(desk.time, "sleep", lambda _s: None)

    def start(reference, said=STORE):
        entry.with_name("77aa.0.origin").write_text(f"[origin]\ncontainer-image-reference={reference}\n")
        days.live(14, said)
        days.day, days.service = days.day + 1, True
        assert desk.main(["x", "before", "uupd"]) == 0 and desk.main(["x", "after", "uupd"]) == 0
        desk.note_file().unlink()
        days.service = False
        assert desk.main(["x", "record"]) == 1                                                  # its own error is as before
        return told(desk) if desk.note_file().exists() else None
    return start


@pytest.mark.parametrize("said, trouble", [(gave_up(STORE), DAMAGED), (gave_up("error: something that nobody has seen yet"), DAMAGED),
                                           (OFFLINE, "The last update didn't run, because this PC wasn't fully online. To try now, run `ujust update` in Terminal.")])
def test_weeks_without_an_update_are_told_when_rpm_ostree_gives_no_answer(desk, days, no_rpm_ostree, monkeypatch, said, trouble):
    note = no_rpm_ostree(ref("tgos:stable"), said)
    assert note == {"format": "tgos-update-notice/1", "boot_id": DESK_BOOT, "kind": "no_updates", "left": "", "now": "0.1.9", "weeks": 2, "trouble": trouble, "blind": True}
    monkeypatch.setattr(desk, "BOOT_ID", desk.note_file().with_name("boot-id"))
    desk.BOOT_ID.write_text(DESK_BOOT)
    assert not desk.checked_now()                                                               # it isn't the note that greenboot's check passed: with it the count of a version that never starts wasn't kept
    desk.note_file().unlink()
    assert desk.main(["x", "record"]) == 1 and not desk.note_file().exists()                    # once a week, as ever
    days.service = True
    assert desk.main(["x", "record"]) == 0 and told(desk)["kind"] == "none"


def test_a_pc_on_hold_is_not_told_when_rpm_ostree_gives_no_answer(no_rpm_ostree):
    assert no_rpm_ostree(ref("tgos:0.1.9")) is None


def test_the_page_names_the_way_out_when_rpm_ostree_gives_no_answer(desk, days, capsys):
    days.service = False
    assert desk.main(["x", "status", "--json"]) == 1
    assert json.loads(capsys.readouterr().out)["error"].endswith("If it's the same then, restart the PC. If that doesn't help either, run `ujust tgos-updates repair` in Terminal.")
    assert desk.main(["x", "status"]) == 1 and capsys.readouterr().out.endswith(f"\nThe help page: {desk.HELP_PAGE}\n")
    assert "\n## \"The update system doesn't answer\"" in (REPO / "docs/when-something-goes-wrong.md").read_text()


def test_the_page_says_nothing_of_trouble_once_an_update_is_loaded_or_runs(desk, days, capsys):
    days.live(1, OFFLINE)
    days.deps = [dep(v("0.1.10"), NEXT, staged=True), *days.deps]
    desk.main(["x", "status", "--json"])
    assert json.loads(capsys.readouterr().out)["trouble"] == ""
    days.deps, days.units = days.deps[1:], {"uupd-manual.service"}
    desk.main(["x", "status", "--json"])
    assert json.loads(capsys.readouterr().out)["trouble"] == ""


def test_the_page_tells_apart_which_part_of_the_run_failed(desk, days, capsys):
    days.shows = {**TIMER_ON, "uupd.service": FAILED_RUN}
    days.live(1, CAME + gave_up("x").replace('"system"', '"flatpak"'))
    desk.main(["x", "status", "--json"])
    doc = json.loads(capsys.readouterr().out)
    assert doc["trouble"] == "" and doc["daily"].endswith("CST, with an error in another part (apps, for example).")
    days.shows = TIMER_ON
    desk.main(["x", "status", "--json"])
    assert json.loads(capsys.readouterr().out)["daily"].endswith("CST, successfully.")


def test_a_failed_run_that_nobody_noted_is_still_said(fu, capsys):
    """The first days with this program, or a /var/lib/tgos that the person may not read."""
    lines = looked(fu, capsys, [dep(v("0.1.8"), GOOD, booted=True)], {"uupd.timer": ON, "uupd.service": FAILED_RUN})
    assert "The last update didn't work. TGOS tries again by itself. To see why, run `ujust update` in Terminal." in lines


# --- a start that did not pass greenboot's check, and the PC runs on (KI-227, E-760) ------------------------------------------------------------------------------------------
RED = ("ERROR greenboot::greenboot > required script error:\nERROR greenboot::greenboot > required script /usr/lib/greenboot/check/required.d/02_watchdog.sh failed!\n"
       "ERROR greenboot            > Greenboot error: ...\n")


@pytest.mark.parametrize("journal, name", [(RED, " The check was 02_watchdog.sh."), (NORMAL, "")])
def test_a_start_that_did_not_pass_its_checks_is_told_and_counts_as_none_that_did(desk, monkeypatch, capsys, journal, name):
    pc = on(desk, PC([dep(v("0.1.9"), GOOD, booted=True)], journal=journal))
    pc.shows, desk.SOURCE = TIMER_ON, REPO / "data/update-source.json"
    monkeypatch.setenv("SERVICE_RESULT", "exit-code")
    monkeypatch.setattr(desk, "rest", lambda: 1 / 0)                                         # whatever becomes of it
    assert desk.main(["x", "rest"]) == 1 and told(desk)["kind"] == "check_failed" and not desk.checked_now()
    from tgos.dashboard import notice, updates
    from tgos.dashboard.actions import CommandResult
    n = notice.update_notice_for(told(desk))
    assert (n.title, n.page) == ("This start of TGOS didn't pass its checks", "updates") and n.body == (
        f"You can use this PC, but one of the checks at its start failed. Restart it once. If this comes again, run \"ujust update\" in Terminal and restart the PC: a newer version can repair it.{name}")
    assert desk.main(["x", "status", "--json"]) == 0
    seen = updates.view(CommandResult([], 0, capsys.readouterr().out, ""))
    assert seen.news() == ["This start didn't pass its checks. " + n.body.replace('"', "`")]
    assert desk.main(["x", "status"]) == 0 and seen.check in capsys.readouterr().out.splitlines()
    desk.main(["x", "record"])                                                               # a healthy start says nothing of it
    assert desk.checked_now() and desk.in_note("trouble", "check_failed") == ""


def test_a_check_that_passed_before_greenboot_failed_keeps_its_note(desk, monkeypatch):
    """greenboot runs `record` after its checks and writes GRUB's memory after that. When only this fails, the news of the start stays, that TGOS went back for example (review of E-760)."""
    on(desk, PC([dep(v("0.1.9"), GOOD, booted=True)], journal=RED))
    desk.main(["x", "record"])
    before = told(desk)
    monkeypatch.setenv("SERVICE_RESULT", "exit-code")
    monkeypatch.setattr(desk, "rest", lambda: 0)
    desk.main(["x", "rest"])
    assert told(desk) == before and before["kind"] != "check_failed" and desk.checked_now()


def test_a_check_that_passed_or_a_pc_that_restarts_leaves_no_such_note(desk, monkeypatch):
    pc = on(desk, PC([dep(v("0.1.9"), GOOD, booted=True)], journal=RED))
    monkeypatch.setattr(desk, "rest", lambda: 0)
    assert desk.main(["x", "rest"]) == 0                                                     # started by hand
    monkeypatch.setenv("SERVICE_RESULT", "success")                                           # the unit stops at a shutdown
    assert desk.main(["x", "rest"]) == 0
    monkeypatch.setenv("SERVICE_RESULT", "exit-code")
    pc.state = "stopping"                                                                    # greenboot restarts the PC and counts on
    assert desk.main(["x", "rest"]) == 0 and not desk.note_file().exists()


# --- the daily update ----------------------------------------------------------------------------------------------------------------------------------------------------------
def daily_update(fu, pc, digest, version, unit="uupd"):
    assert fu.main(["x", "before", unit]) == 0
    pc.update(digest, version)
    return fu.main(["x", "after", unit])


def asked_update(fu, pc, digest, version, tool="bootc"):
    """The daily update with the question before it (tgos-ask-first-*, D-305): 0 when the version was left out."""
    assert fu.main(["x", "before", "uupd"]) == 0
    pc.registry = digest, version
    if (rc := fu.main(["x", "offered", tool])) != fu.UNWANTED:
        pc.update(digest, version)
    return fu.main(["x", "after", "uupd"]) or int(rc != fu.UNWANTED)


def test_the_daily_update_does_not_load_a_listed_version_again(fu):
    pc = on(fu, PC([dep("0.1.8", GOOD, booted=True), dep("0.1.9", BAD)], journal=BACK))
    fu.main(["x", "record"])
    for _day in range(3):                                   # every day the registry still offers the bad version
        assert daily_update(fu, pc, BAD, "0.1.9") == 0
        assert pc.next_start() == GOOD and not any(d.get("staged") for d in pc.deps)
    assert ["rpm-ostree", "cleanup", "--pending"] in pc.calls
    assert any("was removed again" in msg for _, msg in fu.logged)


def of_a_listed_version(fu, state="running"):
    """The update has loaded a version that is on the list, and the updater has ended (or the PC shuts down)."""
    pc = on(fu, PC([dep("0.1.8", GOOD, booted=True), dep("0.1.9", BAD)], journal=BACK))
    fu.main(["x", "record"])
    assert fu.main(["x", "before", "uupd"]) == 0
    pc.update(BAD, "0.1.9")
    pc.state = state
    return pc


@pytest.mark.parametrize("why", [HELD, WORKS], ids=["ostrees-lock", "another-client"])
@pytest.mark.parametrize("state", ["running", "stopping"])
def test_a_program_that_holds_ostrees_lock_for_a_moment_does_not_keep_the_listed_version(fu, state, why):
    """KI-283: every `bootc status` holds ostree's lock while it reads, greenboot asks it at the shutdown, and rpm-ostree does not wait for the lock."""
    pc = of_a_listed_version(fu, state)
    pc.held, pc.why = 3, why
    assert fu.main(["x", "after", "uupd"]) == 0
    assert pc.next_start() == GOOD and not any(d.get("staged") for d in pc.deps) and fu.clock["now"] == 1003
    assert any("It was removed again" in msg for _, msg in fu.logged) and not fu.unchecked_file().exists()
    assert [msg for p, msg in fu.logged if p == 5 and "busy with something else 3 time(s)" in msg]


def test_a_lock_that_stays_held_is_named_and_the_wait_ends(fu):
    pc = of_a_listed_version(fu, "stopping")
    pc.held = 10 ** 6
    assert fu.main(["x", "after", "uupd"]) == 1 and pc.next_start() == BAD
    assert fu.BUSY_WAIT <= fu.clock["now"] - 1000 <= fu.BUSY_WAIT + 1
    assert [msg for p, msg in fu.logged if p == 3 and "could not be removed again (error: cleanup: Invoking cleanup: System transaction in progress): it starts next" in msg]


def test_a_version_a_person_left_stays_skipped_when_it_could_not_be_removed(fu):
    """The entry of `ujust tgos-updates back` ends when the version starts as the next start, because then a person loaded it again; not when `after` failed to remove it."""
    pc = of_a_listed_version(fu, "stopping")
    fu.save([e | {"by": "user"} for e in fu.load()])
    pc.held = 10 ** 6
    assert fu.main(["x", "after", "uupd"]) == 1 and fu.unchecked_file().exists()
    on(fu, PC([dep("0.1.9", BAD, booted=True), dep("0.1.8", GOOD)]))
    fu.main(["x", "record"])
    assert listed(fu) == [BAD] and not fu.unchecked_file().exists()


def test_the_next_update_tries_again_to_remove_what_the_last_one_could_not(fu):
    """The PC stays on for days: the next daily update finds the version loaded, and it was not a person who loaded it."""
    pc = of_a_listed_version(fu)
    pc.held = 10 ** 6
    assert fu.main(["x", "after", "uupd"]) == 1 and pc.next_start() == BAD
    pc.held = 0
    daily_update(fu, pc, BAD, "0.1.9")
    assert pc.next_start() == GOOD and not (fu.BEFORE / fu.STILL).exists()
    pc.update(BAD, "0.1.9")                                 # and now a person does (sudo bootc upgrade)
    daily_update(fu, pc, BAD, "0.1.9")
    assert pc.next_start() == BAD


def while_it_waits(fu, pc, what, first=1):
    """WHAT happens while `after` waits because rpm-ostree is busy, and then rpm-ostree is free."""
    pc.held, sleep = first, fu.time.sleep

    def meanwhile(s):
        fu.time.sleep = sleep
        what()
        sleep(s)
    fu.time.sleep = meanwhile


@pytest.mark.parametrize("kind", ["failed", "user"])
def test_the_other_updater_does_not_take_a_version_that_is_being_removed_for_one_loaded_by_hand(fu, kind):
    """`after` of the daily update waits up to three minutes, and the person opens the updater app in the meantime."""
    pc = of_a_listed_version(fu)
    fu.save([e | {"by": "user"} for e in fu.load()] if kind == "user" else fu.load())
    while_it_waits(fu, pc, lambda: fu.main(["x", "before", "uupd-manual"]))
    assert fu.main(["x", "after", "uupd"]) == 0 and pc.next_start() == GOOD
    pc.update(BAD, "0.1.9")
    assert fu.main(["x", "after", "uupd-manual"]) == 0 and pc.next_start() == GOOD and not (fu.BEFORE / fu.STILL).exists()


def test_the_other_updater_that_noted_the_version_just_before_the_removal_began_removes_it_too(fu):
    pc = of_a_listed_version(fu)
    assert fu.main(["x", "before", "uupd-manual"]) == 0     # the update has loaded it, and `after` has not begun
    pc.held = 10 ** 6
    assert fu.main(["x", "after", "uupd"]) == 1
    pc.held = 0
    assert fu.main(["x", "after", "uupd-manual"]) == 0 and pc.next_start() == GOOD


def test_the_other_updater_that_noted_the_version_before_it_was_removed_does_not_keep_it(fu):
    """The updater app waits for the daily update's lock while that one ends: it noted the version, which is removed then, and loads it again."""
    pc = of_a_listed_version(fu)
    assert fu.main(["x", "before", "uupd-manual"]) == 0
    assert fu.main(["x", "after", "uupd"]) == 0 and pc.next_start() == GOOD
    pc.update(BAD, "0.1.9")
    assert fu.main(["x", "after", "uupd-manual"]) == 0 and pc.next_start() == GOOD


def test_a_removal_that_ends_while_the_other_updater_asks_what_is_loaded_leaves_no_wrong_note(fu):
    pc = of_a_listed_version(fu)
    pc.held = 10 ** 6
    assert fu.main(["x", "after", "uupd"]) == 1
    real = pc.run

    def run(cmd, timeout=30):
        out = real(cmd, timeout)                            # the list with the version, and in the next moment it is removed
        fu.forget_still(BAD)
        return out
    fu.run = run
    assert fu.main(["x", "before", "uupd-manual"]) == 0 and BAD not in fu.before_file("uupd-manual").read_text()


def test_a_note_that_cannot_be_written_does_not_stop_the_removal(fu, monkeypatch):
    """/run is full: the note only helps the next update."""
    pc = of_a_listed_version(fu)
    real = Path.write_text

    def full(self, *a, **kw):
        if self.name == fu.STILL:
            raise OSError(28, "No space left on device")
        return real(self, *a, **kw)
    monkeypatch.setattr(Path, "write_text", full)
    assert fu.main(["x", "after", "uupd"]) == 0 and pc.next_start() == GOOD
    assert [m for p, m in fu.logged if p == 4 and "not-removed cannot be written" in m]


def fails(fu, pc, times=10 ** 6):
    """rpm-ostree does not say what is loaded, TIMES times."""
    left = [times]

    def run(cmd, timeout=30):
        if cmd[:2] == ["rpm-ostree", "status"] and left[0]:
            left[0] -= 1
            raise subprocess.TimeoutExpired(cmd, timeout)
        return pc.run(cmd, timeout)
    fu.run = run


@pytest.mark.parametrize("when", ["at once", "between two tries"])
def test_one_question_without_an_answer_does_not_end_the_work(fu, when):
    pc = of_a_listed_version(fu)
    if when == "at once":
        fails(fu, pc, 2)
    else:
        while_it_waits(fu, pc, lambda: fails(fu, pc, 2))
    assert fu.main(["x", "after", "uupd"]) == 0 and pc.next_start() == GOOD and not fu.unchecked_file().exists()


def test_a_version_loaded_by_hand_stays_when_neither_call_of_an_update_got_an_answer(fu):
    """Without the note of `before` nobody knows who loaded what, and the version may be a person's."""
    pc = on(fu, PC([dep("0.1.8", GOOD, booted=True), dep("0.1.9", BAD)], journal=BACK))
    fu.main(["x", "record"])
    pc.update(BAD, "0.1.9")                                 # sudo bootc upgrade
    fails(fu, pc)
    assert fu.main(["x", "before", "uupd"]) == 1 and fu.main(["x", "after", "uupd"]) == 1
    fu.run = pc.run
    daily_update(fu, pc, BAD, "0.1.9")
    assert pc.next_start() == BAD


def test_a_skip_that_a_person_ended_by_loading_the_version_ends_also_when_an_update_could_not_be_checked(fu):
    pc = on(fu, PC([dep("0.1.8", GOOD, booted=True), dep("0.1.9", BAD)], journal=BACK))
    fu.main(["x", "record"])
    fu.save([e | {"by": "user"} for e in fu.load()])
    pc.update(BAD, "0.1.9")                                 # sudo bootc upgrade
    assert fu.main(["x", "before", "uupd"]) == 0
    fails(fu, pc)
    assert fu.main(["x", "after", "uupd"]) == 1 and not fu.unchecked_file().exists()
    on(fu, PC([dep("0.1.9", BAD, booted=True), dep("0.1.8", GOOD)]))
    fu.main(["x", "record"])
    assert listed(fu) == []


@pytest.mark.parametrize("by", ["greenboot", "user"])
def test_an_update_that_could_not_be_checked_leaves_no_version_loaded_by_hand(fu, by):
    """rpm-ostree's status fails once right after the update. The next one knows that nobody loaded the listed version by hand."""
    pc = of_a_listed_version(fu)
    fu.save([e | {"by": by} for e in fu.load()] if by == "user" else fu.load())
    real = pc.run

    def run(cmd, timeout=30):
        raise subprocess.TimeoutExpired(cmd, timeout)
    fu.run = run
    assert fu.main(["x", "after", "uupd"]) == 1 and pc.next_start() == BAD and fu.unchecked_file().exists()
    fu.run = real
    daily_update(fu, pc, BAD, "0.1.9")
    assert pc.next_start() == GOOD and not fu.unchecked_file().exists() and not (fu.BEFORE / fu.STILL).exists()


def test_a_version_loaded_by_hand_before_an_update_that_could_not_be_checked_stays(fu):
    pc = on(fu, PC([dep("0.1.8", GOOD, booted=True), dep("0.1.9", BAD)], journal=BACK))
    fu.main(["x", "record"])
    pc.update(BAD, "0.1.9")                                 # sudo bootc upgrade
    fu.main(["x", "before", "uupd"])
    real = pc.run

    def run(cmd, timeout=30):
        raise subprocess.TimeoutExpired(cmd, timeout)
    fu.run = run
    assert fu.main(["x", "after", "uupd"]) == 1
    fu.run = real
    daily_update(fu, pc, BAD, "0.1.9")
    assert pc.next_start() == BAD


@pytest.mark.parametrize("by", ["greenboot", "user"])
def test_a_person_who_loads_the_version_after_a_refused_removal_is_obeyed(fu, by):
    """The version that could not be removed went in another way. Who loads it from then on wants it, and the start after that ends a person's skip."""
    pc = of_a_listed_version(fu)
    fu.save([e | {"by": by} for e in fu.load()] if by == "user" else fu.load())
    pc.held = 10 ** 6
    assert fu.main(["x", "after", "uupd"]) == 1 and fu.unchecked_file().exists()
    pc.held, pc.deps = 0, pc.deps[1:]                       # sudo rpm-ostree cleanup --pending
    assert fu.main(["x", "before", "uupd"]) == 0 and fu.main(["x", "after", "uupd"]) == 0 and not fu.unchecked_file().exists()
    pc.update(BAD, "0.1.9")                                 # sudo bootc upgrade
    daily_update(fu, pc, BAD, "0.1.9")
    assert pc.next_start() == BAD
    on(fu, PC([dep("0.1.9", BAD, booted=True), dep("0.1.8", GOOD)]))
    fu.main(["x", "record"])
    assert listed(fu) == []


def test_what_the_update_replaced_is_named_also_when_the_first_removal_failed(fu):
    """KI-92: a change made by hand went with the update. The note of it lasts until the version is removed."""
    pc = on(fu, PC([dep("0.1.8", GOOD, booted=True), dep("0.1.9", BAD)], journal=BACK))
    fu.main(["x", "record"])
    pc.deps.insert(0, dep("0.1.8", GOOD, staged=True, checksum="c" * 64) | {"requested-packages": ["cowsay"]})
    fu.main(["x", "before", "uupd"])
    pc.update(BAD, "0.1.9")
    pc.held = 10 ** 6
    assert fu.main(["x", "after", "uupd"]) == 1 and not [m for _, m in fu.logged if "is not loaded anymore either" in m]
    pc.held = 0
    daily_update(fu, pc, BAD, "0.1.9")
    assert pc.next_start() == GOOD and [m for _, m in fu.logged if "0.1.8" in m and "package cowsay" in m and "is not loaded anymore either" in m]


@pytest.mark.parametrize("when", ["before", "during"])
def test_a_package_that_was_added_while_the_update_ran_is_named(fu, when):
    """`rpm-ostree install` puts the package on the version that is loaded, so it goes with it."""
    pc = of_a_listed_version(fu)

    def install():
        pc.deps[0] |= {"requested-packages": ["cowsay"], "checksum": "e" * 64}
    if when == "before":
        install()
    else:
        pc.held, real = 1, pc.run

        def run(cmd, timeout=30):
            try:
                return real(cmd, timeout)
            except subprocess.CalledProcessError:
                install()
                raise
        fu.run = run
    assert fu.main(["x", "after", "uupd"]) == 0 and pc.next_start() == GOOD
    assert [m for p, m in fu.logged if p == 4 and m.startswith("package cowsay: added on this PC") and "sudo rpm-ostree install NAME" in m]


def test_a_package_that_the_running_version_has_too_is_not_named(fu):
    pc = of_a_listed_version(fu)
    for d in pc.deps[:2]:
        d["requested-packages"] = ["cowsay"]
    assert fu.main(["x", "after", "uupd"]) == 0 and not [m for _, m in fu.logged if "added on this PC" in m]


def test_a_removal_that_takes_too_long_is_named_and_not_tried_again(fu):
    pc = of_a_listed_version(fu)
    real, asked = pc.run, []

    def run(cmd, timeout=30):
        if cmd[:2] == ["rpm-ostree", "cleanup"]:
            asked.append(cmd)
            raise subprocess.TimeoutExpired(cmd, timeout, stderr=b"bytes")
        return real(cmd, timeout)
    fu.run = run
    assert fu.main(["x", "after", "uupd"]) == 1 and len(asked) == 1
    assert [m for p, m in fu.logged if p == 3 and "could not be removed again (TimeoutExpired(" in m and "it starts next" in m]


def test_an_error_after_which_the_version_is_gone_is_a_removal(fu):
    pc = of_a_listed_version(fu)
    real = pc.run

    def run(cmd, timeout=30):
        out = real(cmd, timeout)
        if cmd[:2] == ["rpm-ostree", "cleanup"]:
            raise subprocess.CalledProcessError(1, cmd, "", "error: Timeout was reached\n")
        return out
    fu.run = run
    assert fu.main(["x", "after", "uupd"]) == 0 and pc.next_start() == GOOD


def test_a_status_that_fails_after_the_refusal_counts_as_still_loaded(fu):
    pc = of_a_listed_version(fu)
    pc.held, real = 1, pc.run

    def run(cmd, timeout=30):
        if cmd[:2] == ["rpm-ostree", "status"] and not pc.held:
            raise subprocess.CalledProcessError(1, cmd, "", "error: the service is gone\n")
        return real(cmd, timeout)
    fu.run = run
    assert fu.main(["x", "after", "uupd"]) == 1 and fu.unchecked_file().exists()
    assert [m for p, m in fu.logged if p == 3 and "could not be removed again (error: the service is gone)" in m]


def test_the_waits_on_rpm_ostrees_path_end_within_the_units_limit(fu):
    """`settled` (its wait, a last pause, a last status and the question whether the PC shuts down), then `drop_loaded` (a try that begins just before the end, and the status before it), and
    the last status. ostree's own command is not tried again."""
    settle, last = fu.SETTLE + 2 + 30 + 10, 30
    longest = settle + max(fu.BUSY_WAIT + 1 + 30 + 90, 30 + 120) + last
    longest = max(longest, fu.BUSY_WAIT + 5 + settle + 30 + 120 + last)      # rpm-ostree did not answer for that long, and then the PC shuts down: one try is left
    for unit in ("uupd", "uupd-manual"):
        text = (FILES / f"usr/lib/systemd/system/{unit}.service.d/30-tgos-update-kargs.conf").read_text()
        assert 30 <= fu.BUSY_WAIT and longest <= 530 and longest + 60 <= int(re.findall(r"^TimeoutStopSec=(\d+)$", text, re.M)[-1])


def test_another_reason_of_rpm_ostree_is_named_and_not_tried_again(fu):
    pc = of_a_listed_version(fu)
    real, asked = pc.run, []

    def broken(cmd, timeout=30):
        if cmd[:2] == ["rpm-ostree", "cleanup"]:
            asked.append(cmd)
            raise subprocess.CalledProcessError(1, cmd, "", "error: No space left on device\n")
        return real(cmd, timeout)
    fu.run = broken
    assert fu.main(["x", "after", "uupd"]) == 1 and len(asked) == 1
    assert [msg for p, msg in fu.logged if p == 3 and "could not be removed again (error: No space left on device)" in msg]


def test_a_version_that_somebody_loads_during_the_wait_is_not_removed(fu):
    pc = of_a_listed_version(fu)
    pc.held = 1
    real = pc.run

    def run(cmd, timeout=30):
        try:
            return real(cmd, timeout)
        except subprocess.CalledProcessError:
            pc.update(NEXT, "0.1.10")                       # an administrator, in the second before the next try
            raise
    fu.run = run
    assert fu.main(["x", "after", "uupd"]) == 0
    assert pc.next_start() == NEXT and [c for c in pc.calls if c[:2] == ["rpm-ostree", "cleanup"]] == [["rpm-ostree", "cleanup", "--pending"]]
    assert not [m for _, m in fu.logged if "It was removed again" in m] and [m for _, m in fu.logged if "nothing was removed here" in m]


def test_without_the_list_the_bad_version_starts_next_again(fu):
    """What the PC did before (and does without this program): the update loads the version that greenboot took back."""
    pc = on(fu, PC([dep("0.1.8", GOOD, booted=True), dep("0.1.9", BAD)]))
    daily_update(fu, pc, BAD, "0.1.9")
    assert pc.next_start() == BAD


def test_the_next_published_version_is_loaded_as_usual(fu):
    pc = on(fu, PC([dep("0.1.8", GOOD, booted=True), dep("0.1.9", BAD)], journal=BACK))
    fu.main(["x", "record"])
    daily_update(fu, pc, NEXT, "0.1.10")
    assert pc.next_start() == NEXT


def test_a_listed_version_loaded_by_hand_before_the_update_stays(fu):
    pc = on(fu, PC([dep("0.1.8", GOOD, booted=True), dep("0.1.9", BAD)], journal=BACK))
    fu.main(["x", "record"])
    pc.update(BAD, "0.1.9")                                 # sudo bootc upgrade, to try it once more
    daily_update(fu, pc, BAD, "0.1.9")
    assert pc.next_start() == BAD
    assert ["rpm-ostree", "cleanup", "--pending"] not in pc.calls


def test_a_retry_of_the_update_after_an_error_still_removes_it(fu):
    """uupd.service restarts after a failure; ExecStopPost= runs after every attempt, so the second "before" sees nothing loaded."""
    pc = on(fu, PC([dep("0.1.8", GOOD, booted=True), dep("0.1.9", BAD)], journal=BACK))
    fu.main(["x", "record"])
    daily_update(fu, pc, BAD, "0.1.9")
    daily_update(fu, pc, BAD, "0.1.9")
    assert pc.next_start() == GOOD



def test_a_change_loaded_by_hand_that_the_update_replaced_is_named(fu):
    """KI-92 (second final review, B-2): a change loaded by hand and not yet started (`rpm-ostree install foo`, kernel parameters) is the starting
    point of rpm-ostree's update, so the listed version it loads carries it. Removing that version removes the change too: only one deployment
    can be loaded. The journal now says so and names it, so that it can be made again."""
    by_hand = dep("0.1.8", GOOD, staged=True, checksum="d" * 64) | {"requested-packages": ["foo", "vlc"]}
    pc = on(fu, PC([by_hand, dep("0.1.8", GOOD, booted=True) | {"requested-packages": ["vlc"]}, dep("0.1.9", BAD)]))
    fu.save([{"digest": BAD}])
    assert fu.main(["x", "before", "uupd"]) == 0
    note = (fu.BEFORE / "loaded-before-uupd").read_text().splitlines()
    assert note[0] == GOOD and json.loads(note[1]) == {"name": f"0.1.8 (ghcr.io/mattgrass2001-bit/tgos:stable, {GOOD[:19]})", "own": "package foo",
                                                       "kind": "change"}
    pc.update(BAD, "0.1.9")
    pc.deps[0]["requested-packages"] = ["foo", "vlc"]       # rpm-ostree builds the update on the loaded change
    assert fu.main(["x", "after", "uupd"]) == 0
    assert pc.next_start() == GOOD and not any(d.get("staged") for d in pc.deps)
    said = [msg for _, msg in fu.logged]
    assert any("It was removed again" in m for m in said)
    assert [p for p, m in fu.logged if m.startswith("what was loaded for the next start before this update, 0.1.8 (")
            and "with package foo, is not loaded anymore" in m and "It was a change of the running version, made by hand" in m
            and "sudo rpm-ostree install NAME" in m] == [4], said                    # a warning (review of E-172, F-9)


def test_a_kernel_parameter_loaded_by_hand_is_named_by_its_version(fu):
    """rpm-ostree's JSON has no kernel parameters: a change of the running image with no package of its own is named by its version."""
    pc = on(fu, PC([dep("0.1.8", GOOD, staged=True, checksum="d" * 64), dep("0.1.8", GOOD, booted=True), dep("0.1.9", BAD)]))
    fu.save([{"digest": BAD}])
    daily_update(fu, pc, BAD, "0.1.9")
    assert pc.next_start() == GOOD
    assert any(m.startswith(f"what was loaded for the next start before this update, 0.1.8 (ghcr.io/mattgrass2001-bit/tgos:stable, {GOOD[:19]}), is not")
               and "sudo rpm-ostree kargs" in m for _, m in fu.logged), fu.logged


def test_with_nothing_loaded_before_the_update_only_the_removal_is_said(fu):
    pc = on(fu, PC([dep("0.1.8", GOOD, booted=True), dep("0.1.9", BAD)]))
    fu.save([{"digest": BAD}])
    daily_update(fu, pc, BAD, "0.1.9")
    assert (fu.BEFORE / "loaded-before-uupd").read_text().splitlines()[:2] == ["", ""]
    assert [m for _, m in fu.logged if "removed again" in m] and not [m for _, m in fu.logged if "before this update" in m]


def test_the_own_changes_are_counted_against_the_version_that_runs_not_the_first_entry(fu):
    """Review of E-172, F-7: started from the boot menu, the running version is not the first entry. A package the running version has
    (vlc) is not the loaded change's own, even if the first entry lacks it; only foo is."""
    loaded_ = dep("0.1.8", GOOD, staged=True, checksum="d" * 64) | {"requested-packages": ["vlc", "foo"]}
    on(fu, PC([loaded_, dep("0.1.9", NEXT), dep("0.1.8", GOOD, booted=True) | {"requested-packages": ["vlc"]}]))
    assert fu.main(["x", "before", "uupd"]) == 0
    note = (fu.BEFORE / "loaded-before-uupd").read_text().splitlines()
    assert json.loads(note[1])["own"] == "package foo" and json.loads(note[1])["kind"] == "change"


@pytest.mark.parametrize("own", [[], ["foo"]], ids=["nothing-of-its-own", "a-package-of-its-own"])
def test_an_update_that_an_earlier_run_loaded_is_named_as_such(fu, own):
    """Review of E-172, F-3: what was loaded before need not be a change by hand. An update loaded by yesterday's run (0.1.10, not listed)
    is replaced when the address now serves a listed version; only a package it had of its own is to be made again."""
    pc = on(fu, PC([dep("0.1.10", NEXT, staged=True) | {"requested-packages": own}, dep("0.1.8", GOOD, booted=True), dep("0.1.9", BAD)]))
    fu.save([{"digest": BAD}])
    daily_update(fu, pc, BAD, "0.1.9")
    m = [m for _, m in fu.logged if "before this update" in m]
    assert len(m) == 1 and "0.1.10 (ghcr.io/mattgrass2001-bit/tgos:stable" in m[0] and "another version that an earlier update had loaded" in m[0]
    assert "rpm-ostree kargs" not in m[0]
    assert ("with package foo," in m[0] and "Make its changes of its own again (`sudo rpm-ostree install NAME`" in m[0]) is bool(own), m[0]
    assert ("rpm-ostree install" in m[0]) is bool(own)


def test_a_loaded_switch_to_another_address_is_named_as_such(fu):
    """A `ujust tgos-updates` switch loaded for the next start (here to the NVIDIA image) that the update replaced: run that command again.
    Packages the running version has too are not named; one of the switch's own is."""
    switched = dep("0.1.8", NEXT, staged=True) | {"container-image-reference": REF.replace("/tgos:", "/tgos-nvidia:"),
                                                  "requested-packages": ["vlc", "foo"]}
    pc = on(fu, PC([switched, dep("0.1.8", GOOD, booted=True) | {"requested-packages": ["vlc"]}, dep("0.1.9", BAD)]))
    fu.save([{"digest": BAD}])
    daily_update(fu, pc, BAD, "0.1.9")
    m = [m for _, m in fu.logged if "before this update" in m]
    assert len(m) == 1 and "tgos-nvidia:stable" in m[0] and "with package foo," in m[0] and "vlc" not in m[0]
    assert "run that command again" in m[0] and "Make its changes of its own again" in m[0]


def test_a_before_that_fails_leaves_no_note_of_an_earlier_run(fu):
    """Review of E-172, F-5: a note of an earlier run could make `after` keep a listed version or name a wrong change."""
    pc = on(fu, PC([dep("0.1.8", GOOD, booted=True), dep("0.1.9", BAD)]))
    fu.BEFORE.mkdir(parents=True)
    (fu.BEFORE / "loaded-before-uupd").write_text(BAD + "\n" + json.dumps({"name": "old", "own": "", "kind": "change"}) + "\n")
    pc.service = False                                      # rpm-ostree's service cannot be asked
    assert fu.main(["x", "before", "uupd"]) == 1 and not (fu.BEFORE / "loaded-before-uupd").exists()
    pc.service = True
    fu.save([{"digest": BAD}])
    pc.update(BAD, "0.1.9")
    assert fu.main(["x", "after", "uupd"]) == 0 and pc.next_start() == GOOD        # the listed version is removed, not kept for the old note
    assert not [m for _, m in fu.logged if "before this update" in m]


def test_a_removal_that_does_not_work_names_no_replaced_change(fu, monkeypatch):
    """Review of E-172, F-8: the replaced change is named only when the update is really gone."""
    pc = on(fu, PC([dep("0.1.8", GOOD, staged=True, checksum="d" * 64) | {"requested-packages": ["foo"]}, dep("0.1.8", GOOD, booted=True), dep("0.1.9", BAD)]))
    fu.save([{"digest": BAD}])
    assert fu.main(["x", "before", "uupd"]) == 0
    pc.update(BAD, "0.1.9")
    monkeypatch.setattr(fu, "drop_loaded", lambda new: None)
    assert fu.main(["x", "after", "uupd"]) == 1 and pc.next_start() == BAD
    assert not [m for _, m in fu.logged if "before this update" in m] and [m for _, m in fu.logged if "could not be removed again" in m]


def test_an_old_note_of_one_line_or_a_broken_second_line_names_nothing(fu):
    for note in (BAD.replace("b", "e") + "\n", "\n{not json\n", "\n[1, 2]\n"):
        pc = on(fu, PC([dep("0.1.8", GOOD, booted=True), dep("0.1.9", BAD)]))
        fu.save([{"digest": BAD}])
        fu.BEFORE.mkdir(parents=True, exist_ok=True)
        (fu.BEFORE / "loaded-before-uupd").write_text(note)
        pc.update(BAD, "0.1.9")
        fu.logged.clear()
        assert fu.main(["x", "after", "uupd"]) == 0 and pc.next_start() == GOOD, note
        assert [m for _, m in fu.logged if "removed again" in m] and not [m for _, m in fu.logged if "before this update" in m], note


def test_the_own_changes_are_those_the_running_version_does_not_have(fu):
    running = dep("0.1.8", GOOD, booted=True) | {"requested-packages": ["vlc"], "requested-base-removals": ["firefox"]}
    loaded_ = dep("0.1.8", GOOD, staged=True) | {"requested-packages": ["vlc", "foo"], "requested-local-packages": ["tool-1.0-1.fc45.x86_64"],
                                                 "requested-base-removals": ["firefox"], "requested-base-local-replacements": ["mesa-25.0"],
                                                 "initramfs-etc": ["/etc/crypttab"]}
    assert fu.own_changes(loaded_, running) == "initramfs settings, package foo, package tool-1.0-1.fc45.x86_64, replaced mesa-25.0"
    assert fu.own_changes(running, running) == "" and fu.own_changes(running, None) == "package vlc, removed firefox"
    # a replacement from a repository, as `ujust tgos-updates` reads it; shapes rpm-ostree does not write are left out, never an error (F-4);
    # white space in a name never splits the journal line (F-6)
    odd = {"requested-base-remote-replacements": [["updates-testing", ["mesa-1", "mesa-2"]], "kernel-6.18"], "requested-packages": "foo",
           "requested-base-removals": [7, None, "fire\nfox"], "initramfs-etc": 3}
    assert fu.own_changes(odd, None) == "removed fire fox, replaced from updates-testing: mesa-1 mesa-2, replaced kernel-6.18"

# --- a shutdown while the update runs (D-036, corrected 2026-12-15) ---------------------------------------------------------------------
def shutdown_during_update(fu, pc, digest, version, steps):
    """The daily update has asked rpm-ostree for the version; the PC starts to shut down, which stops uupd and its client. rpm-ostree's
    service goes on and loads the version `steps` questions later; "after" runs in uupd's stop."""
    assert fu.main(["x", "before", "uupd"]) == 0
    pc.state, pc.working = "stopping", {"steps": steps, "update": (digest, version)}
    return fu.main(["x", "after", "uupd"])


def test_a_shutdown_during_the_update_waits_for_rpm_ostree_and_removes_the_listed_version(fu):
    pc = on(fu, PC([dep("0.1.8", GOOD, booted=True), dep("0.1.9", BAD)], journal=BACK))
    fu.main(["x", "record"])
    assert shutdown_during_update(fu, pc, BAD, "0.1.9", steps=5) == 0
    assert pc.working is None and pc.next_start() == GOOD and ["rpm-ostree", "cleanup", "--pending"] in pc.calls
    assert 0 < fu.clock["now"] - 1000 <= fu.SETTLE


def test_without_the_wait_the_listed_version_would_start_once_more(fu):
    """What "after" did before: it asked once, while rpm-ostree was still loading, found nothing and ended."""
    pc = on(fu, PC([dep("0.1.8", GOOD, booted=True), dep("0.1.9", BAD)], journal=BACK))
    fu.main(["x", "record"])
    fu.stopping = lambda: False                             # as if the program did not know about the shutdown
    shutdown_during_update(fu, pc, BAD, "0.1.9", steps=5)
    while pc.working:                                       # rpm-ostree finishes after "after"; ostree then writes it into the boot menu
        pc.run(["rpm-ostree", "status", "--json"])
    assert pc.next_start() == BAD


def test_without_a_shutdown_it_does_not_wait_for_another_command(fu):
    """Not at a shutdown: uupd waited for its own update itself, and a command that is still at work is someone else's."""
    pc = on(fu, PC([dep("0.1.8", GOOD, booted=True), dep("0.1.9", BAD)], journal=BACK))
    fu.main(["x", "record"])
    assert fu.main(["x", "before", "uupd"]) == 0
    pc.working = {"steps": 5, "update": (NEXT, "0.1.10")}
    assert fu.main(["x", "after", "uupd"]) == 0
    assert fu.clock["now"] == 1000 and pc.working is not None


def test_at_a_shutdown_the_wait_has_an_end(fu):
    pc = on(fu, PC([dep("0.1.8", GOOD, booted=True), dep("0.1.9", BAD)], journal=BACK))
    fu.main(["x", "record"])
    assert shutdown_during_update(fu, pc, BAD, "0.1.9", steps=10 ** 4) == 0
    assert fu.SETTLE <= fu.clock["now"] - 1000 <= fu.SETTLE + 5
    assert ["rpm-ostree", "cleanup", "--pending"] not in pc.calls
    assert any(prio == 4 and "still works" in msg for prio, msg in fu.logged)


@pytest.mark.parametrize("why", ["bootc-cannot-tell", "rpm-ostrees-service-still-runs", "ostree-cannot-tell"])
def test_at_a_shutdown_without_rpm_ostrees_service_it_says_what_may_happen(fu, why):
    """When neither rpm-ostree's service nor bootc can say what was loaded: bootc fails; the service still runs (only the bus is gone), so it
    may load an update after bootc was asked; or the loaded deployment has local rpm-ostree changes, and ostree does not say which image it was made from."""
    pc = on(fu, PC([dep("0.1.8", GOOD, booted=True), dep("0.1.9", BAD)], journal=BACK))
    fu.main(["x", "record"])
    assert fu.main(["x", "before", "uupd"]) == 0
    pc.update(BAD, "0.1.9")                                 # bootc loaded it in uupd's own process, then the shutdown stopped it
    if why == "bootc-cannot-tell":
        pc.bootc = False
    elif why == "rpm-ostrees-service-still-runs":
        pc.units.add("rpm-ostreed.service")
    else:
        pc.deps[0]["requested-packages"] = ["foo"]
        pc.commits[pc.deps[0]["checksum"]] = "'sha256:short'"
    pc.state, pc.service = "stopping", False
    assert fu.main(["x", "after", "uupd"]) == 0
    assert any(prio == 4 and "starts once more, and greenboot takes it back again" in msg for prio, msg in fu.logged)
    assert ["ostree", "admin", "lock-finalization"] not in pc.calls and pc.next_start() == BAD and fu.unchecked_file().exists()
    assert (["bootc", "status", "--format=json"] in pc.calls) is (why != "rpm-ostrees-service-still-runs")


# --- the same on the bootc path, where rpm-ostree's service is not used (KI-55's last gap, E-173) -------------------------------------------
def shutdown_after_bootc(fu, pc, digest, version):
    """The daily update's `bootc upgrade` loaded the version in uupd's own process, and the PC shuts down while uupd still runs (its other
    parts); rpm-ostree's service is not running and cannot be started now."""
    assert fu.main(["x", "before", "uupd"]) == 0
    pc.update(digest, version)
    pc.state, pc.service = "stopping", False
    return fu.main(["x", "after", "uupd"])


@pytest.mark.parametrize("says", [{"incompatible": True}, {"image_": {"imageDigest": ""}}, {"image_": {"imageDigest": "sha256:short"}},
                                  {"image": None}], ids=["incompatible-with-an-image", "no-digest", "a-short-digest", "no-image"])
def test_a_loaded_deployment_that_bootc_does_not_name_cannot_be_told(fu, says):
    """bootc gives no image for a deployment with local rpm-ostree changes ("incompatible", crates/lib/src/status.rs); whatever else it
    says that is not a whole digest counts as "cannot tell", never as "nothing listed is loaded"."""
    pc = on(fu, PC([dep("0.1.8", GOOD, booted=True), dep("0.1.9", BAD)], journal=BACK))
    fu.main(["x", "record"])
    pc.bootc_says = says
    assert shutdown_after_bootc(fu, pc, BAD, "0.1.9") == 0
    assert any(prio == 4 and "bootc cannot tell either" in msg for prio, msg in fu.logged) and fu.unchecked_file().exists()
    assert ["ostree", "admin", "lock-finalization"] not in pc.calls


@pytest.mark.parametrize("state", ["failed", "unknown"])
def test_bootc_is_asked_only_when_rpm_ostrees_service_has_surely_ended(fu, monkeypatch, state):
    """A service that failed has ended, and bootc's answer is used; a state that cannot be read counts as running."""
    pc = on(fu, PC([dep("0.1.8", GOOD, booted=True), dep("0.1.9", BAD)], journal=BACK))
    fu.main(["x", "record"])
    if state == "failed":
        pc.failed.add("rpm-ostreed.service")
    else:
        real = pc.ask
        def ask_(cmd, timeout=10):
            if cmd == ["systemctl", "is-active", "rpm-ostreed.service"]:
                raise subprocess.TimeoutExpired(cmd, timeout)
            return real(cmd, timeout)
        monkeypatch.setattr(fu, "ask", ask_)
    assert shutdown_after_bootc(fu, pc, BAD, "0.1.9") == 0
    assert (pc.next_start() == GOOD) is (state == "failed") and (["bootc", "status", "--format=json"] in pc.calls) is (state == "failed")


def test_at_a_shutdown_on_the_bootc_path_a_listed_version_is_kept_out_of_the_boot_menu(fu):
    pc = on(fu, PC([dep("0.1.8", GOOD, booted=True), dep("0.1.9", BAD)], journal=BACK))
    fu.main(["x", "record"])
    assert shutdown_after_bootc(fu, pc, BAD, "0.1.9") == 0
    assert ["ostree", "admin", "lock-finalization"] in pc.calls and ["rpm-ostree", "cleanup", "--pending"] not in pc.calls
    assert [p for p, m in fu.logged if "the update loaded version 0.1.9 (" in m and "It does not start: the PC shuts down" in m] == [4]
    assert fu.unchecked_file().exists()                     # until the lock is seen at a real shutdown (review of E-173, L2)
    restart(pc)                                             # ostree did not write it into the boot menu
    pc.state, pc.service = "running", True
    assert pc.next_start() == GOOD and [d["version"] for d in pc.deps if d["booted"]] == ["0.1.8"]
    fu.main(["x", "record"])
    assert listed(fu) == [BAD] and not fu.unchecked_file().exists()


def with_a_package(fu, other=False):
    """A PC with an added package loaded a listed version (OTHER: another one). uupd went on with its other parts until rpm-ostree's service had ended itself, and now the PC shuts down."""
    pc = on(fu, PC([dep("0.1.8", GOOD, booted=True) | {"requested-packages": ["cowsay"], "checksum": "a1" * 32}, dep("0.1.9", BAD)], journal=BACK))
    fu.main(["x", "record"])
    assert fu.main(["x", "before", "uupd"]) == 0
    pc.update(NEXT if other else BAD, "0.1.10" if other else "0.1.9")
    pc.deps[0] |= {"requested-packages": ["cowsay"], "checksum": "b2" * 32}
    pc.state, pc.service = "stopping", False
    return pc


def test_at_a_shutdown_ostree_names_the_image_of_a_version_with_an_added_package(fu):
    """bootc names no image for it. Before, the listed version then started again (KI-283)."""
    pc = with_a_package(fu)
    assert fu.main(["x", "after", "uupd"]) == 0 and pc.next_start() == GOOD
    assert ["ostree", "rev-parse", "b2" * 32 + "^"] in pc.calls and ["ostree", "admin", "lock-finalization"] in pc.calls
    assert [m for p, m in fu.logged if p == 4 and "the update loaded version 0.1.9 (ghcr.io/mattgrass2001-bit/tgos:stable, " in m and "It does not start" in m], fu.logged


def test_at_a_shutdown_ostree_names_the_image_that_has_the_added_package_itself(fu):
    """The person asked for a package that the new image has: rpm-ostree makes no commit of its own then, and bootc says "incompatible" all the same."""
    pc = with_a_package(fu)
    pc.deps[0]["in-the-image"] = True
    assert fu.main(["x", "after", "uupd"]) == 0 and pc.next_start() == GOOD
    assert not [c for c in pc.calls if c[:2] == ["ostree", "rev-parse"]] and ["ostree", "admin", "lock-finalization"] in pc.calls


def test_at_a_shutdown_another_version_with_an_added_package_is_left_alone(fu):
    pc = with_a_package(fu, other=True)
    assert fu.main(["x", "after", "uupd"]) == 0 and pc.next_start() == NEXT
    assert ["ostree", "admin", "lock-finalization"] not in pc.calls and not fu.unchecked_file().exists()


@pytest.mark.parametrize("tree", [None, {}, {"checksum": None}, {"checksum": "short"}, {"checksum": "b2" * 32 + "\n"}])
def test_a_commit_that_bootc_does_not_name_well_is_never_given_to_ostree(fu, tree):
    pc = with_a_package(fu)
    pc.bootc_says = {"ostree": tree}
    assert fu.main(["x", "after", "uupd"]) == 0 and not [c for c in pc.calls if c[0] == "ostree"] and fu.unchecked_file().exists()


def test_if_another_version_is_loaded_before_the_lock_it_is_unlocked_and_said(fu):
    """Review of E-173, L1: between bootc's answer and the lock, another (good) version is loaded; the lock would land on it. It is taken
    back, and the journal says that the listed version could not be kept out (it was replaced anyway)."""
    pc = on(fu, PC([dep("0.1.8", GOOD, booted=True), dep("0.1.9", BAD)], journal=BACK))
    fu.main(["x", "record"])
    pc.stages_meanwhile, pc.lock_file = (NEXT, "0.1.10"), fu.LOCKED
    assert shutdown_after_bootc(fu, pc, BAD, "0.1.9") == 1
    assert ["ostree", "admin", "lock-finalization", "--unlock"] in pc.calls and pc.next_start() == NEXT and not fu.LOCKED.exists()
    assert [p for p, m in fu.logged if "could not be kept out of the boot menu" in m] == [3]


@pytest.mark.parametrize("state", ["deactivating", "activating", "reloading", ""])
def test_a_service_that_is_not_surely_ended_is_not_passed_over(fu, monkeypatch, state):
    """Review of E-173, L5: only "inactive" and "failed" mean that rpm-ostree's service cannot load anything anymore."""
    pc = on(fu, PC([dep("0.1.8", GOOD, booted=True), dep("0.1.9", BAD)], journal=BACK))
    fu.main(["x", "record"])
    real = pc.ask
    monkeypatch.setattr(fu, "ask", lambda cmd, timeout=10: state + "\n" if cmd == ["systemctl", "is-active", "rpm-ostreed.service"]
                        else real(cmd, timeout))
    assert shutdown_after_bootc(fu, pc, BAD, "0.1.9") == 0
    assert ["bootc", "status", "--format=json"] not in pc.calls and pc.next_start() == BAD and fu.unchecked_file().exists()


@pytest.mark.parametrize("package", [False, True])
def test_at_a_shutdown_on_the_bootc_path_the_waits_end_within_the_stop_timeout(fu, package):
    """Review of E-173, L3: every command at a shutdown takes as long as it may (the stand-in counts each one's time limit); the last
    lock is taken back. All of it must end within the updaters' TimeoutStopSec=, which the last drop-in sets."""
    pc = on(fu, PC([dep("0.1.8", GOOD, booted=True), dep("0.1.9", BAD)], journal=BACK))
    fu.main(["x", "record"])
    assert fu.main(["x", "before", "uupd"]) == 0
    pc.update(BAD, "0.1.9")
    if package:
        pc.deps[0]["requested-packages"] = ["cowsay"]
        update = pc.update
        pc.update = lambda *a: (update(*a), pc.deps[0].__setitem__("requested-packages", ["cowsay"]))
    pc.state, pc.service, pc.stages_meanwhile = "stopping", False, (NEXT, "0.1.10")
    spent = []
    run, ask = pc.run, pc.ask
    fu.run = lambda cmd, timeout=30: spent.append(timeout) or run(cmd, timeout)
    fu.ask = lambda cmd, timeout=10: spent.append(timeout) or ask(cmd, timeout)
    assert fu.main(["x", "after", "uupd"]) == 1 and len(spent) == (14 if package else 8) and sum(spent) == (425 if package else 245)
    for unit in ("uupd", "uupd-manual"):
        last = sorted((FILES / f"usr/lib/systemd/system/{unit}.service.d").glob("*.conf"))
        stop = [int(m) for f in last for m in re.findall(r"^TimeoutStopSec=(\d+)$", f.read_text(), re.M)][-1]
        assert sum(spent) <= stop - 60, (spent, stop)     # a minute left for the rest of the program and the system


def test_a_lock_command_that_cannot_be_run_is_said_and_noted(fu, monkeypatch):
    pc = on(fu, PC([dep("0.1.8", GOOD, booted=True), dep("0.1.9", BAD)], journal=BACK))
    fu.main(["x", "record"])
    real = pc.run
    def run(cmd, timeout=120):
        if cmd[:2] == ["ostree", "admin"]:
            raise FileNotFoundError(2, "No such file or directory", "ostree")
        return real(cmd, timeout)
    monkeypatch.setattr(fu, "run", run)
    assert shutdown_after_bootc(fu, pc, BAD, "0.1.9") == 1 and fu.unchecked_file().exists() and pc.next_start() == BAD
    assert [p for p, m in fu.logged if "could not be kept out of the boot menu" in m] == [3]


def test_a_loaded_version_that_is_gone_after_the_lock_counts_as_kept_out(fu, monkeypatch):
    """If nothing is loaded anymore when bootc is asked again, nothing listed starts."""
    pc = on(fu, PC([dep("0.1.8", GOOD, booted=True), dep("0.1.9", BAD)], journal=BACK))
    fu.main(["x", "record"])
    real = pc.run
    def run(cmd, timeout=120):
        out = real(cmd, timeout)
        if cmd == ["ostree", "admin", "lock-finalization"]:
            pc.deps = [d for d in pc.deps if not d.get("staged")]
        return out
    monkeypatch.setattr(fu, "run", run)
    assert shutdown_after_bootc(fu, pc, BAD, "0.1.9") == 0 and pc.next_start() == GOOD
    assert any("It does not start" in m for _, m in fu.logged)


def test_an_older_bootc_without_download_only_is_checked_by_ostrees_mark(fu):
    """bootc shows `downloadOnly` only in newer versions; ostree's mark in /run says the same."""
    pc = on(fu, PC([dep("0.1.8", GOOD, booted=True), dep("0.1.9", BAD)], journal=BACK))
    fu.main(["x", "record"])
    pc.download_only, pc.lock_file = False, fu.LOCKED
    assert shutdown_after_bootc(fu, pc, BAD, "0.1.9") == 0 and pc.next_start() == GOOD
    assert not [p for p, _ in fu.logged if p == 3]


@pytest.mark.parametrize("how", ["no-mark", "the-command-fails"])
def test_a_listed_version_that_cannot_be_kept_out_is_said_and_noted(fu, monkeypatch, how):
    pc = on(fu, PC([dep("0.1.8", GOOD, booted=True), dep("0.1.9", BAD)], journal=BACK))
    fu.main(["x", "record"])
    if how == "no-mark":
        pc.download_only = False                            # nothing says that the lock took
    else:
        real = pc.run
        def run(cmd, timeout=120):
            if cmd[:3] == ["ostree", "admin", "lock-finalization"]:
                raise subprocess.CalledProcessError(1, cmd, "", "error: No staged deployment")
            return real(cmd, timeout)
        monkeypatch.setattr(fu, "run", run)
    assert shutdown_after_bootc(fu, pc, BAD, "0.1.9") == 1
    assert [p for p, m in fu.logged if "could not be kept out of the boot menu at this shutdown: it starts next" in m] == [3]
    assert fu.unchecked_file().exists() and not [m for _, m in fu.logged if "It does not start" in m]


def test_at_a_shutdown_on_the_bootc_path_other_versions_and_none_are_left_alone(fu):
    pc = on(fu, PC([dep("0.1.8", GOOD, booted=True), dep("0.1.9", BAD)], journal=BACK))
    fu.main(["x", "record"])
    assert shutdown_after_bootc(fu, pc, NEXT, "0.1.10") == 0      # a version that is not listed
    assert pc.next_start() == NEXT and ["ostree", "admin", "lock-finalization"] not in pc.calls
    pc.deps = [d for d in pc.deps if not d.get("staged")]
    assert fu.main(["x", "after", "uupd"]) == 0                    # nothing loaded
    assert ["ostree", "admin", "lock-finalization"] not in pc.calls and not fu.unchecked_file().exists() and not fu.logged[1:]


def test_at_a_shutdown_on_the_bootc_path_a_listed_version_loaded_before_stays(fu):
    """The version was loaded by hand before the update (to try it once more): it stays, as on the other paths."""
    pc = on(fu, PC([dep("0.1.9", BAD, staged=True), dep("0.1.8", GOOD, booted=True), dep("0.1.9", BAD)]))
    fu.save([{"digest": BAD}])
    assert shutdown_after_bootc(fu, pc, BAD, "0.1.9") == 0
    assert ["ostree", "admin", "lock-finalization"] not in pc.calls and pc.next_start() == BAD
    assert any("it was loaded before this update (by hand?): it stays" in m for _, m in fu.logged)


def test_at_a_shutdown_on_the_bootc_path_a_person_s_skip_holds(fu, monkeypatch):
    """Review S-4 of E-170 needed a note because the version could start once more; on the bootc path the lock now keeps it out at the
    shutdown. greenboot's rollback at the next start (KI-116) is not modeled: this stand-in has no greenboot step."""
    pc = on(fu, PC([dep(v("0.1.9"), BAD, booted=True), dep(v("0.1.8"), GOOD)]))
    ask(fu, monkeypatch, "y")
    fu.main(["x", "back"])
    restart(pc)
    fu.main(["x", "record"])
    assert shutdown_after_bootc(fu, pc, BAD, v("0.1.9")) == 0
    assert any("which was left with `ujust tgos-updates back`" in m and "It does not start" in m for _, m in fu.logged)
    pc.state, pc.service = "running", True
    restart(pc)
    assert pc.next_start() == GOOD
    fu.main(["x", "record"])
    assert listed(fu) == [BAD] and not fu.unchecked_file().exists()


def test_at_a_shutdown_on_the_bootc_path_a_replaced_change_is_named(fu):
    pc = on(fu, PC([dep("0.1.10", NEXT, staged=True), dep("0.1.8", GOOD, booted=True), dep("0.1.9", BAD)]))
    fu.save([{"digest": BAD}])
    assert shutdown_after_bootc(fu, pc, BAD, "0.1.9") == 0 and pc.next_start() == GOOD
    assert [m for _, m in fu.logged if "before this update, 0.1.10 (" in m and "another version that an earlier update had loaded" in m]


def test_if_rpm_ostrees_service_goes_away_during_the_wait_it_says_what_may_happen(fu):
    pc = on(fu, PC([dep("0.1.8", GOOD, booted=True), dep("0.1.9", BAD)], journal=BACK))
    fu.main(["x", "record"])
    assert fu.main(["x", "before", "uupd"]) == 0
    pc.state, pc.working = "stopping", {"steps": 5, "update": (BAD, "0.1.9"), "stops_after": 3}
    pc.units.add("rpm-ostreed.service")                     # only the bus went away: the service may go on loading
    assert fu.main(["x", "after", "uupd"]) == 0
    assert any(prio == 4 and "starts once more, and greenboot takes it back again" in msg for prio, msg in fu.logged)
    assert not any(prio == 3 for prio, _ in fu.logged) and ["bootc", "status", "--format=json"] not in pc.calls


def test_if_rpm_ostrees_service_ended_during_the_wait_bootc_is_asked(fu):
    """The service itself ended (its update with it): what bootc says is loaded is checked."""
    pc = on(fu, PC([dep("0.1.8", GOOD, booted=True), dep("0.1.9", BAD)], journal=BACK))
    fu.main(["x", "record"])
    assert fu.main(["x", "before", "uupd"]) == 0
    pc.update(BAD, "0.1.9")
    pc.state, pc.working = "stopping", {"steps": 5, "update": (NEXT, "0.1.10"), "stops_after": 3}
    assert fu.main(["x", "after", "uupd"]) == 0
    assert ["ostree", "admin", "lock-finalization"] in pc.calls and pc.next_start() == GOOD


def test_without_rpm_ostrees_service_and_no_shutdown_it_is_an_error_as_before(fu):
    pc = on(fu, PC([dep("0.1.8", GOOD, booted=True), dep("0.1.9", BAD)], journal=BACK))
    fu.main(["x", "record"])
    assert fu.main(["x", "before", "uupd"]) == 0
    pc.service = False
    assert fu.main(["x", "after", "uupd"]) == 1
    assert any(prio == 3 and "CalledProcessError" in msg for prio, msg in fu.logged)
    assert ["bootc", "status", "--format=json"] not in pc.calls


def test_an_unreadable_list_skips_nothing(fu):
    pc = on(fu, PC([dep("0.1.8", GOOD, booted=True), dep("0.1.9", BAD)]))
    fu.STATE.parent.mkdir(parents=True)
    fu.STATE.write_text("{not json")
    daily_update(fu, pc, BAD, "0.1.9")
    assert pc.next_start() == BAD
    assert any(p == 4 and "cannot be read" in msg for p, msg in fu.logged)


def test_a_removal_that_does_not_work_is_reported(fu, monkeypatch):
    pc = on(fu, PC([dep("0.1.8", GOOD, booted=True), dep("0.1.9", BAD)], journal=BACK))
    fu.main(["x", "record"])
    real = pc.run
    monkeypatch.setattr(pc, "run", lambda cmd, timeout=120: "" if cmd[1:2] == ["cleanup"] else real(cmd, timeout))
    fu.run = pc.run
    assert daily_update(fu, pc, BAD, "0.1.9") == 1
    assert any(p == 3 and "could not be removed" in msg for p, msg in fu.logged)


def test_errors_never_stop_a_start_or_an_update(fu):
    def broken(cmd, timeout=120):
        raise subprocess.CalledProcessError(1, cmd)
    fu.run = broken
    for step in (["record"], ["before", "uupd"], ["after", "uupd"]):
        fu.STATE.parent.mkdir(parents=True, exist_ok=True)
        fu.STATE.write_text(json.dumps({"format": fu.FORMAT, "entries": [{"digest": BAD}]}))
        assert fu.main(["x", *step]) == 1
    assert all(p == 3 for p, _ in fu.logged) and len(fu.logged) == 3


@pytest.mark.parametrize("argv", [[], ["bogus"], ["before"], ["after"], ["record", "uupd"], ["before", "../../etc/x"], ["after", "a b"],
                                  ["before", ""], ["before", "u" * 65], ["before", "uupd", "more"], ["back", "now"], ["back-now"],
                                  ["back-now", BAD], ["back-now", "sha256:xyz", "a" * 64], ["back-now", BAD, "a" * 63], ["back-now", BAD, "a" * 64, "more"],
                                  ["back-now", BAD, *["a" * 64] * 3], ["back-now", BAD, "a" * 64 + "."], ["back-now", BAD, "a" * 64 + ".x"], ["back-now", BAD, "a" * 64 + ".0\n"],
                                  ["back-now", BAD, "a" * 64 + ".1234567"], ["put-first", "now"]])
def test_a_wrong_call_changes_nothing(fu, argv):
    fu.run = lambda cmd, timeout=120: pytest.fail(f"ran {cmd}")
    assert fu.main(["x", *argv]) == 2
    assert not fu.BEFORE.exists() and not fu.STATE.exists()


def test_both_updaters_at_once_keep_their_own_note(fu):
    """The daily update (uupd) and one started in the updater app (uupd-manual) can run at the same time. If they shared one note, the
    second "before" would note the version the first one just loaded, and both would keep it."""
    pc = on(fu, PC([dep("0.1.8", GOOD, booted=True), dep("0.1.9", BAD)], journal=BACK))
    fu.main(["x", "record"])
    assert fu.main(["x", "before", "uupd"]) == 0
    pc.update(BAD, "0.1.9")                                 # the daily update loads it ...
    assert fu.main(["x", "before", "uupd-manual"]) == 0     # ... while the updater app starts another run
    assert fu.main(["x", "after", "uupd-manual"]) == 0      # that run found it loaded already: not its doing
    assert fu.main(["x", "after", "uupd"]) == 0
    assert pc.next_start() == GOOD
    assert sorted(f.name for f in fu.BEFORE.iterdir()) == ["after.lock", "loaded-before-uupd", "loaded-before-uupd-manual",   # the lock: E-170, S-2
                                                            "update-notice.json"]           # record's note for the desktop: E-222


def test_the_priority_prefix_is_written_only_into_the_journal_itself(capfd, monkeypatch):
    """Under systemd stdout is the journal (JOURNAL_STREAM names it), and "<4>" sets the priority. Under greenboot, which logs what green.d
    prints once more, it would only stand in the text."""
    m = module()
    st = os.fstat(sys.stdout.fileno())
    monkeypatch.setenv("JOURNAL_STREAM", f"{st.st_dev}:{st.st_ino}")
    m.log(4, "a")
    monkeypatch.setenv("JOURNAL_STREAM", f"{st.st_dev}:{st.st_ino + 1}")
    m.log(4, "b")
    monkeypatch.delenv("JOURNAL_STREAM")
    m.log(4, "c")
    assert capfd.readouterr().out == "<4>a\nb\nc\n"


# --- how the image wires it in -------------------------------------------------------------------------------------------------------------------------------------------------
def test_greenboot_runs_the_hook_and_the_hook_never_fails_the_health_check():
    text = HOOK.read_text()
    assert HOOK.stat().st_mode & 0o111 and text.startswith("#!/usr/bin/bash\n") and not HOOK.name.endswith(".sh")
    assert re.search(r"^/usr/libexec/tgos/tgos-failed-updates record \|\| true$", text, re.M)
    assert SCRIPT.stat().st_mode & 0o111 and SCRIPT.read_text().startswith("#!/usr/bin/python3 -I\n")
    subprocess.run(["bash", "-n", str(HOOK)], check=True)


@pytest.mark.parametrize("dropin", DROPINS, ids=lambda p: p.parent.name)
def test_both_updaters_run_it_before_and_after_and_it_never_fails_them(dropin):
    """ "-" never fails the update; %N gives each updater its own note; After= lets greenboot note a failed version before an update that
    starts right after the start; ExecStopPost= has TimeoutStopSec= to run in, which Bazzite sets to 15 s for every unit."""
    lines = [ln for ln in dropin.read_text().splitlines() if ln and not ln.startswith("#")]
    assert lines == ["[Unit]", "After=greenboot-healthcheck.service", "After=rpm-ostreed.service", "[Service]",
                     "ExecStartPre=-/usr/libexec/tgos/tgos-failed-updates before %N",
                     "ExecStopPost=-/usr/libexec/tgos/tgos-failed-updates after %N", "Environment=UUPD_BOOTC_BINARY=/usr/libexec/tgos/tgos-ask-first-bootc",
                     "Environment=UUPD_RPMOSTREE_BINARY=/usr/libexec/tgos/tgos-ask-first-rpm-ostree", "TimeoutStopSec=180"]


def test_the_build_checks_the_script_and_the_greenboot_it_was_read_for():
    build = (REPO / "image/build/build.sh").read_text()
    assert "/usr/libexec/tgos/tgos-failed-updates /usr/bin/tgos; do" in build
    assert "bash -n /usr/lib/greenboot/green.d/50-tgos-failed-updates" in build
    m = re.search(r'gb=\$\(rpm -q --qf \'%\{VERSION\}\' greenboot\)\n\[\[ " ([0-9. ]+) " == \*" \$gb "\* \]\] \|\| \{ echo .* >&2; exit 1; \}', build)
    assert m and m.group(1).split() == ["0.16.4", "0.16.5", "0.16.6", "0.16.7"]



def test_every_file_kept_executable_is_installed_executable():
    """Final review B-1: step 3 of build.sh gave 0755 only below usr/bin and usr/libexec, so the greenboot hook, executable in git,
    was installed 0644 and greenboot never ran it. The mode each file gets comes from build.sh's own case statement, run by bash. A file
    is executable in the checkout exactly when git keeps it as 100755."""
    import subprocess
    build = (REPO / "image/build/build.sh").read_text()
    case = re.search(r'\n  case "\$f" in\n.*?\n  esac\n', build, re.S).group(0)
    # The checkout's own modes, not git: CI runs the tests as root in a container, where git refuses the runner's checkout (dubious ownership).
    root = REPO / "image/files"
    executable = sorted("./" + p.relative_to(root).as_posix() for p in root.rglob("*")
                        if not p.is_symlink() and p.is_file() and p.lstat().st_mode & 0o100)
    assert "./usr/lib/greenboot/green.d/50-tgos-failed-updates" in executable
    script = "for f in \"$@\"; do" + case + '  echo "$mode $f"; done'
    out = subprocess.run(["bash", "-c", script, "-", *executable], capture_output=True, text=True, check=True).stdout.split("\n")
    assert [ln for ln in out if ln and not ln.startswith("0755 ")] == []
    assert '[[ -x /usr/lib/greenboot/green.d/50-tgos-failed-updates ]]' in build

def test_the_words_it_looks_for_are_greenboots():
    """The words of greenboot 0.16.4 to 0.16.7 (evidence/fixes/failed-updates/greenboot-source.txt), and the journal it reads."""
    m = module()
    assert m.CAME_BACK == "FALLBACK BOOT DETECTED!" and m.GRUB_CHOSE == "GRUB kernel fallback detected"
    assert m.CAME_BACK in BACK and m.CAME_BACK not in GRUB and m.GRUB_CHOSE in GRUB and m.GRUB_CHOSE not in BACK
    assert m.JOURNAL == JOURNAL_CMD
    facts = (REPO / "evidence/fixes/failed-updates/greenboot-source.txt").read_text()
    assert facts.rstrip().endswith("all hold") and all(f"v0.16.{i} " in facts for i in (4, 5, 6, 7))


def test_the_build_check_sees_its_one_way_back_and_knows_it():
    """image/build/rollback-check.py stops the build at a command that takes a PC back or over to another image. The drop-ins only remove a
    loaded update. The program itself, since `back` (E-170, D-085), moves an older version that is in the boot menu already to the top,
    with ostree admin set-default: the check must see that (the words are in the file as one command) and let it pass only because it
    is listed as TGOS's own, and the program must do nothing else of that kind (no rollback, rebase, deploy or switch)."""
    rc = importlib.util.spec_from_loader("rollback_check", importlib.machinery.SourceFileLoader("rollback_check", str(REPO / "image/build/rollback-check.py")))
    m = importlib.util.module_from_spec(rc)
    rc.loader.exec_module(m)
    for f in DROPINS:
        assert not m.COMMAND.search(f.read_text()), f
    text = m.joined(SCRIPT.read_text())
    assert {" ".join(x.group(1).split()) for x in m.COMMAND.finditer(text)} == {"ostree admin set-default"}
    assert ("usr/libexec/tgos/tgos-failed-updates", "") in m.KNOWN
    # One quoted word is a field of bootc's status that is read, never a command: the deployment that bootc calls "rollback", which is
    # the boot menu's first entry when rollbackQueued is true (arm-next, D-135). Any other quoted word of that kind stops the test.
    source = SCRIPT.read_text()
    assert source.count('bootc_id(host.get("rollback"))') == 1
    assert not re.search(r"""["'](?:rollback|rebase|deploy|switch)["']""", source.replace('bootc_id(host.get("rollback"))', ""))




def test_an_answer_from_a_pipe_is_written_before_pkexec_runs():
    """Over ssh or into a log, stdout is a pipe, and pkexec (and back-now under it) write to the same stream: the echoed answer comes first
    (HARN-11). E-170's lab run, case 1, saw "[y/N] " followed by pkexec's error and only then "y" (lab-run-analysis.md). A real subprocess:
    capsys and monkeypatch cannot see how writes of two processes interleave."""
    code = ("import importlib.machinery as m, importlib.util as u, subprocess\n"
            f"s = u.spec_from_loader('fu', m.SourceFileLoader('fu', {str(SCRIPT)!r})); fu = u.module_from_spec(s); s.loader.exec_module(fu)\n"
            "fu.reply('Keep 0.1.8 and skip 0.1.9?')\n"
            "subprocess.run(['sh', '-c', 'echo pkexec-said >&2'])\n")
    out = subprocess.run([sys.executable, "-I", "-c", code], input="y\n", stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True).stdout
    assert out == "Keep 0.1.8 and skip 0.1.9? [y/N] y\npkexec-said\n"


def test_what_back_said_before_pkexec_comes_before_pkexecs_words():
    """back() flushes its own words right before it starts pkexec, which writes to the same stream at once (E-170's lab run, case 1)."""
    assert re.search(r'sys\.stdout\.flush\(\)[^\n]*\n    try:\n        rc = subprocess\.run\(\["pkexec"', SCRIPT.read_text())


# --- going back by choice: ujust tgos-updates back (E-170, D-085) ------------------------------------------------------------------------------------------------------------------
def ask(fu, monkeypatch, answer, root=True):
    """Answer the question; as root, `back` runs back-now itself, otherwise it would start pkexec."""
    monkeypatch.setattr("builtins.input", lambda: answer)
    monkeypatch.setattr(fu.os, "geteuid", lambda: 0 if root else 1000)


def restart(pc):
    """A restart: the first entry starts (a loaded update becomes an ordinary one, unless its finalization is locked: then it is gone)."""
    deps = [dict(d, staged=False, booted=False) for d in pc.deps if not d.get("finalization-locked")]
    deps[0]["booted"] = True
    pc.deps = deps


def acted(pc):
    """The commands that may change something (questions left out: rpm-ostree's status, systemctl, GRUB's environment listed). Whenever the order of the boot menu was changed,
    General mode's entries were written anew after that, and are not listed here."""
    turned = [n for n, c in enumerate(pc.calls) if c[:3] == ["ostree", "admin", "set-default"]]
    anew = [n for n, c in enumerate(pc.calls) if c[:3] == ["/usr/bin/tgos", "bootentries", "regenerate"]]
    assert len(turned) == len(anew) and all(a < b for a, b in zip(turned, anew)), pc.calls
    return [c for c in pc.calls if c[:3] != ["rpm-ostree", "status", "--json"] and c[0] not in ("systemctl", "/usr/bin/tgos")
            and c != ["grub2-editenv", "/boot/grub2/grubenv", "list"]]


def by(fu):
    return [(e["digest"], e.get("by")) for e in fu.load()]


def test_back_in_the_version_that_causes_trouble_starts_the_previous_one_and_updates_skip_only_that_one(fu, monkeypatch, capsys):
    pc = on(fu, PC([dep(v("0.1.9"), BAD, booted=True), dep(v("0.1.8"), GOOD)]))
    ask(fu, monkeypatch, "y")
    assert fu.main(["x", "back"]) == 0
    out = capsys.readouterr().out
    assert "You run version 45.20261207-tgos.0.1.9" in out and "The older version 45.20261207-tgos.0.1.8" in out
    assert "back makes 0.1.8 start from the next restart on, and updates do not load 0.1.9 again" in out and "Keep 0.1.8 and skip 0.1.9? [y/N]" in out
    assert "Restart the computer now" in out and "a Wi-Fi network saved for all users" in out and "run in 0.1.8: sudo bootc upgrade" in out
    assert acted(pc) == [["ostree", "admin", "set-default", "1"]] and pc.next_start() == GOOD
    e = fu.load()[0]
    assert by(fu) == [(BAD, "user")] and e["version"] == v("0.1.9") and e["came_back_to"] == v("0.1.8")
    restart(pc)
    fu.main(["x", "record"])                                # the healthy start of 0.1.8 does not end the skip
    assert listed(fu) == [BAD]
    for _day in range(2):                                   # the registry still offers 0.1.9
        daily_update(fu, pc, BAD, v("0.1.9"))
        assert pc.next_start() == GOOD and not any(d.get("staged") for d in pc.deps) and len(pc.deps) == 2
    assert any("left with `ujust tgos-updates back`" in msg and "removed again" in msg for _, msg in fu.logged)
    daily_update(fu, pc, NEXT, v("0.1.10"))                 # and the next version comes as usual
    assert pc.next_start() == NEXT


def test_without_back_a_choice_in_the_boot_menu_is_undone_by_the_next_update(fu):
    """The older entry chosen in the boot menu on a later start: greenboot notes nothing, and the daily update loads the newer version for the
    next start again. (On the first start after an update greenboot makes the choice permanent: see the GRUB case below.)"""
    pc = on(fu, PC([dep(v("0.1.9"), BAD), dep(v("0.1.8"), GOOD, booted=True)]))
    fu.main(["x", "record"])
    daily_update(fu, pc, BAD, v("0.1.9"))
    assert pc.next_start() == BAD and listed(fu) == []


def test_back_in_the_older_version_started_from_the_boot_menu_keeps_it_without_a_restart(fu, monkeypatch, capsys):
    pc = on(fu, PC([dep(v("0.1.9"), BAD), dep(v("0.1.8"), GOOD, booted=True)]))
    ask(fu, monkeypatch, "yes")
    assert fu.main(["x", "back"]) == 0
    out = capsys.readouterr().out
    assert "You run version 45.20261207-tgos.0.1.8" in out and "The newer version 45.20261207-tgos.0.1.9 (" in out and "is in the boot menu too" in out
    assert "no restart is needed" in out and "Restart the computer" not in out
    assert acted(pc) == [["ostree", "admin", "set-default", "1"]] and pc.next_start() == GOOD and by(fu) == [(BAD, "user")]
    assert [d["version"] for d in pc.deps] == [v("0.1.8"), v("0.1.9")]    # 0.1.9 stays in the boot menu
    daily_update(fu, pc, BAD, v("0.1.9"))
    assert pc.next_start() == GOOD


@pytest.mark.parametrize("journal, before", [(GRUB, []), (BACK, [BAD]), (NORMAL, [])], ids=["grub-fallback", "greenboot-took-it-back", "hold-or-rollback"])
def test_back_in_the_older_version_that_starts_next_already_never_goes_forward(fu, monkeypatch, capsys, journal, before):
    """Independent review, R-1: the running version starts next, and the newer one is the other entry. That is the state after greenboot's
    way back, after a choice of the older entry on the first start after an update (greenboot makes it permanent), after `hold` in the
    older version, or after a rollback and a restart. back keeps the running version and skips the newer one; it moves nothing."""
    pc = on(fu, PC([dep(v("0.1.8"), GOOD, booted=True), dep(v("0.1.9"), BAD)], journal=journal))
    fu.main(["x", "record"])
    assert listed(fu) == before
    ask(fu, monkeypatch, "y")
    assert fu.main(["x", "back"]) == 0
    out = capsys.readouterr().out
    assert "Keep 0.1.8 and skip 0.1.9?" in out and "no restart is needed" in out
    assert acted(pc) == [JOURNAL_CMD] and pc.next_start() == GOOD and by(fu) == [(BAD, "user")]


def test_back_again_says_it_is_done_and_never_turns_around(fu, monkeypatch, capsys):
    pc = on(fu, PC([dep(v("0.1.9"), BAD, booted=True), dep(v("0.1.8"), GOOD)]))
    ask(fu, monkeypatch, "y")
    fu.main(["x", "back"])
    capsys.readouterr()
    for step in ("before the restart", "after the restart"):
        pc.calls.clear()
        ask(fu, monkeypatch, "")                            # no question is asked now
        assert fu.main(["x", "back"]) == 0, step
        out = capsys.readouterr().out
        assert out.startswith("Already done: 45.20261207-tgos.0.1.8") and ("Restart the computer now" in out) is (step == "before the restart"), out
        assert acted(pc) == [] and pc.next_start() == GOOD and by(fu) == [(BAD, "user")]
        restart(pc)


def test_a_later_version_on_an_older_base_is_still_the_newer_one(fu, monkeypatch, capsys):
    """Independent review, R-2: the TGOS number decides, not the Bazzite base, and 0.1.10 comes after 0.1.9."""
    pc = on(fu, PC([dep(v("0.1.10", "20261125"), NEXT), dep(v("0.1.9"), BAD, booted=True)]))
    ask(fu, monkeypatch, "y")
    assert fu.main(["x", "back"]) == 0
    assert "Keep 0.1.9 and skip 0.1.10?" in capsys.readouterr().out
    assert pc.next_start() == BAD and listed(fu) == [NEXT]


def test_a_loaded_copy_of_the_version_left_goes_and_nothing_else(fu, monkeypatch, capsys):
    """The daily update ran in the older version and loaded the newer one again. rpm-ostree's cleanup would remove 0.1.9 from the boot menu
    too (review R-3); ostree drops only the loaded copy when 0.1.8 is put first."""
    pc = on(fu, PC([dep(v("0.1.9"), BAD, staged=True, checksum="c" * 64), dep(v("0.1.9"), BAD), dep(v("0.1.8"), GOOD, booted=True)]))
    ask(fu, monkeypatch, "y")
    assert fu.main(["x", "back"]) == 0
    assert "A copy of 0.1.9 that is loaded for the next start is removed" in capsys.readouterr().out
    assert acted(pc) == [["ostree", "admin", "set-default", "2"]]
    assert [(d["version"], d["checksum"]) for d in pc.deps] == [(v("0.1.8"), "a" * 64), (v("0.1.9"), "b" * 64)] and listed(fu) == [BAD]


def test_a_loaded_copy_after_a_queued_rollback_never_takes_the_older_version_with_it(fu, monkeypatch, capsys):
    """Review R-3: 0.1.8 starts next (a rollback, or back without a restart), 0.1.9 runs, and a copy of 0.1.9 is loaded. rpm-ostree's cleanup
    would remove 0.1.8 as well, leaving only the bad version."""
    pc = on(fu, PC([dep(v("0.1.9"), BAD, staged=True, checksum="c" * 64), dep(v("0.1.8"), GOOD), dep(v("0.1.9"), BAD, booted=True)]))
    ask(fu, monkeypatch, "y")
    assert fu.main(["x", "back"]) == 0
    assert acted(pc) == [["ostree", "admin", "set-default", "1"]]
    assert [d["version"] for d in pc.deps] == [v("0.1.8"), v("0.1.9")] and pc.next_start() == GOOD and listed(fu) == [BAD]


def test_the_daily_update_after_back_without_a_restart_keeps_the_older_version(fu, monkeypatch):
    """Review R-3, the updater's side: back in 0.1.9 without a restart, then an update on the rpm-ostree path loads a copy of 0.1.9 (new
    layered packages). Removing it must not remove 0.1.8, which starts next."""
    pc = on(fu, PC([dep(v("0.1.9"), BAD, booted=True), dep(v("0.1.8"), GOOD)]))
    ask(fu, monkeypatch, "y")
    fu.main(["x", "back"])
    assert fu.main(["x", "before", "uupd"]) == 0
    pc.deps = [dep(v("0.1.9"), BAD, staged=True, checksum="c" * 64)] + pc.deps
    assert fu.main(["x", "after", "uupd"]) == 0
    assert [d["version"] for d in pc.deps] == [v("0.1.8"), v("0.1.9")] and pc.next_start() == GOOD
    assert ["rpm-ostree", "cleanup", "--pending"] not in pc.calls


@pytest.mark.parametrize("deps, says", [
    ([dep(v("0.1.9"), BAD, booted=True)], "no other version in the boot menu"),
    ([dep(v("0.1.9"), BAD, booted=True), dep(v("0.1.9"), BAD, checksum="d" * 64)], "no other version in the boot menu"),
    ([dep(v("0.1.9"), BAD, checksum="d" * 64), dep(v("0.1.9"), BAD, booted=True)], "The next start runs 0.1.9 with other packages or kernel parameters than now."),
    ([dep(v("0.1.10"), NEXT, staged=True), dep(v("0.1.9"), BAD, booted=True), dep(v("0.1.8"), GOOD)], "An update is loaded for the next start: 45.20261207-tgos.0.1.10"),
    ([dep(v("0.1.9"), BAD, booted=True), dep(v("0.1.9"), NEXT)], "cannot be told"),                 # two developer builds of one version
    ([dep(v("0.1.9"), BAD, booted=True), dep("45.20261207", NEXT)], "cannot be told"),                # stock Bazzite in the boot menu
    ([dep(v("0.1.9"), "", booted=True), dep(v("0.1.8"), GOOD)], "not a container image with a digest"),
    ([dep(v("0.1.9"), BAD), dep(v("0.1.8"), GOOD)], "no running version"),
])
def test_back_changes_nothing_where_it_cannot_tell_what_to_do(fu, monkeypatch, capsys, deps, says):
    pc = on(fu, PC(deps))
    ask(fu, monkeypatch, "y")
    assert fu.main(["x", "back"]) == 1
    out = capsys.readouterr().out
    assert says in out and "Nothing changed" in out, out
    assert acted(pc) == [] and not fu.STATE.exists()


def test_back_never_goes_to_a_version_that_is_skipped_itself(fu, monkeypatch, capsys):
    pc = on(fu, PC([dep(v("0.1.9"), BAD, booted=True), dep(v("0.1.8"), GOOD)]))
    fu.save([{"digest": GOOD, "by": "user"}])
    ask(fu, monkeypatch, "y")
    assert fu.main(["x", "back"]) == 1
    assert "is itself on this PC's list" in capsys.readouterr().out and acted(pc) == [] and pc.next_start() == BAD


def test_back_waits_while_rpm_ostree_works(fu, monkeypatch, capsys):
    """Review R-4: an update loaded while back-now runs would move the index that set-default takes. back refuses while rpm-ostree works,
    and back-now reads the status again right before the call."""
    pc = on(fu, PC([dep(v("0.1.9"), BAD, booted=True), dep(v("0.1.8"), GOOD)]))
    pc.busy = True
    ask(fu, monkeypatch, "y")
    assert fu.main(["x", "back"]) == 1 and "An update is running right now" in capsys.readouterr().out
    keep = on(fu, PC([dep(v("0.1.8"), GOOD, booted=True), dep(v("0.1.9"), BAD)]))    # also where nothing would move: no question, no list
    keep.busy = True
    assert fu.main(["x", "back"]) == 1
    out = capsys.readouterr().out
    assert "An update is running right now" in out and "Keep" not in out
    assert not fu.STATE.exists()
    on(fu, pc)
    pc.busy = False
    real = pc.run
    calls = {"n": 0}

    def busy_on_the_second_look(cmd, timeout=120):
        if cmd[:3] == ["rpm-ostree", "status", "--json"]:
            calls["n"] += 1
            pc.busy = calls["n"] >= 2
        return real(cmd, timeout)
    fu.run = busy_on_the_second_look
    assert fu.main(["x", "back-now", BAD, "a" * 64 + ".0"]) == 1
    assert "An update is running right now" in capsys.readouterr().out and acted(pc) == [] and not fu.STATE.exists()


@pytest.mark.parametrize("answer", ["", "n", "no", "\x04"])
def test_back_asks_first_and_a_no_changes_nothing(fu, monkeypatch, capsys, answer):
    pc = on(fu, PC([dep(v("0.1.9"), BAD, booted=True), dep(v("0.1.8"), GOOD)]))
    ask(fu, monkeypatch, answer)
    assert fu.main(["x", "back"]) == 1
    assert capsys.readouterr().out.rstrip().endswith("Nothing changed.")
    assert pc.next_start() == BAD and not fu.STATE.exists() and acted(pc) == []


def test_a_closed_input_counts_as_no(fu, monkeypatch):
    pc = on(fu, PC([dep(v("0.1.9"), BAD, booted=True), dep(v("0.1.8"), GOOD)]))
    monkeypatch.setattr(fu.os, "geteuid", lambda: 0)

    def closed():
        raise EOFError
    monkeypatch.setattr("builtins.input", closed)
    assert fu.main(["x", "back"]) == 1 and pc.next_start() == BAD and not fu.STATE.exists()


def test_back_as_a_person_runs_the_root_part_through_pkexec_with_both_versions(fu, monkeypatch):
    pc = on(fu, PC([dep(v("0.1.9"), BAD, booted=True), dep(v("0.1.8"), GOOD)]))
    ask(fu, monkeypatch, "y", root=False)
    seen = []

    def pkexec(cmd, env=None, check=False):
        seen.append((cmd, env.get("SHELL")))
        monkeypatch.setattr(fu.os, "geteuid", lambda: 0)   # what pkexec does after the password
        return subprocess.CompletedProcess(cmd, fu.main(cmd[1:]))
    monkeypatch.setattr(fu.subprocess, "run", pkexec)
    assert fu.main(["x", "back"]) == 0
    assert seen == [(["pkexec", "/usr/libexec/tgos/tgos-failed-updates", "back-now", BAD, "a" * 64 + ".0"], "/usr/bin/bash")]
    assert pc.next_start() == GOOD and listed(fu) == [BAD]


@pytest.mark.parametrize("rc, says", [(126, "You closed the password window, so nothing was changed."), (127, "The system didn't allow it, so nothing was changed.")])
def test_a_refused_permission_is_said_plainly(fu, monkeypatch, capsys, rc, says):
    pc = on(fu, PC([dep(v("0.1.9"), BAD, booted=True), dep(v("0.1.8"), GOOD)]))
    ask(fu, monkeypatch, "y", root=False)
    monkeypatch.setattr(fu.subprocess, "run", lambda cmd, env=None, check=False: subprocess.CompletedProcess(cmd, rc))
    assert fu.main(["x", "back"]) == rc
    out = capsys.readouterr().out
    assert says in out and pc.next_start() == BAD


def test_the_root_part_needs_root_and_the_same_versions_as_the_question(fu, monkeypatch, capsys):
    pc = on(fu, PC([dep(v("0.1.9"), BAD, booted=True), dep(v("0.1.8"), GOOD)]))
    monkeypatch.setattr(fu.os, "geteuid", lambda: 1000)
    assert fu.main(["x", "back-now", BAD, "a" * 64 + ".0"]) == 2 and pc.calls == []
    monkeypatch.setattr(fu.os, "geteuid", lambda: 0)
    for args in ([NEXT, "a" * 64 + ".0"], [BAD, "c" * 64 + ".0"], [GOOD, "b" * 64 + ".0"], [BAD, "a" * 64 + ".1"], [BAD, "a" * 64]):     # another version left, another one to start, its twin, or a commit without the serial
        assert fu.main(["x", "back-now", *args]) == 1
        assert "changed since the question" in capsys.readouterr().out
    assert pc.next_start() == BAD and not fu.STATE.exists()
    assert fu.main(["x", "back-now", BAD, "a" * 64 + ".0"]) == 0 and pc.next_start() == GOOD


@pytest.mark.parametrize("ostree", ["does nothing", "fails", "keeps the copy"])
def test_a_set_default_that_does_not_take_is_not_called_done(fu, monkeypatch, capsys, ostree):
    staged = ostree == "keeps the copy"
    pc = on(fu, PC(([dep(v("0.1.9"), BAD, staged=True, checksum="c" * 64)] if staged else []) + [dep(v("0.1.9"), BAD), dep(v("0.1.8"), GOOD, booted=True)]))
    real = pc.run

    def broken(cmd, timeout=120):
        if cmd[0] == "ostree":
            if ostree == "fails":
                raise subprocess.CalledProcessError(1, cmd, "", "error: No space left on device\n")
            if staged:                                      # moved, but the loaded copy is still there
                pc.deps = [pc.deps[0], pc.deps[2], pc.deps[1]]
            return ""
        return real(cmd, timeout)
    fu.run = broken
    ask(fu, monkeypatch, "y")
    assert fu.main(["x", "back"]) == 1
    out = capsys.readouterr().out
    assert ("couldn't change the order of the boot menu (error: No space left on device)" in out) is (ostree == "fails") and "Done" not in out and not fu.STATE.exists(), out
    assert ("couldn't be made the next start" in out) is (ostree != "fails"), out
    assert ("The next start runs the loaded 45.20261207-tgos.0.1.9" if staged else "The next start runs 45.20261207-tgos.0.1.9") in out, out
    assert ("isn't loaded anymore" in out) is ("Run it again." in out) is (ostree == "does nothing"), out            # not beside "runs the loaded ..."


@pytest.mark.parametrize("other", [{"checksum": "d" * 64}, {"serial": 1}], ids=["a package", "a kernel parameter"])
def test_the_older_version_is_put_first_by_its_own_entry(fu, monkeypatch, other):
    """The running 0.1.8 and another entry of 0.1.8 before it: the running one goes first. A package gives the other entry a commit of its own; a
    kernel parameter only the next serial (evidence/fixes/keep-version/rehearsal.txt, case 3; D-376)."""
    pc = on(fu, PC([dep(v("0.1.9"), BAD), dep(v("0.1.8"), GOOD) | other, dep(v("0.1.8"), GOOD, booted=True)]))
    ask(fu, monkeypatch, "y")
    assert fu.main(["x", "back"]) == 0
    assert acted(pc) == [["ostree", "admin", "set-default", "2"]] and pc.deps[0]["booted"] is True


def test_the_previous_version_is_found_behind_other_kernel_parameters(fu, monkeypatch):
    pc = on(fu, PC([dep(v("0.1.9"), BAD, booted=True), dep(v("0.1.9"), BAD, checksum="d" * 64), dep(v("0.1.8"), GOOD)]))
    ask(fu, monkeypatch, "y")
    assert fu.main(["x", "back"]) == 0
    assert acted(pc) == [["ostree", "admin", "set-default", "2"]] and pc.next_start() == GOOD


def test_a_listed_version_with_a_loaded_copy_is_not_already_done(fu, monkeypatch, capsys):
    pc = on(fu, PC([dep(v("0.1.9"), BAD, staged=True, checksum="c" * 64), dep(v("0.1.8"), GOOD, booted=True), dep(v("0.1.9"), BAD)]))
    fu.save([{"digest": BAD, "by": "user"}])
    ask(fu, monkeypatch, "y")
    assert fu.main(["x", "back"]) == 0
    assert "Already done" not in capsys.readouterr().out and not any(d.get("staged") for d in pc.deps) and pc.next_start() == GOOD


def test_a_list_that_cannot_be_written_is_said_plainly(fu, monkeypatch, capsys):
    pc = on(fu, PC([dep(v("0.1.9"), BAD, booted=True), dep(v("0.1.8"), GOOD)]))
    ask(fu, monkeypatch, "y")

    def full(entries):
        raise OSError(28, "No space left on device")
    monkeypatch.setattr(fu, "save", full)
    assert fu.main(["x", "back"]) == 1
    out = capsys.readouterr().out
    assert "the list of skipped versions couldn't be written" in out and "ujust tgos-updates hold" in out and pc.next_start() == GOOD


def test_a_version_left_by_choice_stays_skipped_when_started_once_from_the_boot_menu(fu, monkeypatch):
    on(fu, PC([dep(v("0.1.9"), BAD, booted=True), dep(v("0.1.8"), GOOD)]))
    ask(fu, monkeypatch, "y")
    fu.main(["x", "back"])
    on(fu, PC([dep(v("0.1.8"), GOOD), dep(v("0.1.9"), BAD, booted=True)]))        # chosen once in the boot menu
    fu.main(["x", "record"])
    assert listed(fu) == [BAD]
    assert any(p == 6 and "started from the boot menu; updates still skip it" in msg for p, msg in fu.logged)
    on(fu, PC([dep(v("0.1.9"), BAD, booted=True), dep(v("0.1.8"), GOOD)]))        # loaded again by hand, and it starts as the next start
    fu.main(["x", "record"])
    assert listed(fu) == []


def test_a_version_greenboot_noted_comes_off_when_started_healthy_from_the_boot_menu(fu):
    """D-036's rule for greenboot's own entries stays as it was: any healthy start ends the skip."""
    on(fu, PC([dep(v("0.1.8"), GOOD, booted=True), dep(v("0.1.9"), BAD)], journal=BACK))
    fu.main(["x", "record"])
    on(fu, PC([dep(v("0.1.8"), GOOD), dep(v("0.1.9"), BAD, booted=True)]))
    fu.main(["x", "record"])
    assert listed(fu) == []


def test_a_person_who_cannot_read_the_list_is_still_asked_and_sees_no_journal_words(fu, monkeypatch, capsys):
    """/var/lib/tgos is 0700 once `tgos attest` made it. The person's part then cannot tell that the version is listed already; root's part
    reads the list itself."""
    pc = on(fu, PC([dep(v("0.1.8"), GOOD), dep(v("0.1.9"), BAD, booted=True)]))
    fu.save([{"digest": BAD, "by": "user", "failed_at": "2026-12-15T10:00:00Z"}])
    real = fu.STATE.read_text
    as_person = {"on": True}

    class Locked(type(fu.STATE)):
        def read_text(self, *a, **k):
            if as_person["on"]:
                raise PermissionError(13, "Permission denied", str(self))
            return real(*a, **k)
    monkeypatch.setattr(fu, "STATE", Locked(fu.STATE))
    ask(fu, monkeypatch, "y", root=False)

    def pkexec(cmd, env=None, check=False):
        as_person["on"] = False
        monkeypatch.setattr(fu.os, "geteuid", lambda: 0)
        return subprocess.CompletedProcess(cmd, fu.main(cmd[1:]))
    monkeypatch.setattr(fu.subprocess, "run", pkexec)
    assert fu.main(["x", "back"]) == 0
    out = capsys.readouterr().out
    assert "Keep 0.1.8 and skip 0.1.9? [y/N]" in out and "cannot be read" not in out and fu.logged == []
    assert listed(fu) == [BAD] and pc.next_start() == GOOD



# --- the second review (S-1 to S-8) ------------------------------------------------------------------------------------------------------------------------------------------------
@pytest.mark.parametrize("unit", ["uupd.service", "uupd-manual.service", "bootc-fetch-apply-updates.service"])
def test_back_waits_while_an_updater_runs_also_without_rpm_ostree(fu, monkeypatch, capsys, unit):
    """Review S-1: bootc's update, the usual path, is no rpm-ostree transaction, but it holds ostree's lock; set-default would wait for it
    and then use an index from before it."""
    pc = on(fu, PC([dep(v("0.1.9"), BAD, booted=True), dep(v("0.1.8"), GOOD)]))
    pc.units = {unit}
    ask(fu, monkeypatch, "y")
    assert fu.main(["x", "back"]) == 1
    assert "An update is running right now" in capsys.readouterr().out and acted(pc) == [] and not fu.STATE.exists()


def test_the_second_look_plans_again_and_an_update_loaded_in_between_stops_it(fu, monkeypatch, capsys):
    """Review S-1b: an update loaded between back-now's first and second look would be dropped by the move."""
    pc = on(fu, PC([dep(v("0.1.9"), BAD, booted=True), dep(v("0.1.8"), GOOD)]))
    real = pc.run
    looks = {"n": 0}

    def loads_on_the_second_look(cmd, timeout=120):
        if cmd[:3] == ["rpm-ostree", "status", "--json"]:
            looks["n"] += 1
            if looks["n"] == 2:
                pc.update(NEXT, v("0.1.10"))
        return real(cmd, timeout)
    fu.run = loads_on_the_second_look
    monkeypatch.setattr(fu.os, "geteuid", lambda: 0)
    assert fu.main(["x", "back-now", BAD, "a" * 64 + ".0"]) == 1
    assert "An update is loaded for the next start: 45.20261207-tgos.0.1.10" in capsys.readouterr().out
    assert acted(pc) == [] and pc.next_start() == NEXT and not fu.STATE.exists()


def test_the_older_entry_gone_between_the_two_looks_is_said_plainly(fu, monkeypatch, capsys):
    """Review S-5 N2: no StopIteration for the person."""
    pc = on(fu, PC([dep(v("0.1.9"), BAD, booted=True), dep(v("0.1.8"), GOOD)]))
    real = pc.run
    looks = {"n": 0}

    def gone_on_the_second_look(cmd, timeout=120):
        if cmd[:3] == ["rpm-ostree", "status", "--json"]:
            looks["n"] += 1
            if looks["n"] == 2:
                pc.deps = pc.deps[:1]
        return real(cmd, timeout)
    fu.run = gone_on_the_second_look
    monkeypatch.setattr(fu.os, "geteuid", lambda: 0)
    assert fu.main(["x", "back-now", BAD, "a" * 64 + ".0"]) == 1
    out = capsys.readouterr().out
    assert "no other version in the boot menu" in out and "StopIteration" not in out and acted(pc) == []


def test_a_set_default_that_runs_out_of_time_is_said_with_what_starts_next(fu, monkeypatch, capsys):
    """Review S-5 N3 and S-6."""
    pc = on(fu, PC([dep(v("0.1.9"), BAD, booted=True), dep(v("0.1.8"), GOOD)]))
    real = pc.run

    def slow(cmd, timeout=120):
        if cmd[0] == "ostree":
            raise subprocess.TimeoutExpired(cmd, timeout)
        return real(cmd, timeout)
    fu.run = slow
    ask(fu, monkeypatch, "y")
    assert fu.main(["x", "back"]) == 1
    out = capsys.readouterr().out
    assert "couldn't change the order of the boot menu (TimeoutExpired(" in out and "The next start runs 45.20261207-tgos.0.1.9" in out
    assert "back-now:" not in out and not fu.STATE.exists()


def test_two_updaters_that_stop_together_do_not_undo_back(fu, monkeypatch):
    """Review S-2: both `after` runs read the status before either acts. The cleanup did nothing the second time; the move would move
    another entry. drop_loaded() reads the status itself, right before, and does nothing without a loaded update."""
    pc = on(fu, PC([dep(v("0.1.9"), BAD, booted=True), dep(v("0.1.8"), GOOD)]))
    ask(fu, monkeypatch, "y")
    fu.main(["x", "back"])
    for unit in ("uupd", "uupd-manual"):
        assert fu.main(["x", "before", unit]) == 0
    pc.deps = [dep(v("0.1.9"), BAD, staged=True, checksum="c" * 64)] + pc.deps
    snapshot = json.loads(json.dumps(pc.deps))
    monkeypatch.setattr(fu, "settled", lambda patient=True: json.loads(json.dumps(snapshot)))
    for unit in ("uupd", "uupd-manual"):
        assert fu.main(["x", "after", unit]) == 0
    assert [d["version"] for d in pc.deps] == [v("0.1.8"), v("0.1.9")] and pc.next_start() == GOOD


@pytest.mark.parametrize("good_ref, bad_ref", [
    ("ostree-image-signed:docker://ghcr.io/mattgrass2001-bit/tgos:0.1.8", REF),            # a held version: no later version would come
    (REF, "ostree-image-signed:docker://ghcr.io/mattgrass2001-bit/tgos-dev:latest"),        # off the developer builds without a word
    (REF, "ostree-image-signed:docker://ghcr.io/mattgrass2001-bit/tgos-nvidia-open:stable"),  # the other image: its 0.1.9 has another digest
], ids=["held", "dev", "nvidia"])
def test_back_never_changes_the_address_updates_come_from(fu, monkeypatch, capsys, good_ref, bad_ref):
    """Review S-3: going back to a deployment that follows another address changes what every later update loads."""
    good, bad = dep(v("0.1.8"), GOOD), dep(v("0.1.9"), BAD, booted=True)
    good["container-image-reference"], bad["container-image-reference"] = good_ref, bad_ref
    pc = on(fu, PC([bad, good]))
    ask(fu, monkeypatch, "y")
    assert fu.main(["x", "back"]) == 1
    out = capsys.readouterr().out
    assert "The two versions follow different addresses" in out and "Nothing changed" in out and "Updates go on" not in out
    assert acted(pc) == [] and not fu.STATE.exists()


def test_a_person_s_skip_survives_an_update_that_could_not_be_checked_at_a_shutdown(fu, monkeypatch):
    """Review S-4: on the bootc path a shutdown during the update can let the listed version start once more (KI-55). For a version that a
    person left, a healthy start as the next start would end the skip; the note of the unchecked update keeps it."""
    pc = on(fu, PC([dep(v("0.1.9"), BAD, booted=True), dep(v("0.1.8"), GOOD)]))
    ask(fu, monkeypatch, "y")
    fu.main(["x", "back"])
    restart(pc)
    fu.main(["x", "record"])
    assert fu.main(["x", "before", "uupd"]) == 0
    pc.update(BAD, v("0.1.9"))                              # bootc loaded it, then the PC shuts down
    pc.state, pc.service, pc.bootc = "stopping", False, False   # and bootc cannot tell either (E-173)
    assert fu.main(["x", "after", "uupd"]) == 0
    assert any("a version left with `ujust tgos-updates back` stays on the list" in msg for _, msg in fu.logged)
    pc.state, pc.service = "running", True
    restart(pc)                                             # ostree wrote it into the boot menu: 0.1.9 starts
    fu.main(["x", "record"])
    assert listed(fu) == [BAD] and any("could not be checked; updates still skip it" in msg for _, msg in fu.logged)
    fu.main(["x", "record"])                                # the note is used once: a later start as the next start ends the skip as before
    assert listed(fu) == []


def test_back_goes_to_the_next_older_version_not_the_oldest(fu, monkeypatch):
    """Review S-5 N1."""
    pc = on(fu, PC([dep(v("0.1.9"), BAD, booted=True), dep(v("0.1.8"), GOOD), dep(v("0.1.7"), NEXT)]))
    ask(fu, monkeypatch, "y")
    assert fu.main(["x", "back"]) == 0
    assert acted(pc) == [["ostree", "admin", "set-default", "1"]] and pc.next_start() == GOOD


@pytest.mark.parametrize("other", ["45.20261207-tgos.0.1.8.1", "45.20261207-tgos.0.1.8-rc1", "45.20261207-TGOS.0.1.8"])
def test_only_tgos_own_version_numbers_count(fu, monkeypatch, capsys, other):
    """Review S-5 N4: a number that is not exactly TGOS's three parts cannot be compared."""
    pc = on(fu, PC([dep(v("0.1.9"), BAD, booted=True), dep(other, GOOD)]))
    ask(fu, monkeypatch, "y")
    assert fu.main(["x", "back"]) == 1 and "cannot be told" in capsys.readouterr().out and acted(pc) == []


def test_a_loaded_change_of_the_kept_version_is_not_called_an_update(fu, monkeypatch, capsys):
    """Review S-7: after `ujust tgos-restore-parameters`, for example."""
    pc = on(fu, PC([dep(v("0.1.8"), GOOD, staged=True, checksum="e" * 64), dep(v("0.1.8"), GOOD, booted=True), dep(v("0.1.9"), BAD)]))
    ask(fu, monkeypatch, "y")
    assert fu.main(["x", "back"]) == 1
    out = capsys.readouterr().out
    assert "A change of 0.1.8 is loaded for the next start" in out and "An update is loaded" not in out and acted(pc) == []


def test_the_second_look_wants_the_same_plan(fu, monkeypatch, capsys):
    """Between the looks the older version became the next start some other way (`hold`, for example): not what was asked, so nothing."""
    pc = on(fu, PC([dep(v("0.1.9"), BAD, booted=True), dep(v("0.1.8"), GOOD)]))
    real = pc.run
    looks = {"n": 0}

    def reordered_on_the_second_look(cmd, timeout=120):
        if cmd[:3] == ["rpm-ostree", "status", "--json"]:
            looks["n"] += 1
            if looks["n"] == 2:
                pc.deps = [pc.deps[1], pc.deps[0]]
        return real(cmd, timeout)
    fu.run = reordered_on_the_second_look
    monkeypatch.setattr(fu.os, "geteuid", lambda: 0)
    assert fu.main(["x", "back-now", BAD, "a" * 64 + ".0"]) == 1
    assert "changed since the question" in capsys.readouterr().out and acted(pc) == [] and not fu.STATE.exists()


def test_one_after_at_a_time(fu, monkeypatch):
    """Review S-2: `after` holds an exclusive lock while it looks and acts, so that the daily update and the updater app take turns."""
    import fcntl
    on(fu, PC([dep(v("0.1.8"), GOOD, booted=True), dep(v("0.1.9"), BAD)]))
    fu.save([{"digest": BAD}])
    held = []

    def inside(unit, entries):
        with open(fu.BEFORE / fu.LOCK, "w") as other:
            try:
                fcntl.flock(other, fcntl.LOCK_EX | fcntl.LOCK_NB)
                held.append(False)
            except BlockingIOError:
                held.append(True)
        return 0
    monkeypatch.setattr(fu, "after_locked", inside)
    assert fu.main(["x", "after", "uupd"]) == 0 and held == [True]


def test_an_updater_state_that_cannot_be_read_counts_as_running(fu, monkeypatch, capsys):
    pc = on(fu, PC([dep(v("0.1.9"), BAD, booted=True), dep(v("0.1.8"), GOOD)]))
    real = pc.ask

    def no_systemctl(cmd, timeout=10):
        if cmd[:2] == ["systemctl", "is-active"]:
            raise FileNotFoundError(2, "No such file or directory", "systemctl")
        return real(cmd, timeout)
    fu.ask = no_systemctl
    ask(fu, monkeypatch, "y")
    assert fu.main(["x", "back"]) == 1 and "An update is running right now" in capsys.readouterr().out and acted(pc) == []


# --- the VM test of back (lab/updates-back-test.sh) ------------------------------------------------------------------------------------------------------------------------------
LAB = REPO / "lab/updates-back-test.sh"
LAB_VERSIONS = {"VA": v("0.1.8"), "VB": v("0.1.9"), "VC": v("0.1.10"), "SA": "0.1.8", "SB": "0.1.9", "SC": "0.1.10"}   # its versions, as the
# stand-in's: older, newer, and the one that fails its health check (case 8)


def lab_words(text: str) -> list[tuple[int, str, list[str], list[str]]]:
    """What the VM test judges by the program's words: for each command whose output it keeps (`o=$(...)`) and then checks with lines
    `prog "$o" "WORDS" "WHAT"`, its case, its kind (back or journal), those words, and the words that its lines `lacks "$o" ...` must not
    find, with the stand-in's versions put in."""
    found, case = [], None
    for line in text.splitlines():
        m = re.match(r'step "case (\d+):', line)
        case = int(m[1]) if m else case
        m = re.match(r"\s*o=\$\((\w+)", line)
        if m:
            found.append([case, m[1], [], []])
        m = re.match(r'\s*(prog|lacks) "\$o" "((?:[^"\\]|\\.)*)" "', line)
        if m:
            assert case is not None and found, line
            words = re.sub(r"\$\{?(VA|VB|VC|SA|SB|SC)\}?", lambda x: LAB_VERSIONS[x[1]], re.sub(r"\\(.)", r"\1", m[2]))
            assert "$" not in words, line
            found[-1][2 if m[1] == "prog" else 3].append(words)
    return [(c, kind, ws, no) for c, kind, ws, no in found if ws]


def from_the_menu(pc, digest):
    """A start of the entry with DIGEST from the boot menu: it runs once, and the order of the boot menu stays."""
    pc.deps = [dict(d, booted=d["container-image-reference-digest"] == digest) for d in pc.deps if not d.get("staged")]


def run_the_lab_cases(fu, monkeypatch, capsys) -> list[tuple[int, str, str]]:
    """The eight cases of lab/updates-back-test.sh, in its order, with the stand-in: (case, kind, what the program said) for each command of the
    VM test that is judged by the program's words: what `back` printed, or what went into the journal since the last such look."""
    said = []

    def back(case, answer=None, root=True, rc=0):
        if answer is not None:
            ask(fu, monkeypatch, answer, root)
        assert fu.main(["x", "back"]) == rc
        said.append((case, "back", capsys.readouterr().out))

    def journal(case, kind="journal"):
        said.append((case, kind, "".join(msg + "\n" for _, msg in fu.logged)))

    def since_now():
        fu.logged.clear()
        capsys.readouterr()
    pc = on(fu, PC([dep(v("0.1.9"), BAD, booted=True), dep(v("0.1.8"), GOOD)]))   # after its setup: the newer version runs
    since_now()
    back(1, "n", rc=1)                                          # 1: no; yes as the person over ssh (pkexec cannot ask: 127); yes as root; again
    with monkeypatch.context() as m:
        m.setattr(fu.subprocess, "run", lambda cmd, env=None, check=False: subprocess.CompletedProcess(cmd, 127))
        back(1, "y", root=False, rc=127)
    back(1, "y")
    back(1)
    restart(pc)
    fu.main(["x", "record"])
    pc.units = {"uupd.service"}                                 # 2: while the daily update runs; then it loads the newer version again
    since_now()
    back(2, rc=1)
    pc.units = set()
    assert asked_update(fu, pc, BAD, v("0.1.9")) == 0
    journal(2)
    back(3)                                                     # 3: the older version runs and starts next
    from_the_menu(pc, BAD)                                      # 4: the newer version, still skipped, from the boot menu
    since_now()
    fu.main(["x", "record"])
    journal(4)
    back(4)
    restart(pc)
    pc.update(BAD, v("0.1.9"))                                  # 5: sudo bootc upgrade, restart
    restart(pc)
    since_now()
    fu.main(["x", "record"])
    journal(5)
    assert listed(fu) == []
    from_the_menu(pc, GOOD)                                     # 6: the older version from the boot menu
    fu.main(["x", "record"])
    since_now()
    back(6)
    assert pc.next_start() == GOOD and by(fu) == [(BAD, "user")]
    since_now()                                                 # 7: a shutdown while the daily update runs, after bootc loaded the newer
    assert shutdown_after_bootc(fu, pc, BAD, v("0.1.9")) == 0  # version; rpm-ostree's service has ended (E-173)
    journal(7, "journal_before")
    restart(pc)
    pc.state, pc.service = "running", True
    fu.main(["x", "record"])
    assert pc.next_start() == GOOD and by(fu) == [(BAD, "user")] and not fu.unchecked_file().exists()
    daily_update(fu, pc, NEXT, v("0.1.10"))                    # 8: a third version, which fails its health check: loaded as usual,
    assert pc.next_start() == NEXT                              # then greenboot goes back by itself (the older version starts next)
    old, new = (next(d for d in pc.deps if d["container-image-reference-digest"] == x) for x in (GOOD, NEXT))
    pc.deps, pc.journal = [dict(old, booted=True, staged=False), dict(new, booted=False, staged=False)], BACK
    since_now()
    fu.main(["x", "record"])
    journal(8)
    pc.journal = NORMAL
    assert by(fu) == [(BAD, "user"), (NEXT, None)]
    since_now()
    assert asked_update(fu, pc, NEXT, v("0.1.10")) == 0
    journal(8)
    restart(pc)
    assert pc.next_start() == GOOD and [d["container-image-reference-digest"] for d in pc.deps] == [GOOD, NEXT]
    return said


def test_the_vm_test_of_back_looks_for_what_the_program_says(fu, monkeypatch, capsys):
    """lab/updates-back-test.sh judges a VM run by the program's words, each in the output of one command. Its cases run here with the stand-in,
    command by command, so that a sentence that changes in the program, or a wrong one in the lab test, fails here and not hours later in
    the lab (review of the lab test, L-5: matched per command, not per case)."""
    want = lab_words(LAB.read_text())
    assert sorted({c for c, *_ in want}) == [1, 2, 3, 4, 5, 6, 7, 8] and sum(len(no) for *_, no in want) == 3
    said = run_the_lab_cases(fu, monkeypatch, capsys)
    assert [(c, k) for c, k, *_ in want] == [(c, k) for c, k, _ in said]
    missing = [(c, w, out) for (c, _, ws, _), (_, _, out) in zip(want, said) for w in ws if w not in out]
    unwanted = [(c, w, out) for (c, _, _, no), (_, _, out) in zip(want, said) for w in no if w in out]
    assert missing == [] and unwanted == []


def test_the_vm_test_of_back_is_bash_and_ends_in_a_result():
    text = LAB.read_text()
    assert subprocess.run(["bash", "-n", str(LAB)], capture_output=True, text=True).returncode == 0
    head = "\n".join(text.splitlines()[2:5])                  # say how often it ran, and where its results are
    assert "ran twice in the lab" in head and "evidence/fixes/updates-back/README.md" in head and "evidence/fixes/updates-back/e201/README.md" in head
    assert 'echo "RESULT: FAIL"' in text and 'echo "RESULT: PASS' in text and '"$OUT"' in text
    assert 'podman run --rm --network=none --entrypoint /usr/bin/grep "$IMAGE" -q back-now "$P"' in text   # an image without back is refused
