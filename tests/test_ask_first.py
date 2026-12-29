"""An update that TGOS would remove again is not downloaded (image/files/usr/libexec/tgos/tgos-ask-first-bootc, -rpm-ostree and `tgos-failed-updates offered`; KI-351, D-305), and none that
would lose the settings of the version that starts next (KI-490, D-430).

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
WORKED = json.dumps({"level": "INFO", "msg": "x", "module": "system", "exit_code": 0}) + "\n"
PROGRAMS = {t: FILES / f"usr/libexec/tgos/tgos-ask-first-{t}" for t in ("bootc", "rpm-ostree")}
CLEANUP = ["rpm-ostree", "cleanup", "--pending"]


class Net(PC):
    """A PC whose registry answers: `names` is what the address names now, as (digest, version). Its updates work."""
    names, labels, broken, loads = (BAD, OLD), None, None, None

    def __init__(self, *args, **more):
        super().__init__(*args, **more)
        self.uupd, self.began = WORKED, []

    def run(self, cmd, timeout=120):
        if cmd[:3] == ["systemctl", "--no-block", "start"]:
            self.began.append(cmd[3])
            return ""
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
    assert not any("is not loaded anymore" in m for _, m in fu.logged)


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
    """A version of another address was put first, and before it ran, this one was started from the boot menu."""
    dev = "ostree-image-signed:docker://ghcr.io/mattgrass2001-bit/tgos-dev:latest"
    pc = pc_with(fu, names=(NEXT, OLD))
    assert fu.main(["x", "record"]) == 0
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
@pytest.mark.parametrize("home", ["running", "first", "neither", "unknown"])
def test_the_question_and_the_look_afterwards_agree(fu, tool, home):
    """In every state of a small PC: what the question leaves out is what `after` would remove, and what it lets through stays loaded. HOME: which version ran last without being picked in the
    boot menu. The question may also leave out a run that would load nothing, but only while another version starts next."""
    versions, seen = [v(f"0.1.{n}") for n in (8, 9, 11)], {True: 0, False: 0}
    lists = [[]] + [[{"digest": digest_of(x), "version": x, "by": by, "failed_at": "2026-12-20", "image": REF, "came_back_to": now}] for x in versions for by in ("user", "older", None) for now in (versions[-1],)]
    for running in versions:
        for first in (None, *versions):
            if home == "first" and first in (None, running):
                continue
            for staged in (None, *versions):
                for names in versions:
                    for entries in lists:
                        others = [dep(first, digest_of(first))] if first not in (None, running) else []
                        deps = ([dep(staged, digest_of(staged), staged=True)] if staged else []) + others + [dep(running, digest_of(running), booted=True)]
                        pc = on(fu, Net(json.loads(json.dumps(deps))))
                        pc.names = (digest_of(names), names)
                        for f in (*fu.BEFORE.glob("*"), *fu.STATE.parent.glob("*")):
                            f.unlink()
                        if home != "unknown":
                            fu.write_json(fu.last_file(), {"format": fu.LAST_FORMAT, "digest": {"running": digest_of(running), "first": digest_of(first or "0.0"), "neither": NEXT}[home]})
                        fu.save(entries)
                        assert fu.main(["x", "before", "uupd"]) == 0
                        left_out = fu.main(["x", "offered", tool]) == UNWANTED
                        fu.save(entries)
                        fu.waits_file().unlink(missing_ok=True)
                        fu.answer_file().unlink(missing_ok=True)                             # as if it had had no answer
                        upgrade(pc, tool, *pc.names)
                        loaded = pc.deps[0]["staged"] and pc.deps[0]["container-image-reference-digest"] == digest_of(names) != digest_of(staged or "0.0")
                        assert fu.main(["x", "after", "uupd"]) == 0
                        removed = loaded and not any(d["staged"] for d in pc.deps)
                        state = (tool, running, first, staged, names, entries)
                        waits = others and not staged
                        if loaded and waits and names == running:
                            assert left_out or not removed, state                            # the running image once more: a change that a person made, for all that `after` knows
                        else:
                            assert left_out == removed if loaded or not waits else not removed, state
                        if waits:
                            assert left_out or home in ("running", "neither"), state         # nothing takes the place of the version that the PC is used with
                        seen[left_out] += loaded
    assert min(seen.values()) > 50


# --- a version was picked in the boot menu for one start, and another one starts next (KI-490, D-430) ---------------------------------------------------------------------------------------------
WAITING = ["the version that starts next is offered", "a newer one is offered"]


def picked(fu, first, running, tool_names, **more):
    """FIRST started by itself, last of all; then RUNNING was picked in the boot menu. Each is (version, digest)."""
    on(fu, Net([dep(*first, booted=True), dep(*running)]))
    assert fu.main(["x", "record"]) == 0
    pc = Net([dep(*first), dep(*running, booted=True)])
    pc.names = tool_names
    for k, x in more.items():
        setattr(pc, k, x)
    on(fu, pc)
    assert fu.main(["x", "record"]) == 0                                                     # this start passed its check too
    return pc


def quarter(fu):
    """A quarter of an hour after the start (tgos-in-use.timer)."""
    assert fu.main(["x", "in-use"]) == 0


def lies_there(pc, digest):
    """The version that starts next is still the one it was, with its own /etc: no update is loaded, which would replace it at the shutdown."""
    return not any(d["staged"] for d in pc.deps) and pc.next_start() == digest


@pytest.mark.parametrize("tool", PROGRAMS)
@pytest.mark.parametrize("names", [(BAD, NEW), (NEXT, NEWER)], ids=WAITING)
@pytest.mark.parametrize("asks", [True, False], ids=["left out", "removed again"])
def test_an_update_does_not_take_the_place_of_the_version_that_starts_next(desk, tool, names, asks):
    """bootc and rpm-ostree give what they load the /etc of the running version, and ostree removes the one that would have started: a changed password is the old one again."""
    pc = picked(desk, (NEW, BAD), (OLD, GOOD), names)
    if not asks:                                                                            # `offered` cannot be asked at all
        assert desk.main(["x", "before", "uupd"]) == 0
        pc.deps.insert(0, dep(names[1], names[0], staged=True))
        assert desk.main(["x", "after", "uupd"]) == 0
        assert any("would take the place of 45.20261207-tgos.0.1.10 (ghcr.io/" in m and "It was removed again; updates go on when" in m for p, m in desk.logged if p == 4)
    else:
        assert not day(desk, pc, tool=tool)
        assert any(m.startswith("no update was looked for: version 45.20261207-tgos.0.1.9 (ghcr.io/") and "(a password, an account, a Wi-Fi network)" in m for p, m in desk.logged if p == 4)
    assert lies_there(pc, BAD) and listed(desk) == [] and not (desk.BEFORE / desk.STILL).exists()
    assert CLEANUP not in pc.calls                                                          # it would remove the version that starts next too


def test_the_other_way_round_after_going_back(fu):
    """`ujust tgos-updates back` in 0.1.10, some weeks with 0.1.9, and then 0.1.10 once more from the boot menu."""
    pc = picked(fu, (OLD, GOOD), (NEW, BAD), (NEXT, NEWER))
    fu.save([{"digest": BAD, "version": NEW, "by": "user", "failed_at": "2026-12-20T10:00:00Z"}])
    assert not day(fu, pc) and lies_there(pc, GOOD)


def test_the_update_comes_when_the_other_version_runs_again(desk):
    pc = picked(desk, (NEW, BAD), (OLD, GOOD), (NEXT, NEWER))
    assert not day(desk, pc) and desk.waits_file().exists()
    pc.deps = [dep(NEW, BAD, booted=True), dep(OLD, GOOD)]
    assert desk.main(["x", "record"]) == 0
    assert day(desk, pc) and pc.next_start() == NEXT and desk.waits_file().exists()
    quarter(desk)
    assert not desk.waits_file().exists()


def test_who_stays_in_the_picked_version_gets_updates_after_a_week(fu, monkeypatch):
    clock = [1766000000.0]
    monkeypatch.setattr(fu.time, "time", lambda: clock[0])
    pc = picked(fu, (NEW, BAD), (OLD, GOOD), (NEXT, NEWER))
    came = []
    for n in range(8):
        assert fu.main(["x", "record"]) == 0                                                # it is picked again every day
        came.append(day(fu, pc))
        clock[0] += 86400
    assert came == [False] * 7 + [True] and pc.next_start() == NEXT
    assert day(fu, pc) and pc.next_start() == NEXT                                           # and it stays loaded


def test_but_never_the_version_that_starts_next_once_more(fu, monkeypatch):
    clock = [1766000000.0]
    monkeypatch.setattr(fu.time, "time", lambda: clock[0])
    pc = picked(fu, (NEW, BAD), (OLD, GOOD), (BAD, NEW))
    for n in range(30):
        assert not day(fu, pc) and lies_there(pc, BAD)
        clock[0] += 86400
    assert any(p == 6 and "is on this PC and starts next. It is not loaded once more." in m for p, m in fu.logged)


def test_the_week_begins_anew(fu, monkeypatch):
    """For another version that starts next, and more than half a year after the last update that waited: 0.1.10 does not remove the note when it runs in between."""
    clock = [1766000000.0]
    monkeypatch.setattr(fu.time, "time", lambda: clock[0])

    def waits(days):
        for _ in range(days):
            assert not day(fu, pc) and lies_there(pc, BAD)
            clock[0] += 86400
    pc = picked(fu, (NEW, BAD), (OLD, GOOD), (NEXT, NEWER))
    waits(6)
    clock[0] += 182 * 86400
    waits(6)
    pc.deps[0]["serial"] = 1                                                                # the same image once more, with a kernel parameter, and it ran
    fu.last_file().write_text(json.dumps(json.loads(fu.last_file().read_text()) | {"entry": fu.entry_of(pc.deps[0])}))
    waits(7)
    assert day(fu, pc) and pc.next_start() == NEXT


def test_days_on_which_an_update_waited_count(fu, monkeypatch):
    """Not each question of one day, and a clock that goes back makes the wait neither longer nor shorter."""
    clock = [1766000000.0]
    monkeypatch.setattr(fu.time, "time", lambda: clock[0])
    pc = picked(fu, (NEW, BAD), (OLD, GOOD), (NEXT, NEWER))
    for n, step in enumerate([3600, 82800, 86400, 90000, -30 * 86400, 3600, 5 * 86400, 86400, 86400, 86400]):        # days 1 1 2 3 4 4 4 5 6 7
        assert not day(fu, pc), n
        clock[0] += step
    assert day(fu, pc)


@pytest.mark.parametrize("gaps", [[24], [19, 29], [7 * 24], [7 * 24 + 1], [14 * 24], [29 * 24], [182 * 24]],
                         ids=["daily", "at irregular hours", "once a week", "a bit later each week", "every second weekend", "every fifth weekend", "twice a year"])
def test_the_eighth_day_brings_the_update_however_the_pc_is_used(desk, monkeypatch, gaps):
    clock = [1766000000.0]
    monkeypatch.setattr(desk.time, "time", lambda: clock[0])
    pc = picked(desk, (NEW, BAD), (OLD, GOOD), (NEXT, NEWER))
    for n in range(1, 20):
        assert desk.main(["x", "record"]) == 0
        if day(desk, pc):
            break
        clock[0] += gaps[n % len(gaps)] * 3600
    assert n == 8


OFFLINE = json.dumps({"level": "ERROR", "msg": "Hardware checks failed", "error": "network is not online"}) + "\n"
CONFLICT = json.dumps({"level": "ERROR", "msg": "x", "module": "system", "exit_code": 1, "output": "error: Could not depsolve transaction; 1 problem detected"}) + "\n"


@pytest.mark.parametrize("said", [WORKED, "", OFFLINE, CONFLICT], ids=["it works", "no update runs", "no network", "a package does not fit"])
@pytest.mark.parametrize("used", [True, False], ids=["a quarter of an hour", "left at once"])
def test_the_other_version_is_in_use_after_a_quarter_of_an_hour(desk, monkeypatch, said, used):
    """0.1.10 is used again: its settings are the ones in use, and the next time that 0.1.9 is picked is a new one, whether updates work there or not. A start that is left at once is no use."""
    clock = [1766000000.0]
    monkeypatch.setattr(desk.time, "time", lambda: clock[0])
    pc = picked(desk, (NEW, BAD), (OLD, GOOD), (NEXT, NEWER))
    for _ in range(6):
        assert not day(desk, pc)
        clock[0] += 86400
    pc = on(desk, Net([dep(NEW, BAD, booted=True), dep(OLD, GOOD)]))
    assert desk.main(["x", "record"]) == 0
    if said:
        pc.uupd = said
        monkeypatch.setenv("SERVICE_RESULT", "success" if said == WORKED else "exit-code")
        assert desk.main(["x", "before", "uupd"]) == 0 and desk.main(["x", "after", "uupd"]) == 0
        assert desk.tries().get("why", "") == {WORKED: "", OFFLINE: "offline", CONFLICT: "package"}[said]
    if used:
        quarter(desk)
    pc = picked(desk, (NEW, BAD), (OLD, GOOD), (NEXT, NEWER))
    assert not day(desk, pc) and desk.waits_note()["days"] == (1 if used else 7)


@pytest.mark.parametrize("weeks", [3])
def test_a_newer_version_without_a_network_keeps_its_settings(desk, monkeypatch, weeks):
    """Seven days in the older version, then three weeks in the newer one, without a connection. The first look at the older one after that is a first day."""
    clock = [1766000000.0]
    monkeypatch.setattr(desk.time, "time", lambda: clock[0])
    for _ in range(7):
        assert not day(desk, picked(desk, (NEW, BAD), (OLD, GOOD), (NEXT, NEWER)))
        clock[0] += 86400
    for n in range(7 * weeks):
        pc = on(desk, Net([dep(NEW, BAD, booted=True), dep(OLD, GOOD)]))
        pc.uupd = OFFLINE
        assert desk.main(["x", "record"]) == 0 and desk.main(["x", "before", "uupd"]) == 0 and desk.main(["x", "after", "uupd"]) == 0
        if n == 0:
            quarter(desk)
        assert pc.began == []
        clock[0] += 86400
    pc = picked(desk, (NEW, BAD), (OLD, GOOD), (NEXT, NEWER))
    assert not day(desk, pc) and lies_there(pc, BAD) and desk.waits_note()["days"] == 1


def test_a_newer_version_without_a_network_does_not_keep_updates_away(desk, monkeypatch):
    """Its Wi-Fi does not work. It starts by itself each day, its own update finds no network, and the older version is picked for the rest of the day, before a quarter of an hour is over."""
    clock = [1766000000.0]
    monkeypatch.setattr(desk.time, "time", lambda: clock[0])
    for n in range(1, 20):
        pc = on(desk, Net([dep(NEW, BAD, booted=True), dep(OLD, GOOD)]))
        pc.uupd = OFFLINE
        assert desk.main(["x", "record"]) == 0 and desk.main(["x", "before", "uupd"]) == 0 and desk.main(["x", "after", "uupd"]) == 0
        if day(desk, picked(desk, (NEW, BAD), (OLD, GOOD), (NEXT, NEWER))):
            break
        clock[0] += 86400
    assert n == 8


BAZZITE = "44.20261220"


@pytest.mark.parametrize("tool", PROGRAMS)
@pytest.mark.parametrize("used", [BAZZITE, v("0.1.8")], ids=["Bazzite", "0.1.8"])
def test_a_version_in_use_that_writes_no_note(desk, monkeypatch, tool, used):
    """The PC ran 0.1.10, went back to Bazzite or to 0.1.8, and was used with that for weeks. Now 0.1.10 is picked once."""
    clock = [1766000000.0]
    monkeypatch.setattr(desk.time, "time", lambda: clock[0])
    on(desk, Net([dep(NEW, GOOD, booted=True), dep(used, BAD)]))
    assert desk.main(["x", "record"]) == 0
    pc = on(desk, Net([dep(used, BAD), dep(NEW, GOOD, booted=True)]))
    pc.names = NEXT, NEWER
    assert desk.main(["x", "record"]) == 0
    for _ in range(7):
        assert not day(desk, pc, tool=tool) and lies_there(pc, BAD)
        clock[0] += 86400
    assert day(desk, pc, tool=tool) and pc.next_start() == NEXT


@pytest.mark.parametrize("kind", ["", "check_failed"], ids=["greenboot's check is switched off", "the check failed"])
def test_a_version_that_is_used_without_a_passed_check(desk, kind):
    """`record` never ran in 0.1.10, but its daily update did. The note of the version in use stays the one of 0.1.9, so that `record` can tell of the update if it runs one day."""
    on(desk, Net([dep(OLD, GOOD, booted=True)]))
    assert desk.main(["x", "record"]) == 0
    desk.note_file().unlink()
    if kind:
        desk.write_json(desk.note_file(), {"format": desk.NOTE_FORMAT, "boot_id": desk.BOOT_ID.read_text().strip(), "kind": kind})
    on(desk, Net([dep(NEW, BAD, booted=True), dep(OLD, GOOD)]))
    assert desk.main(["x", "before", "uupd"]) == 0 and desk.ran_before() == GOOD
    pc = on(desk, Net([dep(NEW, BAD), dep(OLD, GOOD, booted=True)]))
    pc.names = NEXT, NEWER
    assert desk.main(["x", "record"]) == 0 and day(desk, pc) == bool(kind)
    pc = on(desk, Net([dep(NEW, BAD, booted=True), dep(OLD, GOOD)]))
    assert desk.main(["x", "record"]) == 0 and desk.main(["x", "before", "uupd"]) == 0 and not desk.unchecked_use_file().exists()


def test_where_no_update_would_come_the_days_do_not_count(desk, monkeypatch):
    """Developer builds are in use, and the newest tested version is picked: its address names that version itself. The days are kept for the update that has to wait."""
    clock = [1766000000.0]
    monkeypatch.setattr(desk.time, "time", lambda: clock[0])
    pc = picked(desk, (NEWER, NEXT), (NEW, GOOD), (GOOD, NEW))
    for _ in range(20):
        assert not day(desk, pc) and lies_there(pc, NEXT) and desk.waits_note() == {} and desk.facts()["trouble"] == ""
        clock[0] += 86400
    pc.names = BAD, v("0.1.12")
    assert not day(desk, pc) and desk.waits_note()["days"] == 1 and desk.facts()["trouble"].startswith("Updates wait for a restart")
    pc.broken = subprocess.CalledProcessError(1, ["skopeo"])                                # no answer: as if an update came
    clock[0] += 86400
    pc.names = GOOD, NEW
    assert not day(desk, pc) and desk.waits_note()["days"] == 2


def test_the_day_after_a_failed_download_tries_again(desk, monkeypatch):
    """The eighth day's update breaks off, or nothing newer is out yet. That does not begin a new week."""
    clock = [1766000000.0]
    monkeypatch.setattr(desk.time, "time", lambda: clock[0])
    pc = picked(desk, (NEW, BAD), (OLD, GOOD), (NEXT, NEWER))
    for _ in range(7):
        assert not day(desk, pc)
        clock[0] += 86400
    with monkeypatch.context() as m:                                                       # not `monkeypatch.undo()`: it takes back the made-up folders of the fixture too
        m.setitem(globals(), "upgrade", lambda *a: None)
        for _ in range(3):
            assert day(desk, pc) and lies_there(pc, BAD)
            clock[0] += 86400
    assert day(desk, pc) and pc.next_start() == NEXT


def test_without_an_answer_too_the_version_that_starts_next_is_not_loaded_once_more(fu, monkeypatch):
    clock = [1766000000.0]
    monkeypatch.setattr(fu.time, "time", lambda: clock[0])
    pc = picked(fu, (NEW, BAD), (OLD, GOOD), (BAD, NEW))
    for _ in range(9):
        day(fu, pc)
        clock[0] += 86400
    assert fu.main(["x", "before", "uupd"]) == 0
    pc.deps.insert(0, dep(NEW, BAD, staged=True, checksum="d" * 64))
    assert fu.main(["x", "after", "uupd"]) == 0 and lies_there(pc, BAD)


def test_another_systems_line_in_the_boot_menu_does_not_count(fu):
    pc = picked(fu, (NEW, BAD), (OLD, GOOD), (NEXT, NEWER))
    pc.deps.insert(0, dep("44.1", "sha256:" + "8" * 64) | {"osname": "another"})
    now = next(d for d in pc.deps if d["booted"])
    assert fu.digest(fu.in_use(pc.deps, now)) == BAD and not day(fu, pc)


# --- three versions in the boot menu, which `tgos-keep-version` and a pinned version make -----------------------------------------------------------------------------
@pytest.mark.parametrize("tool", PROGRAMS)
@pytest.mark.parametrize("never_ran", [(NEXT, NEWER), (BAD, NEW)], ids=["an update", "a package more"])
def test_the_settings_are_in_the_second_line(desk, tool, never_ran):
    """0.1.10 is in use. An update was written, or a package was added there; at that restart 0.1.9, the third line, is picked. The first line got its settings from 0.1.10 and has not run."""
    on(desk, Net([dep(NEW, BAD, booted=True), dep(OLD, GOOD)]))
    assert desk.main(["x", "record"]) == 0
    pc = on(desk, Net([dep(never_ran[1], never_ran[0]) | {"serial": 1, "checksum": "f" * 64}, dep(NEW, BAD), dep(OLD, GOOD, booted=True)]))
    pc.names = ("sha256:" + "7" * 64, NEWER)
    assert desk.main(["x", "record"]) == 0 and desk.ran_before() == BAD
    assert not day(desk, pc, tool=tool) and lies_there(pc, never_ran[0]) and len(pc.deps) == 3
    pc.deps = [d | {"booted": n == 0} for n, d in enumerate(pc.deps)]                       # the restart
    assert desk.main(["x", "record"]) == 0 and desk.ran_before() == never_ran[0]
    quarter(desk)
    assert day(desk, pc, tool=tool) and not desk.waits_file().exists()


def test_a_version_that_is_gone_holds_nothing_up_for_more_than_a_week(desk, monkeypatch):
    """Nobody knows then which of the two is in use."""
    clock = [1766000000.0]
    monkeypatch.setattr(desk.time, "time", lambda: clock[0])
    on(desk, Net([dep(NEWER, NEXT, booted=True), dep(OLD, GOOD)]))
    assert desk.main(["x", "record"]) == 0
    pc = on(desk, Net([dep(NEW, BAD), dep(OLD, GOOD, booted=True)]))                        # what ran last was removed by hand
    pc.names = ("sha256:" + "7" * 64, NEWER)
    for _ in range(7):
        assert not day(desk, pc) and lies_there(pc, BAD)
        clock[0] += 86400
    assert day(desk, pc)


# --- the one update of a day is spent where it had to wait -------------------------------------------------------------------------------------------------------------
@pytest.mark.parametrize("on_, now, ran, comes", [(True, "active", "0", True), (True, "active", "", True), (True, "active", "61000000", False), (False, "active", "0", False), (True, "inactive", "0", False)],
                         ids=["automatic updates", "no such unit", "it ran since the start", "switched off", "stopped for now"])
def test_the_version_with_the_settings_gets_the_days_update_after_all(desk, monkeypatch, on_, ran, comes, now):
    """0.1.9 is looked at for some minutes each morning, and uupd.timer has one update a day for both. 0.1.10 runs for the rest of the day."""
    monkeypatch.setattr(desk, "comes_by_itself", lambda: on_)
    real = desk.unit_says
    monkeypatch.setattr(desk, "unit_says", lambda unit, *props: {"ExecMainStartTimestampMonotonic": ran} if props == ("ExecMainStartTimestampMonotonic",) and unit == "uupd.service" else
                        {"ActiveState": now} if props == ("ActiveState",) and unit == "uupd.timer" else real(unit, *props))
    pc = picked(desk, (NEW, BAD), (OLD, GOOD), (BAD, NEW))
    assert not day(desk, pc) and pc.began == []
    assert desk.main(["x", "record"]) == 0 and desk.main(["x", "in-use"]) == 0 and pc.began == [] and desk.waits_file().exists()          # still the picked one
    pc.deps = [dep(NEW, BAD, booted=True), dep(OLD, GOOD)]
    assert desk.main(["x", "record"]) == 0
    quarter(desk)
    assert pc.began == (["uupd.service"] if comes else [])
    assert day(desk, pc) and not desk.waits_file().exists()
    quarter(desk)
    assert pc.began == (["uupd.service"] if comes else [])                                  # once


def test_a_quarter_of_an_hour_after_each_start_somebody_looks():
    """Whether or not greenboot's check runs, and only where updates have waited: the timer belongs to every start, and the service to the note."""
    units = FILES / "usr/lib/systemd/system"
    timer, service = ((units / f"tgos-in-use.{kind}").read_text().splitlines() for kind in ("timer", "service"))
    assert [x for x in timer if x.startswith("On")] == ["OnBootSec=15min"] and "[Install]" not in timer
    assert "ConditionPathExists=/var/lib/tgos/update-waits.json" in service and "ExecStart=/usr/libexec/tgos/tgos-failed-updates in-use" in service
    assert "ln -sfn ../tgos-in-use.timer /usr/lib/systemd/system/timers.target.wants/tgos-in-use.timer" in (FILES.parent / "build/build.sh").read_text().splitlines()


def test_without_greenboots_check_the_days_begin_anew_too(desk, monkeypatch):
    """Each morning 0.1.9 is looked at, and the one update of the day is spent there. 0.1.10 runs for the rest of every day, and nothing of TGOS runs after a check that is switched off."""
    clock = [1766000000.0]
    monkeypatch.setattr(desk.time, "time", lambda: clock[0])
    picked(desk, (NEW, BAD), (OLD, GOOD), (NEXT, NEWER))
    desk.note_file().unlink()
    for _ in range(20):
        pc = on(desk, Net([dep(NEW, BAD), dep(OLD, GOOD, booted=True)]))
        pc.names = NEXT, NEWER
        assert not day(desk, pc) and lies_there(pc, BAD)
        on(desk, Net([dep(NEW, BAD, booted=True), dep(OLD, GOOD)]))
        quarter(desk)
        clock[0] += 86400


def test_two_versions_and_no_update_in_either_is_told(desk, monkeypatch):
    """0.1.10 is in use, and a package that was added there does not fit any update. 0.1.9 is picked on six days of each week, where updates wait. None ever comes, and both versions say so in time, with
    what is in the way there."""
    clock, told_of, pages = [1766000000.0], [], set()
    monkeypatch.setattr(desk.time, "time", lambda: clock[0])
    monkeypatch.setattr(desk, "SOURCE", FILES.parents[1] / "data/update-source.json")
    monkeypatch.setattr(desk, "comes_by_itself", lambda: True)
    for n in range(42):
        home = n % 7 == 6
        pc = on(desk, Net([dep(NEW, BAD, booted=home), dep(OLD, GOOD, booted=not home)]))
        pc.names, pc.uupd = (NEXT, NEWER), CONFLICT if home else WORKED
        monkeypatch.setenv("SERVICE_RESULT", "exit-code" if home else "success")
        assert desk.main(["x", "record"]) == 0
        note = json.loads(desk.note_file().read_text())
        told_of += [(n, home, note["weeks"], note["trouble"])] if note["kind"] == "no_updates" else []
        pages.add((home, desk.facts()["trouble"].partition(",")[0].partition(":")[0]))
        if home:
            quarter(desk)
            assert desk.main(["x", "before", "uupd"]) == 0 and desk.main(["x", "after", "uupd"]) == 0
        else:
            assert not day(desk, pc) and lies_there(pc, BAD)
        clock[0] += 86400
    assert [n for n, *_ in told_of] == [15, 22, 29, 36] and [weeks for _, _, weeks, _ in told_of] == [2, 3, 4, 5]
    assert all(("Updates wait for a restart" in what) is not home for _, home, _, what in told_of), told_of
    assert not any(home and page.startswith("Updates wait") for home, page in pages) and (False, "Updates wait for a restart") in pages


def test_that_updates_waited_is_not_told_in_the_version_with_the_settings(desk, monkeypatch):
    """Two weeks went by with an update that waited now and then. The one that starts by itself has nothing to restart for."""
    monkeypatch.setattr(desk, "SOURCE", FILES.parents[1] / "data/update-source.json")
    monkeypatch.setattr(desk, "comes_by_itself", lambda: True)
    now = int(desk.time.time())
    for home in (True, False):
        pc = on(desk, Net([dep(NEW, BAD, booted=True), dep(OLD, GOOD)]))
        assert desk.main(["x", "record"]) == 0
        desk.write_json(desk.tries_file(), {"format": desk.TRIES_FORMAT, "why": "waits", "since": now - 20 * 86400, "last": now - 3600, "told": 0, "unit": "uupd"})
        pc.deps = [dep(NEW, BAD, booted=home), dep(OLD, GOOD, booted=not home)]
        assert desk.main(["x", "record"]) == 0
        assert json.loads(desk.note_file().read_text())["kind"] == ("none" if home else "no_updates") and bool(desk.facts()["trouble"]) is not home


@pytest.mark.parametrize("missed", [2, 6])
def test_who_picks_the_older_version_at_every_start_gets_updates(desk, monkeypatch, missed):
    """0.1.10 passes its check, but the screen stays black. Every MISSED days nobody is quick enough at the boot menu, and it starts once more, for some minutes, before 0.1.9 is picked. Its own update of the
    day may run in them, also to its end."""
    clock = [1766000000.0]
    monkeypatch.setattr(desk.time, "time", lambda: clock[0])
    for n in range(1, 20):
        if n == 1 or n % missed == 0:
            pc = on(desk, Net([dep(NEW, BAD, booted=True), dep(OLD, GOOD)]))
            pc.names = BAD, NEW
            assert desk.main(["x", "record"]) == 0 and (n == 1 or day(desk, pc))
            pc = picked(desk, (NEW, BAD), (OLD, GOOD), (NEXT, NEWER))
        if day(desk, pc):
            break
        clock[0] += 86400
    assert n == 8


def test_after_the_week_updates_come_every_day_also_beside_a_pinned_version(desk, monkeypatch):
    """0.1.10 is pinned and starts by itself; 0.1.9 is picked at every start. Once an update came, 0.1.9 is the version in use, and the next one does not wait another week."""
    clock = [1766000000.0]
    monkeypatch.setattr(desk.time, "time", lambda: clock[0])
    pc, came = picked(desk, (NEW, BAD), (OLD, GOOD), (NEXT, NEWER)), []
    pc.deps[0]["pinned"] = True
    for n in range(20):
        pc.names = "sha256:" + f"{n:064x}", NEWER                                            # a new one each day
        assert desk.main(["x", "record"]) == 0
        came.append(day(desk, pc))
        if came[-1]:                                                                        # the restart, and 0.1.9 is picked again
            pc.deps = [pc.deps[0] | {"staged": False}, *(d for d in pc.deps[1:] if d["booted"]), *(d for d in pc.deps[1:] if d.get("pinned"))]
        clock[0] += 86400
    assert came == [False] * 7 + [True] * 13 and [d["version"] for d in pc.deps] == [NEWER, OLD, NEW]


@pytest.mark.parametrize("tool", PROGRAMS)
def test_after_the_week_the_settings_are_in_the_version_that_updated(desk, monkeypatch, tool):
    """0.1.10 was in use, 0.1.9 for the last eight days. Its update is written; before that one ran, the pinned 0.1.8 is picked. The settings are 0.1.9's, and the update has them."""
    clock = [1766000000.0]
    monkeypatch.setattr(desk.time, "time", lambda: clock[0])
    pc = picked(desk, (NEW, BAD), (OLD, GOOD), (NEXT, NEWER))
    pinned = dep(v("0.1.8"), "sha256:" + "8" * 64) | {"pinned": True}
    pc.deps.append(pinned)
    while not day(desk, pc, tool=tool):
        clock[0] += 86400
    assert desk.ran_before() == GOOD
    pc = on(desk, Net([dep(NEWER, NEXT), dep(OLD, GOOD), pinned | {"booted": True}]))
    pc.names = "sha256:" + "7" * 64, v("0.1.12")
    assert desk.main(["x", "record"]) == 0 and not day(desk, pc, tool=tool) and lies_there(pc, NEXT)


@pytest.mark.parametrize("back", [True, False], ids=["back before the restart", "written and not started"])
def test_a_version_that_did_not_run_last_holds_nothing_up(fu, back):
    """`back` was asked in 0.1.10 and 0.1.9 starts next; or the update to 0.1.10 was written, and somebody picked 0.1.9 before it ran. The settings are the running version's."""
    running, first = ((NEW, BAD), (OLD, GOOD)) if back else ((OLD, GOOD), (NEW, BAD))
    on(fu, Net([dep(*running, booted=True)]))
    assert fu.main(["x", "record"]) == 0
    pc = Net([dep(*first), dep(*running, booted=True)])
    pc.names = (NEXT, NEWER)
    on(fu, pc)
    assert day(fu, pc) and pc.next_start() == NEXT and not fu.waits_file().exists()


@pytest.mark.parametrize("tool", PROGRAMS)
def test_an_update_waits_for_a_version_that_was_loaded_by_hand_and_has_not_run(fu, tool):
    """0.1.10 was in use. From 0.1.9 the person loaded another version by hand, which took its place, and then a pinned third one is picked. The note names 0.1.10, which is gone: so the first line counts
    as the one in use, and not as an update that has not run yet."""
    third, hand = "sha256:" + "3" * 64, "sha256:" + "4" * 64
    on(fu, Net([dep(NEW, BAD, booted=True), dep(OLD, GOOD), dep("45.20261125-tgos.0.1.8", third) | {"pinned": True}]))
    assert fu.main(["x", "record"]) == 0
    pc = Net([dep("45.20261215-tgos.0.1.12", hand), dep(OLD, GOOD), dep("45.20261125-tgos.0.1.8", third, booted=True) | {"pinned": True}])
    pc.names = NEXT, NEWER
    on(fu, pc)
    assert fu.main(["x", "record"]) == 0
    assert not day(fu, pc, tool=tool) and lies_there(pc, hand) and [d["container-image-reference-digest"] for d in pc.deps] == [hand, GOOD, third]


def test_the_page_names_a_version_that_is_not_tgos_and_a_developer_build_as_what_they_are(desk):
    bazzite = dep("44.20261220", BAD) | {"container-image-reference": "ostree-image-signed:docker://ghcr.io/ublue-os/bazzite:stable"}
    build = lambda d, **more: dep(NEW, d, **more) | {"container-image-reference": "ostree-image-signed:docker://ghcr.io/mattgrass2001-bit/tgos-dev:latest"}
    for first, now, called in ((bazzite, dep(NEW, GOOD, booted=True), "44.20261220 (not a TGOS version)"), (build(BAD), build(GOOD, booted=True), f"TGOS 0.1.10 pre-release (build {BAD[7:19]})")):
        desk.write_json(desk.waits_file(), {"format": desk.WAITS_FORMAT, "for": desk.entry_of(first), "days": 8, "last": int(desk.time.time())})
        assert desk.at_stake([first, now], now).startswith(f"The next new version replaces {called} and the settings") and desk.at_stake([first, now], now).endswith(f"restart the PC now. {called} starts then.")
        assert f"The restart removes {called} with the settings" in desk.at_stake([dep(NEWER, NEXT, staged=True), first, now], now)


@pytest.mark.parametrize("tool", PROGRAMS)
def test_what_a_person_loaded_in_the_picked_version_is_updated_as_ever(fu, tool):
    """`sudo bootc upgrade` there: the place of the other version is taken already."""
    pc = picked(fu, (NEW, BAD), (OLD, GOOD), (NEXT, NEWER))
    assert not day(fu, pc, tool=tool)
    pc.deps.insert(0, dep(NEW, BAD, staged=True))
    assert day(fu, pc, tool=tool) and pc.next_start() == NEXT and not fu.waits_file().exists()


def test_the_page_says_what_becomes_of_the_settings_after_the_week_too(desk, monkeypatch):
    """The update has worked then, so what the last run noted says nothing."""
    clock, x = [1766000000.0], "TGOS 0.1.10"
    monkeypatch.setattr(desk.time, "time", lambda: clock[0])
    monkeypatch.setenv("SERVICE_RESULT", "success")
    said = lambda: desk.facts()["trouble"]
    pc = picked(desk, (NEW, BAD), (OLD, GOOD), (BAD, NEW))
    for _ in range(7):
        assert not day(desk, pc) and said().startswith("Updates wait for a restart")
        assert desk.main(["x", "record"]) == 0 and said().startswith("Updates wait for a restart")        # it is picked once more
        clock[0] += 86400
    for _ in range(3):
        assert not day(desk, pc) and lies_there(pc, BAD)
        assert said() == (f"The next new version replaces {x} and the settings that you changed there, because updates have waited for 7 days. To keep them, restart the PC now. {x} starts then.")
        assert any(m.startswith("an update has waited here on 7 days for 45.20261207-tgos.0.1.10") for p, m in desk.logged if p == 4)
        clock[0] += 86400
    pc.names = NEXT, NEWER
    assert day(desk, pc) and pc.next_start() == NEXT
    assert said() == (f"The restart removes {x} with the settings that you changed there. To keep them, run `sudo ostree admin set-default 1` in Terminal, then restart. {x} starts then.")
    for unit in ("uupd-manual", "uupd", "uupd"):                                             # every later run too, for as long as nobody restarts the PC
        assert day(desk, pc, unit) and pc.next_start() == NEXT and said().startswith(f"The restart removes {x} with the settings"), unit
        clock[0] += 86400
    pc.run(["ostree", "admin", "set-default", "1"])
    assert lies_there(pc, BAD) and said().startswith("The next new version replaces")
    pc.deps[0]["pinned"] = True
    assert said() == ""


def test_a_pinned_version_keeps_its_settings(desk, monkeypatch):
    monkeypatch.setenv("SERVICE_RESULT", "success")
    pc = picked(desk, (NEW, BAD), (OLD, GOOD), (NEXT, NEWER))
    pc.deps[0]["pinned"] = True
    assert not day(desk, pc) and desk.facts()["trouble"].endswith(" Restart the PC: after seven days of waiting updates go on, and 0.1.10 stays in the boot menu with those settings.")


def test_ujust_update_says_that_the_update_waits(fu):
    """Bazzite's `ujust update` prints from the unit's journal what is JSON with one of three names, and "completed" at the end."""
    pc = picked(fu, (NEW, BAD), (OLD, GOOD), (NEXT, NEWER))
    fu.logged.clear()
    assert not day(fu, pc)
    shown = subprocess.run(["jq", "-r", "-R", 'fromjson? | [(.title, .output, .description) | select(.)] | join(" ")'], input="\n".join(m for _, m in fu.logged), capture_output=True, text=True, check=True).stdout
    assert shown.startswith("Updates wait for a restart, because") and shown.count("\n") == 1


def test_the_page_updates_says_what_to_do(desk, monkeypatch):
    clock = [1766000000.0]
    monkeypatch.setattr(desk.time, "time", lambda: clock[0])
    pc = picked(desk, (NEW, BAD), (OLD, GOOD), (NEXT, NEWER))
    monkeypatch.setenv("SERVICE_RESULT", "success")
    monkeypatch.setattr(desk, "SOURCE", FILES.parents[1] / "data/update-source.json")       # `held_back` would ask the page of releases with it
    assert not day(desk, pc) and desk.tries()["why"] == "waits"
    assert desk.daily()[1] == "Updates wait for a restart, because an update from this version would lose the settings that you changed in the one that starts next. " \
        "Restart the PC: after seven days of waiting updates go on, and those settings are lost."
    assert not any(c[0] == "curl" for c in pc.calls)
    pc.deps = [dep(NEW, BAD, booted=True), dep(OLD, GOOD)]
    assert desk.main(["x", "record"]) == 0 and desk.facts()["trouble"] == ""


@pytest.mark.parametrize("text", ["{", "[]", "{}", '{"format": "tgos-update-waits/1", "for": "ENTRY", "days": "1", "last": 1}', '{"format": "tgos-update-waits/0", "for": "ENTRY", "days": 9, "last": 1}',
                                  '{"format": "tgos-update-waits/1", "days": 9, "last": 1}', '{"format": "tgos-update-waits/1", "for": "ENTRY", "days": 9}',
                                  '{"format": "tgos-update-waits/1", "for": "ENTRY", "days": 9, "last": "x"}', '{"format": "tgos-update-waits/1", "for": "ENTRY", "last": 1}'])
def test_a_note_that_cannot_be_read_begins_the_week_anew(fu, text):
    pc = picked(fu, (NEW, BAD), (OLD, GOOD), (NEXT, NEWER))
    fu.waits_file().write_text(text.replace("ENTRY", fu.entry_of(pc.deps[0])))
    assert not day(fu, pc) and lies_there(pc, BAD) and fu.waits_note()["days"] == 1


def test_a_note_that_cannot_be_written_loses_no_settings(fu):
    pc = picked(fu, (NEW, BAD), (OLD, GOOD), (NEXT, NEWER))
    fu.waits_file().mkdir()
    assert not day(fu, pc) and lies_there(pc, BAD)
    assert any("update-waits.json cannot be written" in m for p, m in fu.logged if p == 4)


def test_what_ran_last_is_not_known(fu):
    """Then the version that starts next may well be it."""
    pc = picked(fu, (NEW, BAD), (OLD, GOOD), (NEXT, NEWER))
    fu.last_file().unlink()
    assert not day(fu, pc) and lies_there(pc, BAD)


def test_rpm_ostree_is_slow_once(fu, monkeypatch):
    pc, slow = picked(fu, (NEW, BAD), (OLD, GOOD), (NEXT, NEWER)), [True]
    real, naps = pc.run, []
    monkeypatch.setattr(fu, "run", lambda cmd, timeout=120: (_ for _ in ()).throw(subprocess.TimeoutExpired(cmd, 30)) if cmd[:2] == ["rpm-ostree", "status"] and slow and slow.pop() else real(cmd, timeout))
    monkeypatch.setattr(fu.time, "sleep", naps.append)
    assert fu.main(["x", "offered", "bootc"]) == UNWANTED and naps == [5]
    slow.append(True)
    assert fu.main(["x", "before", "uupd"]) == 0 and naps == [5, 5] and fu.before_file("uupd").exists()


def test_an_update_that_nobody_noted_stays(fu):
    """Without `before`'s note a person may have loaded it."""
    pc = picked(fu, (NEW, BAD), (OLD, GOOD), (NEXT, NEWER))
    pc.deps.insert(0, dep(NEWER, NEXT, staged=True))
    assert fu.main(["x", "after", "uupd"]) == 0 and pc.next_start() == NEXT


BY_HAND = {"hold": dep(OLD, GOOD, staged=True, checksum="e" * 64) | {"container-image-reference": REF.rsplit(":", 1)[0] + ":0.1.9"},
           "dev": dep(NEWER, "sha256:" + "d" * 64, staged=True) | {"container-image-reference": "ostree-image-signed:docker://ghcr.io/mattgrass2001-bit/tgos-dev:latest"},
           "package": dep(OLD, GOOD, staged=True, checksum="e" * 64) | {"requested-packages": ["cowsay"]}, "upgrade": dep(NEWER, NEXT, staged=True)}


@pytest.mark.parametrize("answers", [True, False], ids=["left out", "no answer"])
@pytest.mark.parametrize("what", BY_HAND)
def test_what_a_person_loads_while_the_update_runs_stays(fu, what, answers):
    """uupd is at the apps, for minutes, and the person runs `ujust tgos-updates hold` in the version that they picked, or loads something else."""
    pc = picked(fu, (NEW, BAD), (OLD, GOOD), (NEXT, NEWER))
    assert fu.main(["x", "before", "uupd"]) == 0
    pc.service = answers
    assert fu.main(["x", "offered", "bootc"]) == (UNWANTED if answers else 1)
    pc.service = True
    pc.deps.insert(0, dict(BY_HAND[what]))
    assert fu.main(["x", "after", "uupd"]) == 0
    assert (pc.deps[0] == BY_HAND[what]) == (answers or what != "upgrade")                    # the same address, another image: without an answer nobody can tell it from the update


def test_each_run_has_an_answer_of_its_own(fu, monkeypatch):
    """Yesterday's is none for today's update, and one of the updater app's is none for the daily update that runs beside it."""
    pc = picked(fu, (NEW, BAD), (OLD, GOOD), (NEXT, NEWER))
    assert not day(fu, pc) and not list(fu.BEFORE.glob("update-asked*"))
    fu.answered("waits")                                                                     # the PC lost its power, or `after` was killed
    assert fu.main(["x", "before", "uupd"]) == 0
    upgrade(pc, "bootc", NEXT, NEWER)
    assert fu.main(["x", "after", "uupd"]) == 0 and lies_there(pc, BAD)

    def run(which, *args):
        monkeypatch.setenv("INVOCATION_ID", which * 32)
        return fu.main(["x", *args])
    assert run("a", "before", "uupd") == 0 and run("a", "offered", "bootc") == UNWANTED      # the daily update is at the apps
    assert run("b", "before", "uupd-manual") == 0 and run("b", "after", "uupd-manual") == 0  # uupd's lock ends the second one at once
    pc.deps.insert(0, dict(BY_HAND["upgrade"]))
    assert run("a", "after", "uupd") == 0 and pc.next_start() == NEXT
    pc.deps.pop(0)
    assert run("a", "before", "uupd") == 0
    upgrade(pc, "bootc", NEXT, NEWER)                                                        # no answer; and while `after` waits for rpm-ostree, the second one asks
    fu.remember({"digest": NEXT, "info": None, "refused": False})
    assert run("b", "before", "uupd-manual") == 0 and run("b", "offered", "bootc") == UNWANTED
    assert run("a", "after", "uupd") == 0 and run("b", "after", "uupd-manual") == 0 and lies_there(pc, BAD)


def test_an_update_that_could_not_be_removed_is_removed_by_the_next_run(fu, monkeypatch):
    """It is no person's, although it is loaded when the next question comes."""
    pc = picked(fu, (NEW, BAD), (OLD, GOOD), (NEXT, NEWER))
    real, broken = pc.run, [True]
    monkeypatch.setattr(fu, "run", lambda cmd, timeout=120: (_ for _ in ()).throw(subprocess.TimeoutExpired(cmd, 120)) if broken and cmd[:3] == ["ostree", "admin", "set-default"] else real(cmd, timeout))
    assert fu.main(["x", "before", "uupd"]) == 0
    upgrade(pc, "bootc", NEXT, NEWER)
    assert fu.main(["x", "after", "uupd"]) == 1 and pc.next_start() == NEXT
    broken.clear()
    assert not day(fu, pc, unit="uupd-manual") and lies_there(pc, BAD)


@pytest.mark.parametrize("names", [(BAD, NEW), (NEXT, NEWER)], ids=["left", "goes on"])
def test_after_the_seven_days_too_what_a_person_loads_stays(fu, monkeypatch, names):
    """The person runs `sudo bootc upgrade`, and gets the version that starts next once more: they asked for it."""
    clock = [1766000000.0]
    monkeypatch.setattr(fu.time, "time", lambda: clock[0])
    pc = picked(fu, (NEW, BAD), (OLD, GOOD), names)
    for _ in range(7):
        assert not day(fu, pc)
        clock[0] += 86400
    assert fu.main(["x", "before", "uupd"]) == 0
    assert fu.main(["x", "offered", "bootc"]) == (UNWANTED if names[0] == BAD else 0) and fu.answered() == ("left" if names[0] == BAD else "goes on")
    pc.deps.insert(0, dep(NEW, BAD, staged=True))
    assert fu.main(["x", "after", "uupd"]) == 0 and pc.deps[0]["staged"]


@pytest.mark.parametrize("whose", ["running", "first", "neither"])
def test_without_an_answer_the_address_tells_an_update_from_a_persons_load(fu, whose):
    """A developer build starts next, and the tested version was picked. bootc follows the running version's address, rpm-ostree the first entry's."""
    dev, held = BY_HAND["dev"]["container-image-reference"], BY_HAND["hold"]["container-image-reference"]
    pc = picked(fu, (NEW, BAD), (OLD, GOOD), (NEXT, NEWER))
    pc.deps[0]["container-image-reference"] = dev
    assert fu.main(["x", "before", "uupd"]) == 0
    pc.deps.insert(0, dep(NEWER, NEXT, staged=True) | {"container-image-reference": {"running": REF, "first": dev, "neither": held}[whose]})
    assert fu.main(["x", "after", "uupd"]) == 0 and lies_there(pc, BAD) == (whose != "neither")


def test_the_notes_that_cannot_be_written_or_removed_stop_nothing(fu, monkeypatch):
    """A full or read-only disk: what must not start is still removed, and `put-first` has done its work."""
    pc = pc_with(fu, dep(NEW, BAD), running=OLD, names=(BAD, NEW))
    failed(fu, pc)
    fu.waits_file().mkdir()
    assert fu.main(["x", "before", "uupd"]) == 0
    upgrade(pc, "bootc", BAD, NEW)
    assert fu.main(["x", "after", "uupd"]) == 0 and pc.next_start() == GOOD
    fu.save([])
    pc = picked(fu, (NEW, BAD), (OLD, GOOD), (NEXT, NEWER))
    monkeypatch.setattr(fu, "updating", lambda: False)
    real = fu.write_json
    monkeypatch.setattr(fu, "write_json", lambda p, d: (_ for _ in ()).throw(OSError(28, "No space left on device")) if p == fu.last_file() else real(p, d))
    assert fu.main(["x", "put-first"]) == 0 and pc.deps[0]["booted"]
    assert all(any(what in m for p, m in fu.logged if p == 4) for what in ("update-waits.json cannot be removed", "is the version in use now could not be noted"))


def test_put_first_does_its_work_when_rpm_ostree_is_silent_afterwards(fu, monkeypatch):
    pc = picked(fu, (NEW, BAD), (OLD, GOOD), (NEXT, NEWER))
    monkeypatch.setattr(fu, "updating", lambda: False)
    monkeypatch.setattr(fu.time, "sleep", lambda s: None)
    monkeypatch.setattr(fu, "patiently", lambda times: (_ for _ in ()).throw(subprocess.TimeoutExpired(["rpm-ostree"], 30)))
    assert fu.main(["x", "put-first"]) == 0 and pc.deps[0]["booted"] and any("whether the running version starts next could not be read" in m for p, m in fu.logged if p == 4)


@pytest.mark.parametrize("answers", [True, False], ids=["an answer", "no answer"])
@pytest.mark.parametrize("what", BY_HAND)
def test_what_a_person_loads_right_before_the_question_stays(fu, what, answers):
    pc = picked(fu, (NEW, BAD), (OLD, GOOD), (NEXT, NEWER))
    assert fu.main(["x", "before", "uupd"]) == 0
    pc.deps.insert(0, dict(BY_HAND[what]))
    pc.broken = None if answers else subprocess.CalledProcessError(1, ASKED, "", "no route to host")
    assert fu.main(["x", "offered", "bootc"]) == (0 if answers else 1)
    assert fu.main(["x", "after", "uupd"]) == 0 and pc.deps[0] == BY_HAND[what]


@pytest.mark.parametrize("tool", PROGRAMS)
def test_a_kernel_parameter_with_which_the_pc_does_not_start_holds_nothing_up(desk, tool):
    """GRUB started the same image without it after four starts that did not end, and the entry with it stays the first one (KI-417). The update takes its place, and the PC is well again."""
    on(desk, Net([dep(NEW, GOOD, booted=True)]))
    assert desk.main(["x", "record"]) == 0
    pc = Net([dep(NEW, GOOD) | {"serial": 1}, dep(NEW, GOOD, booted=True) | {"serial": 0}])
    pc.names = (NEXT, NEWER)
    on(desk, pc)
    assert desk.main(["x", "record"]) == 0
    assert day(desk, pc, tool=tool) and pc.next_start() == NEXT


def test_a_kernel_parameter_with_which_it_starts_is_waited_for(desk):
    """And the other line of the boot menu, the same image without it, was picked. 0.1.10 noted no entry: there the image counts."""
    pc = picked(desk, (NEW, GOOD), (NEW, GOOD), (NEXT, NEWER))
    pc.deps[0]["serial"], pc.deps[1]["serial"] = 1, 0
    desk.last_file().write_text(json.dumps({"format": desk.LAST_FORMAT, "digest": GOOD, "version": NEW}))
    assert not day(desk, pc)
    on(desk, Net([pc.deps[0] | {"booted": True}, pc.deps[1] | {"booted": False}]))
    assert desk.main(["x", "record"]) == 0 and json.loads(desk.last_file().read_text())["entry"].endswith(".1")
    on(desk, pc)
    assert not day(desk, pc)


@pytest.mark.parametrize("tool", PROGRAMS)
@pytest.mark.parametrize("how", ["back", "put-first", "bootc rollback"])
def test_kept_without_a_restart_and_then_the_other_one_once(fu, tool, how, monkeypatch):
    """0.1.9 is picked and kept: "no restart is needed". A password is changed there. At the next restart 0.1.10 is picked, once, and the daily update runs there."""
    pc = picked(fu, (NEW, BAD), (OLD, GOOD), (NEXT, NEWER))
    monkeypatch.setattr(fu.os, "geteuid", lambda: 0)
    if how == "back":
        assert fu.main(["x", "back-now", BAD, fu.entry_of(pc.deps[1])]) == 0
    elif how == "put-first":
        monkeypatch.setattr(fu, "updating", lambda: False)
        assert fu.main(["x", "put-first"]) == 0
    else:
        pc.deps.reverse()
        pc.names = (GOOD, OLD)
        assert day(fu, pc, tool=tool)                                                        # nothing new that day
        pc.names = (NEXT, NEWER)
    assert pc.deps[0]["version"] == OLD and pc.deps[0]["booted"]
    for d in pc.deps:
        d["booted"] = d["version"] == NEW
    assert fu.main(["x", "record"]) == 0
    assert not day(fu, pc, tool=tool) and lies_there(pc, GOOD)


def test_before_the_check_of_this_start_nothing_is_noted(desk):
    """An update right after the first start of a new version: `record` still has to tell of it."""
    on(desk, Net([dep(OLD, GOOD, booted=True)]))
    assert desk.main(["x", "record"]) == 0
    on(desk, Net([dep(NEW, BAD, booted=True), dep(OLD, GOOD)]))
    desk.note_file().unlink()
    assert desk.main(["x", "before", "uupd"]) == 0 and desk.ran_before() == GOOD
    assert started(desk, [dep(NEW, BAD, booted=True), dep(OLD, GOOD)])[0] == "updated" and desk.ran_before() == BAD


@pytest.mark.parametrize("how", ["back", "bootc rollback"])
def test_the_page_says_nothing_more_once_the_version_is_kept(desk, monkeypatch, how):
    pc = picked(desk, (NEW, BAD), (OLD, GOOD), (NEXT, NEWER))
    pc.uupd = json.dumps({"level": "INFO", "msg": "x", "module": "system", "exit_code": 0}) + "\n"
    monkeypatch.setenv("SERVICE_RESULT", "success")
    monkeypatch.setattr(desk.os, "geteuid", lambda: 0)
    assert not day(desk, pc) and desk.facts()["trouble"].startswith("Updates wait for a restart")
    if how == "back":
        assert desk.main(["x", "back-now", BAD, desk.entry_of(pc.deps[1])]) == 0
    else:
        pc.deps.reverse()
    assert desk.facts()["trouble"] == ""


def test_a_run_that_did_not_ask_changes_nothing_on_the_page(desk, monkeypatch):
    """uupd ended before the system's part, or the question had no answer and nothing was loaded: the updates still wait."""
    pc = picked(desk, (NEW, BAD), (OLD, GOOD), (NEXT, NEWER))
    pc.uupd = json.dumps({"level": "INFO", "msg": "x", "module": "system", "exit_code": 0}) + "\n"
    monkeypatch.setenv("SERVICE_RESULT", "success")
    assert not day(desk, pc)
    assert desk.main(["x", "before", "uupd"]) == 0 and desk.main(["x", "after", "uupd"]) == 0 and desk.tries()["why"] == "waits"
    assert desk.main(["x", "before", "uupd"]) == 0 and desk.answered("goes on") and desk.main(["x", "after", "uupd"]) == 0 and desk.tries()["why"] == ""
    pc.deps = [dep(NEW, BAD), dep(OLD, GOOD, booted=True)]
    assert not day(desk, pc) and desk.tries()["why"] == "waits"
    pc.deps = [dep(NEW, BAD, booted=True), dep(OLD, GOOD)]                                  # in the version that starts next nothing waits
    assert desk.main(["x", "before", "uupd"]) == 0 and desk.main(["x", "after", "uupd"]) == 0 and desk.tries()["why"] == ""


def test_a_version_that_was_written_and_never_ran_may_come_once_more(fu):
    """With the settings of today. It has none of its own that anybody made."""
    on(fu, Net([dep(OLD, GOOD, booted=True)]))
    assert fu.main(["x", "record"]) == 0
    pc = Net([dep(NEW, BAD), dep(OLD, GOOD, booted=True)])
    pc.names = (BAD, NEW)
    on(fu, pc)
    assert day(fu, pc) and pc.deps[0]["staged"] and pc.next_start() == BAD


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
