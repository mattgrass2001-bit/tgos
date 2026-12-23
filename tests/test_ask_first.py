"""An update that TGOS would remove again is not downloaded (image/files/usr/libexec/tgos/tgos-ask-first-bootc, -rpm-ostree and `tgos-failed-updates offered`; KI-351, D-305).

uupd starts bootc or rpm-ostree through two small programs. Right before an upgrade they ask which version the address names. The stand-in for rpm-ostree and bootc is
test_failed_updates.py's; here it also answers for skopeo, in the shape of `skopeo inspect` (1.20).
"""
import json
import os
import re
import subprocess

import pytest

from test_failed_updates import BACK, BAD, DROPINS, FILES, GOOD, NEXT, PC, REF, ask, dep, desk, fu, listed, on, started, v      # noqa: F401

OLD, NEW, NEWER = v("0.1.9"), v("0.1.10"), v("0.1.11")
UNWANTED = 77
ASKED = ["skopeo", "inspect", "--no-tags", "docker://" + REF.split("docker://")[1]]
PROGRAMS = {t: FILES / f"usr/libexec/tgos/tgos-ask-first-{t}" for t in ("bootc", "rpm-ostree")}
CLEANUP = ["rpm-ostree", "cleanup", "--pending"]


class Net(PC):
    """A PC whose registry answers: `names` is what the address names now, as (digest, version)."""
    names, labels, broken, loads = (BAD, OLD), None, None, None

    def run(self, cmd, timeout=120):
        if cmd[0] != "skopeo":
            return super().run(cmd, timeout)
        self.calls.append(cmd)
        if isinstance(self.broken, Exception):
            raise self.broken
        digest, version = self.names
        labels = {"org.opencontainers.image.version": version} if self.labels is None else self.labels
        return self.broken if self.broken is not None else json.dumps({"Name": cmd[-1][9:].rsplit(":", 1)[0], "Digest": digest, "RepoTags": [], "Created": "2026-12-07T04:43:55Z", "Labels": labels,
                                          "Architecture": "amd64", "Os": "linux", "Layers": []})


def pc_with(fu, *others, running=NEW, **more):
    pc = Net([dep(running, GOOD, booted=True), *others])
    for k, x in more.items():
        setattr(pc, k, x)
    return on(fu, pc)


def day(fu, pc, unit="uupd"):
    """One daily update. Returns whether it loaded anything, which is what costs the download."""
    assert fu.main(["x", "before", unit]) == 0
    asked = fu.main(["x", "offered"])
    if asked != UNWANTED:
        pc.update(*(pc.loads or pc.names))
    assert fu.main(["x", "after", unit]) == 0
    return asked != UNWANTED


def failed(fu, pc):
    """greenboot took 0.1.10 (BAD) back; 0.1.9 runs."""
    pc.journal = BACK
    assert fu.main(["x", "record"]) == 0 and listed(fu) == [BAD]


def warned(fu):
    return [m for p, m in fu.logged if p == 4 and "It was not loaded" in m]


# --- what is not downloaded -------------------------------------------------------------------------------------------------------------------------------------------------------------------
def test_a_version_that_failed_here_is_not_downloaded_again(fu):
    pc = pc_with(fu, dep(NEW, BAD), running=OLD, names=(BAD, NEW))
    failed(fu, pc)
    pc.calls.clear()
    for unit in ("uupd", "uupd-manual", "uupd"):
        assert not day(fu, pc, unit) and pc.next_start() == GOOD
    assert pc.calls.count(ASKED) == 3 and CLEANUP not in pc.calls
    assert len(warned(fu)) == 3 and f"{REF.split('docker://')[1]} names version {NEW} (ghcr.io/" in warned(fu)[0] and "which failed on this PC on 20" in warned(fu)[0]
    assert "the next version that is published is loaded as usual. To load it all the same: sudo bootc upgrade" in warned(fu)[0]
    pc.names = (NEXT, NEWER)
    assert day(fu, pc) and pc.next_start() == NEXT


def test_what_a_person_loaded_stays(fu):
    """Before, the update replaced a package that was added since the last start, and TGOS could only name it (KI-92)."""
    pc = pc_with(fu, dep(NEW, BAD), running=OLD, names=(BAD, NEW))
    failed(fu, pc)
    mine = dep(OLD, GOOD, staged=True, checksum="e" * 64) | {"requested-packages": ["cowsay"]}
    pc.deps.insert(0, mine)
    assert not day(fu, pc) and pc.deps[0] == mine
    assert not any("is not loaded any more" in m for _, m in fu.logged)


def test_an_older_version_is_not_downloaded_even_once(desk):
    pc = pc_with(desk)
    assert not day(desk, pc) and pc.next_start() == GOOD and CLEANUP not in pc.calls
    assert [(e["digest"], e["version"], e["by"], e["came_back_to"]) for e in desk.load()] == [(BAD, OLD, "older", NEW)]
    assert f"names version {OLD} (ghcr.io/" in warned(desk)[0] and f"is older than the running version, {NEW}" in warned(desk)[0] and "an older version does not come by itself" in warned(desk)[0]
    first = [e | {"failed_at": "2026-12-20T10:00:00Z"} for e in desk.load()]
    desk.save(first)
    assert not day(desk, pc) and desk.load() == first                                      # the day it was first offered stays, and so does whether the person was told
    assert started(desk, pc.deps) == ("older_offered", "0.1.9", "0.1.10") and started(desk, pc.deps)[0] == "none"


def test_a_version_that_a_person_left_is_not_downloaded(fu):
    pc = pc_with(fu, running=OLD, names=(BAD, NEW))
    fu.save([{"digest": BAD, "version": NEW, "by": "user", "failed_at": "2026-12-20T10:00:00Z"}])
    assert not day(fu, pc) and len(warned(fu)) == 1


def test_a_failed_version_is_known_without_its_labels(fu):
    pc = pc_with(fu, broken=json.dumps({"Digest": BAD, "Labels": None}))
    fu.save([{"digest": BAD, "version": NEW, "failed_at": "2026-12-20T10:00:00Z"}])
    assert not day(fu, pc) and "names an unknown version (ghcr.io/" in warned(fu)[0]


def test_the_list_cannot_be_written(fu, monkeypatch):
    pc = pc_with(fu)
    monkeypatch.setattr(fu, "save", lambda entries: (_ for _ in ()).throw(OSError(28, "No space left on device")))
    assert not day(fu, pc) and len(warned(fu)) == 1


# --- what is downloaded as ever ----------------------------------------------------------------------------------------------------------------------------------------------------------------
@pytest.mark.parametrize("version", [NEWER, NEW, v("0.2.0"), "45.20261101", "", None])
def test_a_version_that_is_not_older_is_loaded(fu, version):
    pc = pc_with(fu, names=(BAD, version))
    assert day(fu, pc) and pc.next_start() == BAD and listed(fu) == [] and not warned(fu)


def test_an_older_one_that_this_pc_went_behind_is_loaded(fu):
    """0.1.9 was refused while 0.1.10 ran; then the person went back to 0.1.8, and 0.1.9 is an update again."""
    pc = pc_with(fu)
    assert not day(fu, pc)
    pc = pc_with(fu, running=v("0.1.8"))
    assert day(fu, pc) and pc.next_start() == BAD


def test_nothing_new_is_no_news(fu):
    pc = pc_with(fu, names=(GOOD, NEW))
    fu.save([{"digest": GOOD, "version": NEW}])                                              # the running version may be on the list: a person started it from the boot menu
    assert day(fu, pc) and not warned(fu)
    pc.deps.insert(0, dep(NEW, NEXT, staged=True))                                            # the address went back to the running version after an update was loaded
    assert day(fu, pc) and not warned(fu)


def test_a_version_that_a_person_loaded_by_hand_is_left_to_the_tool(fu):
    """It is loaded already, so an update downloads nothing, and the journal must not say that it was not loaded."""
    pc = pc_with(fu)
    pc.update(BAD, OLD)
    assert day(fu, pc) and pc.next_start() == BAD and not warned(fu)


def test_the_address_of_what_is_loaded_counts(fu):
    """`ujust tgos-updates dev`, and before the restart comes the daily update. An address has its own order of versions; a build that failed here is one all the same."""
    dev = "ostree-image-signed:docker://ghcr.io/mattgrass2001-bit/tgos-dev:latest"
    pc = pc_with(fu, names=(NEXT, OLD))
    pc.deps.insert(0, dep(OLD, "sha256:" + "d" * 64, staged=True) | {"container-image-reference": dev})
    assert fu.main(["x", "offered"]) == 0
    assert pc.calls[-1][-1] == "docker://ghcr.io/mattgrass2001-bit/tgos-dev:latest"
    fu.save([{"digest": NEXT, "version": OLD, "failed_at": "2026-12-20T10:00:00Z"}])
    assert fu.main(["x", "offered"]) == UNWANTED


@pytest.mark.parametrize("ref, asks", [
    ("ostree-unverified-registry:ghcr.io/ublue-os/bazzite:stable", True), ("ostree-image-signed:docker://registry.tgos.lab:5000/tgos:stable", True),
    ("ostree-image-signed:docker://ghcr.io/x/tgos@sha256:" + "1" * 64, True), ("ostree-unverified-image:containers-storage:localhost/mine:latest", False),
    ("ostree-unverified-image:oci:/var/tmp/image", False), ("ostree-remote-image:fedora:docker://quay.io/x/y:1", False), ("--authfile=/x", False), ("ostree-image-signed:docker://ghcr.io/x/tgos:stable --creds=a:b", False), ("", False), (None, False)])
def test_only_an_address_on_a_registry_is_asked(fu, ref, asks):
    pc = pc_with(fu, names=(BAD, NEWER))
    pc.deps[0]["container-image-reference"] = ref
    assert fu.main(["x", "offered"]) == 0
    assert [c[-1] for c in pc.calls if c[0] == "skopeo"] == (["docker://" + re.sub("^.*(docker://|registry:)", "", ref)] if asks else [])


@pytest.mark.parametrize("answer", [subprocess.TimeoutExpired(ASKED, 60), subprocess.CalledProcessError(1, ASKED, "", "manifest unknown"), FileNotFoundError(2, "skopeo"), "", "null", "[]",
                                    "{}", '{"Digest": null}', '{"Digest": "sha256:%s", "Labels": []}' % ("b" * 64), '{"Digest": "sha256:%s", "Labels": null}' % ("b" * 64), "Not Found"], ids=repr)
def test_without_an_answer_the_update_goes_on_and_is_looked_at_afterwards(fu, answer):
    pc = pc_with(fu, broken=answer, loads=(BAD, OLD))
    assert day(fu, pc)
    assert pc.next_start() == GOOD and CLEANUP in pc.calls and listed(fu) == [BAD]


def test_the_registry_names_another_version_a_moment_later(fu):
    pc = pc_with(fu, names=(NEXT, NEWER), loads=(BAD, OLD))
    assert day(fu, pc) and pc.next_start() == GOOD and listed(fu) == [BAD]


def test_rpm_ostree_gives_no_answer(fu):
    pc = pc_with(fu)
    pc.service = False
    assert fu.main(["x", "offered"]) == 1 and ASKED not in pc.calls


@pytest.mark.parametrize("labels", [{"version": OLD}, {"org.opencontainers.image.version": OLD, "version": NEWER}, {"org.opencontainers.image.version": "", "version": OLD}])
def test_the_version_is_read_as_ostree_reads_it(fu, labels):
    pc = pc_with(fu, labels=labels)
    assert not day(fu, pc)


# --- the two programs that uupd starts ---------------------------------------------------------------------------------------------------------------------------------------------------------
@pytest.fixture
def stand_ins(tmp_path):
    """Each program with stand-ins: the tool writes down its arguments, its environment and what it finds at descriptor 3; `answers` is what `offered` exits with."""
    (tmp_path / "bin").mkdir()

    def make(name, text):
        p = tmp_path / "bin" / name
        p.write_text("#!/bin/bash\n" + text)
        p.chmod(0o755)
        return p

    def go(tool, *args, answers="0", cat=True, asker=True, rc=0):
        log = tmp_path / "log"
        log.write_text("")
        real = make(tool, f'printf "%s " tool "$@" >>{log}; echo out; echo err >&2; [ -e /dev/fd/3 ] && echo three >&3; exit {rc}\n')
        ask_ = make("asker", f'printf "%s " asked "$@" >>{log}; echo "from the asker"; exit {answers}\n') if asker else tmp_path / "bin/none"
        if cat:
            make("systemd-cat", f'[ "$*" = "-t tgos-failed-updates -p warning timeout 150 {ask_} offered" ] || exit 99\nshift 4; exec "$@" >>{log}.journal\n')
        else:
            make("systemd-cat", 'echo "Failed to create stream fd: Connection refused" >&2; exit 1\n')
        text = PROGRAMS[tool].read_text()
        assert text.count(f"tool=/usr/bin/{tool}\n") == 1 and text.count("/usr/libexec/tgos/tgos-failed-updates offered") == 1
        mine = make("mine", text.split("\n", 1)[1].replace(f"tool=/usr/bin/{tool}\n", f"tool={real}\n").replace("/usr/libexec/tgos/tgos-failed-updates", str(ask_)))
        r, w = os.pipe()
        p = subprocess.run(["bash", "-c", f'exec 3>&{w}; exec "$@"', "x", str(mine), *args], capture_output=True, text=True, pass_fds=[w], stdin=subprocess.DEVNULL,
                           env={"PATH": f"{tmp_path}/bin:/usr/bin:/bin"})
        os.close(w)
        with os.fdopen(r) as f:
            three = f.read()
        return p.returncode, log.read_text().strip(), p.stdout, three
    return go


UPGRADE = {"bootc": ("upgrade", "--quiet", "--progress-fd", "3"), "rpm-ostree": ("upgrade",)}        # what uupd 1.5.10 calls


@pytest.mark.parametrize("tool", PROGRAMS)
def test_an_unwanted_version_ends_the_upgrade_in_peace(stand_ins, tool):
    assert stand_ins(tool, *UPGRADE[tool], answers="77") == (0, "asked offered", "", "")


@pytest.mark.parametrize("tool", PROGRAMS)
@pytest.mark.parametrize("how", [{"answers": "0"}, {"answers": "1"}, {"answers": "2"}, {"answers": "124"}, {"asker": False}, {"cat": False}], ids=str)
def test_any_other_answer_upgrades(stand_ins, tool, how):
    rc, log, out, three = stand_ins(tool, *UPGRADE[tool], **how)
    assert (rc, out, three) == (0, "out\n", "three\n") and log.endswith("tool " + " ".join(UPGRADE[tool]))
    assert stand_ins(tool, *UPGRADE[tool], rc=3, **how)[0] == 3


@pytest.mark.parametrize("tool, args", [("bootc", ("status", "--format=json")), ("bootc", ("upgrade", "--check")), ("rpm-ostree", ("status", "--json", "--booted")), ("bootc", ()),
                                        ("rpm-ostree", ("upgrade", "--check", "--unchanged-exit-77")), ("rpm-ostree", ("--version",)), ("rpm-ostree", ("install", "upgrade"))])
def test_every_other_call_is_the_tools_own(stand_ins, tool, args):
    """uupd reads what `status` and `upgrade --check` print, so nothing may be added to it."""
    assert stand_ins(tool, *args, answers="77") == (0, " ".join(("tool", *args)), "out\n", "three\n")


def test_both_updaters_start_their_tools_through_them():
    for f in DROPINS:
        lines = [ln.split("=", 1)[1] for ln in f.read_text().splitlines() if ln.startswith("Environment=")]
        assert lines == ["UUPD_BOOTC_BINARY=/usr/libexec/tgos/tgos-ask-first-bootc", "UUPD_RPMOSTREE_BINARY=/usr/libexec/tgos/tgos-ask-first-rpm-ostree"]
    assert all(os.access(p, os.X_OK) for p in PROGRAMS.values())


def test_the_twins_differ_in_the_tool_alone():
    one, two = (PROGRAMS[t].read_text().split("\ntool=")[1] for t in ("bootc", "rpm-ostree"))
    assert one == two.replace("/usr/bin/rpm-ostree", "/usr/bin/bootc", 1)
