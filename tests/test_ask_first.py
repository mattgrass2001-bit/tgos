"""An update that TGOS would remove again is not downloaded (image/files/usr/libexec/tgos/tgos-ask-first-bootc, -rpm-ostree and `tgos-failed-updates offered`; KI-351, D-305).

uupd starts bootc or rpm-ostree through two small programs. Right before an upgrade they ask which version the address names. The stand-in for rpm-ostree and bootc is
test_failed_updates.py's; here it also answers for skopeo, in the shape of `skopeo inspect` (1.20).
"""
import datetime as dt
import json
import os
import re
import shlex
import subprocess
from pathlib import Path

import pytest

from test_failed_updates import BACK, BAD, DROPINS, FILES, GOOD, NEXT, PC, REF, ask, dep, desk, fu, listed, on, started, v      # noqa: F401

REPO = Path(__file__).resolve().parents[1]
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


def follows(pc, tool):
    """The deployment whose address TOOL follows and whose image it compares: rpm-ostree 2026.3 takes the first one, bootc 1.17 what is loaded or else the running one."""
    return next(d for d in pc.deps if tool == "rpm-ostree" or d["staged"] or d["booted"] and not any(x["staged"] for x in pc.deps))


def upgrade(pc, tool, digest, version):
    if digest != follows(pc, tool)["container-image-reference-digest"]:
        own = follows(pc, tool)["requested-packages"] if tool == "rpm-ostree" else []
        pc.deps = [dep(version, digest, staged=True) | {"requested-packages": own}] + [d for d in pc.deps if not d["staged"]]


def day(fu, pc, unit="uupd", tool="bootc"):
    """One daily update. Returns whether TOOL ran, which is what costs the download."""
    assert fu.main(["x", "before", unit]) == 0
    asked = fu.main(["x", "offered", tool])
    if asked != UNWANTED:
        upgrade(pc, tool, *(pc.loads or pc.names))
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
    assert len(warned(fu)) == 3 and f"{REF.split('docker://')[1]} names version {NEW} (ghcr.io/" in warned(fu)[0] and "which failed its start-up health check on this PC on 20" in warned(fu)[0]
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


@pytest.mark.parametrize("asks", [True, False], ids=["not downloaded", "removed again"])
def test_the_command_for_a_pc_with_added_packages_lets_rpm_ostree_go_down(fu, asks):
    """rpm-ostree refuses an image with an older date without that word (evidence/M5/0.1.8/layered-update/downgrade-refusal.txt)."""
    pc = pc_with(fu, **({} if asks else {"broken": "", "loads": (BAD, OLD)}))
    assert day(fu, pc, tool="rpm-ostree") is not asks and pc.next_start() == GOOD
    assert any("To load it all the same: sudo bootc upgrade (with local rpm-ostree changes: sudo rpm-ostree upgrade --allow-downgrade), then restart." in m for p, m in fu.logged if p == 4)


def test_what_an_error_about_the_signature_means_is_said(fu):
    """A version with new keys refuses every one from before it, also by hand (D-362). Said where nobody has looked at the signature yet: a version that was loaded and removed again had a good one."""
    pc = pc_with(fu)
    assert not day(fu, pc)
    assert "If that ends with an error about the signature, this version does not accept the older one, for example because it was signed with earlier keys: stay on this version until the next one comes." in warned(fu)[0]
    fu.logged.clear()
    pc = pc_with(fu, broken="", loads=(BAD, OLD))
    assert day(fu, pc) and not any("error about the signature" in m for _, m in fu.logged)
    guide = " ".join((REPO / "docs/install-and-recovery.md").read_text().split())
    assert "or `sudo bootc upgrade` and a restart if the older version is no longer on the PC" in guide and "If the command ends with an error about the signature, your version does not accept the older one" in guide


def test_the_commands_for_the_way_back_name_files_that_are_there():
    """docs/update-keys.md; evidence/update-keys/tools/take_back.py runs them, which needs the whole history of the project."""
    text = (REPO / "docs/update-keys.md").read_text()
    block = text[text.index("git worktree add -b release/NEW"):].split("```")[0]
    block = re.sub(r"(\S*)\{(\S+)\}(\S*)", lambda m: " ".join(m[1] + name + m[3] for name in m[2].split(",")), block)
    files = re.findall(r"(?<![:!\w])(?:image|data|tools|tests|release|lab|src|\.github)/[\w./-]+", block)
    assert len(files) >= 20 and "data/reference/shim-allowlist.json" in files and not [f for f in files if not (REPO / f).exists() and f not in ("release/NEW", "release/update-keys.json")]


def test_the_command_for_a_newer_version_is_as_before(fu):
    pc = pc_with(fu, dep(NEW, BAD), running=OLD, names=(BAD, NEW))
    failed(fu, pc)
    assert not day(fu, pc, tool="rpm-ostree") and "(with local rpm-ostree changes: sudo rpm-ostree upgrade), then restart." in warned(fu)[0]


def test_an_offer_that_was_made_to_another_version_is_a_new_one(desk):
    """The person went back since, or the list came from a backup."""
    pc = pc_with(desk)
    desk.save([{"digest": BAD, "version": OLD, "image": REF, "by": "older", "told": True, "came_back_to": NEWER, "failed_at": "2026-12-01T04:00:00Z"}])
    assert not day(desk, pc) and f"is older than the running version, {NEW}" in warned(desk)[0]
    assert started(desk, pc.deps) == ("older_offered", "0.1.9", "0.1.10") and started(desk, pc.deps)[0] == "none"


def test_a_version_that_a_person_left_is_not_downloaded(fu):
    pc = pc_with(fu, running=OLD, names=(BAD, NEW))
    fu.save([{"digest": BAD, "version": NEW, "by": "user", "failed_at": "2026-12-20T10:00:00Z"}])
    assert not day(fu, pc) and len(warned(fu)) == 1
    assert "which was left with `ujust tgos-updates back` on 2026-12-20" in warned(fu)[0] and "failed" not in warned(fu)[0]


def test_a_version_whose_starts_never_ended_is_not_downloaded(fu):
    pc = pc_with(fu, running=OLD, names=(BAD, NEW))
    fu.save([{"digest": BAD, "version": NEW, "why": "count", "failed_at": "2026-12-20T10:00:00Z"}])
    assert not day(fu, pc) and "which did not finish starting on this PC on 2026-12-20" in warned(fu)[0]


def test_between_back_and_the_restart_the_package_stays(fu):
    """0.1.10 runs and was left, 0.1.9 starts next, and a package was added to it. rpm-ostree follows that first entry, for which the running version is an update."""
    pc = pc_with(fu, names=(GOOD, NEW))
    mine = dep(OLD, BAD, staged=True, checksum="e" * 64) | {"requested-packages": ["cowsay"]}
    pc.deps = [mine, dep(OLD, BAD), *pc.deps]
    fu.save([{"digest": GOOD, "version": NEW, "by": "user", "failed_at": "2026-12-20T10:00:00Z"}])
    assert not day(fu, pc, tool="rpm-ostree") and pc.deps[0] == mine
    pc.deps.pop(0)                                                                          # without the package: the first entry is neither loaded nor running
    assert not day(fu, pc, tool="rpm-ostree") and not any(d["staged"] for d in pc.deps)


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
    fu.save([])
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
    assert fu.main(["x", "offered", "bootc"]) == 0
    assert pc.calls[-1][-1] == "docker://ghcr.io/mattgrass2001-bit/tgos-dev:latest"
    fu.save([{"digest": NEXT, "version": OLD, "failed_at": "2026-12-20T10:00:00Z"}])
    assert fu.main(["x", "offered", "bootc"]) == UNWANTED


def test_rpm_ostree_follows_the_first_entry_of_the_boot_menu(fu):
    """A version of another address was put first, and this one was started from the boot menu."""
    dev = "ostree-image-signed:docker://ghcr.io/mattgrass2001-bit/tgos-dev:latest"
    pc = pc_with(fu, names=(NEXT, OLD))
    pc.deps.insert(0, dep(OLD, BAD) | {"container-image-reference": dev})
    pc.deps.insert(0, dep(OLD, BAD) | {"container-image-reference": "ostree-image-signed:docker://ghcr.io/another/system:1", "osname": "another"})
    for tool, where in (("rpm-ostree", "docker://ghcr.io/mattgrass2001-bit/tgos-dev:latest"), ("bootc", ASKED[-1])):
        fu.main(["x", "offered", tool])
        assert pc.calls[-1][-1] == where


@pytest.mark.parametrize("ref, asks", [
    ("ostree-unverified-registry:ghcr.io/ublue-os/bazzite:stable", True), ("ostree-image-signed:docker://registry.tgos.lab:5000/tgos:stable", True),
    ("ostree-image-signed:docker://ghcr.io/x/tgos@sha256:" + "1" * 64, True), ("ostree-unverified-image:containers-storage:localhost/mine:latest", False),
    ("ostree-unverified-image:oci:/var/tmp/image", False), ("ostree-remote-image:fedora:docker://quay.io/x/y:1", False), ("--authfile=/x", False), ("ostree-image-signed:docker://ghcr.io/x/tgos:stable --creds=a:b", False), ("", False), (None, False)])
def test_only_an_address_on_a_registry_is_asked(fu, ref, asks):
    pc = pc_with(fu, names=(BAD, NEWER))
    pc.deps[0]["container-image-reference"] = ref
    assert fu.main(["x", "offered", "bootc"]) == 0
    assert [c[-1] for c in pc.calls if c[0] == "skopeo"] == (["docker://" + re.sub("^.*(docker://|registry:)", "", ref)] if asks else [])


@pytest.mark.parametrize("answer", [subprocess.TimeoutExpired(ASKED, 60), subprocess.CalledProcessError(1, ASKED, "", "manifest unknown"), FileNotFoundError(2, "skopeo"), "", "null", "[]",
                                    "{}", '{"Digest": null}', '{"Digest": "sha256:b\\\\nc", "Labels": {"version": "45-tgos.0.1.0"}}', '{"Digest": "sha256:%s", "Labels": []}' % ("b" * 64), '{"Digest": "sha256:%s", "Labels": null}' % ("b" * 64), "Not Found"], ids=repr)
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
    assert fu.main(["x", "offered", "bootc"]) == 1 and ASKED not in pc.calls


@pytest.mark.parametrize("labels", [{"version": OLD}, {"org.opencontainers.image.version": OLD, "version": NEWER}])
def test_the_version_is_read_as_ostree_reads_it(fu, labels):
    """ostree-ext's version_for_config: the first of the two labels that is there, also an empty one."""
    assert not day(fu, pc_with(fu, labels=labels))
    assert day(fu, pc_with(fu, labels={"org.opencontainers.image.version": "", "version": OLD}))


@pytest.mark.parametrize("label", ["45\n<2>anything -tgos.0.1.0", "45\x1b[2J-tgos.0.1.0", "x" * 100 + "-tgos.0.1.0", "45 -tgos.0.1.0", "\u202e-tgos.0.1.0", "45-tgos.0.1.0\n", ["45-tgos.0.1.0"], 7])
def test_a_version_in_another_form_is_no_version(fu, label):
    """Nobody has signed the registry's answer. `older` looks at its end alone, and the journal and the list would take the rest as it is."""
    pc = pc_with(fu, labels={"version": label}, loads=(NEXT, NEWER))
    assert day(fu, pc) and pc.next_start() == NEXT and listed(fu) == [] and not warned(fu)
    fu.save([{"digest": BAD, "version": NEW, "failed_at": "2026-12-20T10:00:00Z"}])
    pc.deps.pop(0)
    assert not day(fu, pc) and "names an unknown version (ghcr.io/" in warned(fu)[0]


def digest_of(version):
    return "sha256:" + f"{int(version.rsplit('.', 1)[1]):x}" * 64


@pytest.mark.parametrize("tool", ["bootc", "rpm-ostree"])
def test_the_question_and_the_look_afterwards_agree(fu, tool):
    """In every state of a small PC: what the question leaves out is what `after` would remove, and what it lets through stays loaded."""
    versions, seen = [v(f"0.1.{n}") for n in (8, 9, 11)], {True: 0, False: 0}
    lists = [[]] + [[{"digest": digest_of(x), "version": x, "by": by, "failed_at": "2026-12-20", "image": REF, "came_back_to": now}] for x in versions for by in ("user", "older", None) for now in (versions[-1],)]
    for running in versions:
        for first in (None, *versions):
            for staged in (None, *versions):
                for names in versions:
                    for entries in lists:
                        others = [dep(first, digest_of(first))] if first not in (None, running) else []
                        deps = ([dep(staged, digest_of(staged), staged=True)] if staged else []) + others + [dep(running, digest_of(running), booted=True)]
                        pc = on(fu, Net(json.loads(json.dumps(deps))))
                        pc.names = (digest_of(names), names)
                        for f in fu.BEFORE.glob("*"):
                            f.unlink()
                        fu.save(entries)
                        assert fu.main(["x", "before", "uupd"]) == 0
                        left_out = fu.main(["x", "offered", tool]) == UNWANTED
                        fu.save(entries)
                        upgrade(pc, tool, *pc.names)
                        loaded = pc.deps[0]["staged"] and pc.deps[0]["container-image-reference-digest"] == digest_of(names) != digest_of(staged or "0.0")
                        assert fu.main(["x", "after", "uupd"]) == 0
                        removed = loaded and not any(d["staged"] for d in pc.deps)
                        assert left_out == removed, (tool, running, first, staged, names, entries)
                        seen[left_out] += loaded
    assert min(seen.values()) > 50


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
            make("systemd-cat", f'[ "$*" = "-t tgos-failed-updates -p warning timeout 150 {ask_} offered {tool}" ] || exit 99\nshift 4; exec "$@" >>{log}.journal\n')
        else:
            make("systemd-cat", 'echo "Failed to create stream fd: Connection refused" >&2; exit 1\n')
        text = PROGRAMS[tool].read_text()
        assert text.count(f"tool=/usr/bin/{tool}\n") == 1 and text.count(f"/usr/libexec/tgos/tgos-failed-updates offered {tool} </dev/null") == 1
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
    assert stand_ins(tool, *UPGRADE[tool], answers="77") == (0, f"asked offered {tool}", "", "")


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


def test_the_answer_has_time_within_the_programs_limit(fu):
    assert all("timeout 150 " in p.read_text() for p in PROGRAMS.values()) and 30 + fu.ASK_WAIT < 150         # rpm-ostree's status has 30 s


def test_the_twins_differ_in_the_tool_alone():
    one, two = (PROGRAMS[t].read_text().split("\ntool=")[1] for t in ("bootc", "rpm-ostree"))
    one, two = (re.sub(r"(?ms)^if \[\[ \"\$\*\" == \"status --.*?^fi$\n", "", x) for x in (one, two))          # below
    assert one == two.replace("/usr/bin/rpm-ostree", "/usr/bin/bootc", 1).replace("offered rpm-ostree", "offered bootc", 1)


def bootc_status(days, staged=None):
    """bootc's answer to uupd for a running version of that age, as bootc 1.17 writes its date (with and without parts of a second)."""
    stamp = (dt.datetime.now(dt.UTC) - dt.timedelta(days=days)).strftime("%Y-%m-%dT%H:%M:%S") + (".442881708Z" if days % 2 else "Z")
    image = {"image": {"image": REF.split("docker://")[1], "transport": "registry"}, "version": NEW, "timestamp": stamp, "imageDigest": GOOD}
    return {"apiVersion": "org.containers.bootc/v1", "status": {"staged": staged, "booted": {"image": image, "incompatible": False}, "rollback": None}}


@pytest.mark.parametrize("days, staged, warns", [(0, None, False), (31, None, False), (88, None, False), (91, None, True), (400, None, True), (40, {"image": {}}, True)])
def test_uupd_does_not_warn_of_a_month_without_an_update_on_a_pc_that_has_the_newest_version(tmp_path, days, staged, warns):
    """E-760, D-387. uupd 1.5.10 warns by the date alone, every day and as critical. Seen with the real uupd: without the date it says the same as before but for that warning.
    The date stays when a restart would help, and after 90 days, so that a PC whose updates are held back hears of it at all."""
    before = bootc_status(days, staged)
    tool = tmp_path / "bootc"
    tool.write_text(f"#!/bin/bash\ncat <<'EOF'\n{json.dumps(before)}\nEOF\nexit 7\n")
    tool.chmod(0o755)
    mine = PROGRAMS["bootc"].read_text().replace("tool=/usr/bin/bootc\n", f"tool={tool}\n")
    p = subprocess.run(["bash", "-c", mine, "x", "status", "--format=json"], capture_output=True, text=True)
    if not warns:
        del before["status"]["booted"]["image"]["timestamp"]
    assert (p.returncode, json.loads(p.stdout)) == (7, before) and p.stderr == ""


@pytest.mark.parametrize("days, staged, warns", [(0, False, False), (31, False, False), (88, False, False), (91, False, True), (400, False, True), (40, True, True), (None, False, False), ((60, 300), False, True), ((60, 80), False, False), ((5, 5), False, False)])
def test_nor_on_a_pc_with_packages_of_its_own(tmp_path, days, staged, warns):
    """KI-427 (a), D-396. There uupd asks rpm-ostree, reads the first deployment's date and takes a missing one for 1970. That date is the day on which this PC put its packages on the version. DAYS: or that and the version's own."""
    dates = zip(("timestamp", "base-timestamp"), days if isinstance(days, tuple) else (days,))
    stamp = {k: int(dt.datetime.now().timestamp()) - n * 86400 for k, n in dates if n is not None}
    before = {"deployments": [{"id": "default-1", "container-image-reference": REF, "container-image-reference-digest": GOOD, "booted": True, "requested-packages": ["cowsay"], **stamp}], "transaction": None}
    tool, mark = tmp_path / "rpm-ostree", tmp_path / "staged-deployment"
    tool.write_text(f"#!/bin/bash\ncat <<'EOF'\n{json.dumps(before)}\nEOF\necho 'a word of its own' >&2\nexit 7\n")
    tool.chmod(0o755)
    mark.touch() if staged else None
    mine = PROGRAMS["rpm-ostree"].read_text().replace("tool=/usr/bin/rpm-ostree\n", f"tool={tool}\n").replace("/run/ostree/staged-deployment", str(mark))
    p = subprocess.run(["bash", "-c", mine, "x", "status", "--json", "--booted"], capture_output=True, text=True)
    after = json.loads(p.stdout)
    said = after["deployments"][0].get("timestamp", 0)
    assert type(said) is int and (said < dt.datetime.now().timestamp() - 30 * 86400) == warns
    if not warns:
        assert abs(after["deployments"][0].pop("timestamp") - dt.datetime.now().timestamp()) < 60
        before["deployments"][0].pop("timestamp", None)
    elif not staged:
        before["deployments"][0]["timestamp"] = stamp.get("base-timestamp", stamp["timestamp"])
    assert (p.returncode, after, p.stderr) == (7, before, "a word of its own\n")                                 # everything else is rpm-ostree's


@pytest.mark.parametrize("said", ["", "error: no booted deployment", '{"deployments": []}', '{"deployments": null}', '{"deployments": [7]}', "{"])
def test_an_answer_of_rpm_ostree_without_a_deployment_is_handed_on_as_it_is(tmp_path, said):
    tool = tmp_path / "rpm-ostree"
    tool.write_text(f"#!/bin/bash\necho {shlex.quote(said)}\n")
    tool.chmod(0o755)
    p = subprocess.run(["bash", "-c", PROGRAMS["rpm-ostree"].read_text().replace("tool=/usr/bin/rpm-ostree\n", f"tool={tool}\n"), "x", "status", "--json", "--booted"], capture_output=True, text=True)
    assert (p.returncode, p.stdout.strip().replace(" ", ""), p.stderr) == (0, said.replace(" ", ""), "")


@pytest.mark.parametrize("said", ["", "error: bootc is not booted", '{"status": {"staged": null, "booted": null}}', '{"status": {"booted": {"image": {"timestamp": "soon"}}}}', "{"])
def test_a_status_without_a_date_is_handed_on_as_it_is(tmp_path, said):
    tool = tmp_path / "bootc"
    tool.write_text(f"#!/bin/bash\necho {shlex.quote(said)}\n")
    tool.chmod(0o755)
    p = subprocess.run(["bash", "-c", PROGRAMS["bootc"].read_text().replace("tool=/usr/bin/bootc\n", f"tool={tool}\n"), "x", "status", "--format=json"], capture_output=True, text=True)
    assert (p.returncode, p.stdout.strip(), p.stderr) == (0, said, "")
