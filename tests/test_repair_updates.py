"""KI-609: `ujust tgos-updates repair`, for an update system that stops at a version's record that is gone or damaged. The program runs here as it is in the image. A small folder stands for ostree's
store, and stand-ins for the commands that need a real one; that ostree and bootc work again after these steps is in evidence/recovery-round-13/ and a case of the lab (lab/edge-cases.py)."""
import hashlib
import json
import os
import re
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
PROGRAM = ROOT / "image/files/usr/libexec/tgos/tgos-repair-updates"
ADDRESS = "ostree-image-signed:docker://ghcr.io/mattgrass2001-bit/tgos"
DIGEST = {"runs": "sha256:" + "1" * 64, "noted": "sha256:" + "2" * 64}


class Store:
    """A PC with the versions RUNS (it runs), OLD and PINNED. `pulls`: whether the image comes ("late": it comes, and ostree stops after it, at another version's missing record); `answers`: whether it
    helps; `broken`: versions, layers and packages of which a list of a folder is gone; ostree stops at them until the last one has left. A piece of this image comes back with the load. `other_build`: the
    server has another build under this version's number, so the record does not come. `layers`: those of each version's image; bootc stops ("Missing base image ref") while one of a version in the menu has
    no note. `staged`: the version OLD is an update that is loaded for the next start."""

    def __init__(self, at):
        self.at, self.calls = at, at / "calls"
        self.names = {who: hashlib.sha256(f"record of {who}".encode()).hexdigest() for who in ("runs", "old", "pinned")}
        for who, name in self.names.items():
            path = self.record(who)
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(f"record of {who}")
            (at / f"ostree/deploy/default/deploy/{name}.0/usr/libexec/tgos").mkdir(parents=True)
            (at / f"ostree/deploy/default/deploy/{name}.0/usr/libexec/tgos/tgos-repair-updates").touch()
        self.origin = at / f"ostree/deploy/default/deploy/{self.names['runs']}.0.origin"
        for who in self.names:
            self.origin_of(who).write_text(f"[origin]\ncontainer-image-reference={ADDRESS}:stable\n")
        (at / "os-release").write_text('NAME="TGOS"\nOSTREE_VERSION="45.20261221-tgos.0.9.0"\n')
        (at / "image-info.json").write_text(f'{{"tgos_version": "0.9.0", "update_source": "{ADDRESS}:stable"}}')
        (at / "boot_id").write_text("this-start\n")
        (at / "last-start.json").write_text(f'{{"digest": "{DIGEST["noted"]}", "version": "45.20261221-tgos.0.9.0"}}')
        (at / "tools").mkdir()

    def origin_of(self, who):
        return self.at / f"ostree/deploy/default/deploy/{self.names[who]}.0.origin"

    def record(self, who):
        name = self.names[who]
        return self.at / f"repo/objects/{name[:2]}/{name[2:]}.commit"

    def object(self, kind, says, content=None):
        """An object of the store with the name of SAYS, and with CONTENT."""
        name = hashlib.sha256(says.encode()).hexdigest()
        path = self.at / f"repo/objects/{name[:2]}/{name[2:]}.{kind}"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(says if content is None else content)
        return path

    def run(self, answer="y\n", pulls=True, answers: bool | str = True, prune="", updating="inactive", server=True, broken=(), rpm_ostree="exit 0", packages=(), checked=False, no_image_below=(), with_packages=(), bases=(), other_build=False, status=":", layers=(), staged=False, tools=()):
        repo, runs, old, pinned = self.at / "repo", self.names["runs"], self.names["old"], self.names["pinned"]
        ref = lambda x: self.names[x.rstrip("^")] + x[len(x.rstrip("^")):] if x.rstrip("^") in self.names else (x if "/" in x else f"ostree/container/blob/sha256_3A_{x}")
        own = pulls and "=" not in (self.origin.read_text() if self.origin.exists() else "").partition("stable")[2]            # a piece of the running version, which the load brings unless it was changed here
        leaves = {"old": "admin undeploy 1", "pinned": "admin undeploy 2"}
        lost = {ref(x): leaves.get(x.rstrip("^")) or ("container image pull" if x in ("aa", "bb") or x == "runs" and own else f"--delete.* {ref(x)}$") for x in broken}
        below = {self.names[x] + "^": leaves[x] for x in no_image_below}                     # nobody but rpm-ostree says it
        gone = "\n".join(f'case "${{@: -1}}" in "{name}") grep -qE -- "{by}" {self.calls} || exit 1 ;; esac' for name, by in (lost | below).items())
        manifests, note = dict(layers), lambda x: f"ostree refs --repo={repo} --delete ostree/container/blob/sha256_3A_{x}"
        has_note = lambda x: f"! tac {self.calls} | grep -m1 -E 'image pull|sha256_3A_{x}$' | grep -q delete" if x in ("aa", "bb") else f"! grep -qxF '{note(x)}' {self.calls}"
        for who in ("old", "pinned"):
            (self.at / f"manifest-{who}").write_text("'" + json.dumps({"layers": [{"digest": f"sha256:{x}"} for x in manifests.get(who, ())]}) + "'\n")
        missing = " ".join(f"grep -q '{leaves[who]}' {self.calls} || {{ {has_note(x)}; }} || {{ echo 'error: Status: Missing base image ref ostree/container/blob/x' >&2; exit 1; }};" for who, of in manifests.items() for x in of)
        stand_ins = {
            "ostree": f'''echo "ostree $*" >>{self.calls}
case "$*" in
"admin status") {status}; {f"grep -q 'undeploy 0' {self.calls} || echo '  default {old}.0 (staged)'; echo '* default {runs}.0'" if staged else f"printf '* default {runs}.0{chr(92)}n    origin: x{chr(92)}n  default {old}.0 (rollback){chr(92)}n    origin: x{chr(92)}n  default {pinned}.0{chr(92)}n    origin: x{chr(92)}n    Pinned: yes{chr(92)}n'"} ;;
"checksum "*) sha256sum "$2" | sed 's/ .*//' ;;
"show --repo={repo} --print-metadata-key=ostree.manifest {old}") cat {self.at}/manifest-old ;;
"show --repo={repo} --print-metadata-key=ostree.manifest {pinned}") cat {self.at}/manifest-pinned ;;
"show --repo={repo} --print-metadata-key=ostree.manifest-digest {runs}") echo "'{DIGEST["runs"]}'" ;;
"show --repo={repo} --print-metadata-key=rpmostree.clientlayer "*) case "$4" in {"|".join(self.names[x] for x in (*no_image_below, *with_packages)) or "none"}) echo true ;; *) exit 1 ;; esac ;;
"rev-parse "*) echo "${{@: -1}}" ;;
"refs --repo={repo} --list ostree/container/image") {"echo ostree/container/image/x" if pulls else ":"} ;;
"refs --repo={repo} --list rpmostree/base") {f"printf '%s{chr(92)}n' {' '.join(bases)}" if bases else ":"} ;;
"refs --repo={repo} --list ostree/container/blob") {" ".join(f"if {has_note(x)}; then echo ostree/container/blob/sha256_3A_{x}; fi;" for x in ("aa", "bb", "cc", "dd"[:2 * bool(manifests)]) if x)} : ;;
"refs --repo={repo} --list rpmostree/pkg") echo "{chr(10).join(packages)}" ;;
"prune "*) {f"echo {prune!r} >&2; exit 1" if prune else ""}
{" && ".join(f"grep -qE -- '{by}' {self.calls}" for by in lost.values()) or ":"} || {{ echo "error: No such metadata object ab.dirtree" >&2; exit 1; }} ;;
"ls --repo={repo} -R "*) {gone}
: ;;
"container image pull "*) {f"printf 'record of runs' >{self.record('runs')}" if pulls and not other_build else ":"}; exit {0 if pulls is True else 1} ;;
esac''',
            "skopeo": f'echo "skopeo $*" >>{self.calls}; echo \'{{"layers": [{{"digest": "sha256:aa"}}, {{"digest": "sha256:bb"}}]}}\'; exit {0 if server else 1}', "bootc": f"{missing}{':' if answers is True else f'echo {answers!r} >&2; false'}", "rpm-ostree": rpm_ostree,
            "systemctl": f'''case "$*" in
"is-active -q greenboot-success.target") exit {0 if checked else 3} ;;
is-active*) printf '{updating}\\ninactive\\n' ;;
start*) echo "systemctl $*" >>{self.calls} ;;
esac''', "systemd-cat": 'shift 2; exec "$@"', "updates": f'echo "updates $*" >>{self.calls}; echo "said by updates"', "mount": "exit 0", "sleep": "exit 0", "unshare": 'shift 2; exec bash "$@"', **dict(tools)}
        for name, body in stand_ins.items():
            (self.at / "tools" / name).write_text(f"#!/bin/bash\n{body}\n")
            (self.at / "tools" / name).chmod(0o755)
        text = PROGRAM.read_text()
        for a, b in (("REPO=/ostree/repo", f"REPO={repo}"), ("DEPLOY=/ostree/deploy CMDLINE=/proc/cmdline BOOT_ID=/proc/sys/kernel/random/boot_id NOTE=/run/tgos/update-notice.json", f"DEPLOY={self.at}/ostree/deploy CMDLINE={self.at}/cmdline BOOT_ID={self.at}/boot_id NOTE={self.at}/update-notice.json"), ('"/sysroot$(', f'"{self.at}/sysroot$('), ("UPDATES=/usr/libexec/tgos/tgos-failed-updates", f"UPDATES={self.at}/tools/updates"), ("/usr/lib/os-release", f"{self.at}/os-release"), ("/usr/share/tgos/", f"{self.at}/"), ("/var/lib/tgos/", f"{self.at}/"),
                     ("[[ $EUID == 0 ]] ||", "[[ 0 == 0 ]] ||"), ('[[ $EUID != 0 ]] || exec "$0" now', 'exec bash "$0" now')):
            assert text.count(a) == (2 if a == "/usr/share/tgos/" else 1), a
            text = text.replace(a, b)
        (self.at / "program").write_text(text)
        self.calls.write_text("")
        r = subprocess.run(["bash", self.at / "program"], input=answer, capture_output=True, text=True, env={**os.environ, "PATH": f"{self.at / 'tools'}:{os.environ['PATH']}"})
        assert not r.stderr, r.stderr
        return r, [c for c in self.calls.read_text().splitlines() if not re.match("ostree (admin status|show|rev-parse|prune|ls|checksum|refs .*--list)", c)]


@pytest.fixture
def pc(tmp_path):
    return Store(tmp_path)


def steps(pc, digest, *layers):
    """What it does on every PC: only the notes on LAYERS that aren't whole go."""
    return [f"skopeo inspect --no-tags --raw docker://ghcr.io/mattgrass2001-bit/tgos@{digest}", f"ostree refs --repo={pc.at}/repo --delete ostree/container/image",
            *(NOTE.format(pc.at, x) for x in layers), f"ostree container image pull {pc.at}/repo {ADDRESS}@{digest}"]


NOTE = "ostree refs --repo={}/repo --delete ostree/container/blob/sha256_3A_{}"
GOES = "The other version on this PC is damaged too, and goes."


def leaves(pc, *whos, digest=DIGEST["runs"]):
    """The steps for a version that goes: GRUB's count is not about it anymore, and its accounts come along (D-565, D-496)."""
    return [c for who in whos for c in ("updates menu-turns", f"updates bring-from {pc.names[who]}.0 {pc.names['runs']}.0 {digest}", f"ostree admin undeploy {('runs', 'old', 'pinned').index(who)}")]


@pytest.mark.parametrize("damage", ["gone", "damaged"])
def test_the_running_versions_record_comes_back_with_the_very_image(pc, damage):
    """Not with the address's tag: that can name a newer version by now, whose image has another record. A damaged record goes first, or it would be taken for present."""
    pc.record("runs").unlink() if damage == "gone" else pc.record("runs").write_text("junk")
    r, calls = pc.run()
    assert r.returncode == 0 and calls == steps(pc, DIGEST["noted"]) and "Done: the update system answers again." in r.stdout
    assert "TGOS 0.9.0" in r.stdout and "and goes." not in r.stdout and pc.record("old").exists()


@pytest.mark.parametrize("damage", ["gone", "damaged"])
def test_another_version_without_a_good_record_goes(pc, damage):
    pc.record("old").unlink() if damage == "gone" else pc.record("old").write_text("junk")
    r, calls = pc.run()
    assert r.returncode == 0 and calls == steps(pc, DIGEST["runs"]) + leaves(pc, "old")
    asked = r.stdout.split("Repair it?")[0]
    assert "If the other version on this PC is damaged too, it goes, with the settings that were changed in it. Accounts that were made in a newer one come along." in asked
    assert f"{GOES}\nsaid by updates\n" in r.stdout


def test_no_version_goes_before_the_one_that_runs_is_whole_again(pc):
    """`ostree admin undeploy` tidies the store: files that only the missing record of the running version names would go, and that version reads them from there. The load can break off."""
    for who in ("runs", "old"):
        pc.record(who).unlink()
    r, calls = pc.run(pulls=False, broken=("bb",))
    assert r.returncode == 1 and calls == steps(pc, DIGEST["noted"], "bb") and "Run the same command again." in r.stdout
    r, calls = pc.run(pulls="late", broken=("bb",))
    assert r.returncode == 0 and calls == steps(pc, DIGEST["noted"], "bb") + leaves(pc, "old", digest=DIGEST["noted"]) and "All of TGOS 0.9.0 is there now" in r.stdout


def test_two_entries_of_the_running_version_share_its_record(pc):
    """A changed kernel parameter puts the same version into the boot menu once more. The load brings the record back for both."""
    pc.record("runs").unlink()
    pc.names["old"] = pc.names["runs"]
    r, calls = pc.run()
    assert r.returncode == 0 and calls == steps(pc, DIGEST["noted"]) and GOES not in r.stdout


@pytest.mark.parametrize("broken, goes", [(("cc", "old"), ["old"]), (("cc", "pinned"), ["pinned"]), (("cc", "old", "pinned"), ["pinned", "old"]), (("cc",), [])])
def test_a_version_whose_lists_are_not_all_there_goes_last_and_a_whole_one_stays(pc, broken, goes):
    """Its record is good, so nothing says before the image was loaded that the missing piece is its own. Its layers go first, or ostree stops at them while it removes the version."""
    r, calls = pc.run(broken=broken)
    assert r.returncode == 0 and calls == steps(pc, DIGEST["runs"]) + [NOTE.format(pc.at, "cc"), *leaves(pc, *goes)]
    assert r.stdout.count(GOES) == len(goes) and r.stdout.endswith("run: ujust update\n")


def test_only_the_version_whose_first_layer_is_lost_goes(pc):
    """bootc stops at the missing note and doesn't say whose layer it is. Every other version went, the whole one before this one too."""
    r, calls = pc.run(broken=("dd",), layers={"old": ("aa", "cc"), "pinned": ("dd", "bb")}.items())
    assert r.returncode == 0 and calls == steps(pc, DIGEST["runs"]) + [NOTE.format(pc.at, "dd"), *leaves(pc, "pinned")]


def test_a_layer_of_the_other_version_is_looked_at_also_when_nothing_stops_at_it(pc):
    """`ostree prune` and bootc pass over a lost file. The next update takes that layer as present, and stopped there after each "Done"."""
    r, calls = pc.run(broken=("cc",))
    assert r.returncode == 0 and calls == steps(pc, DIGEST["runs"]) + [NOTE.format(pc.at, "cc")] and GOES not in r.stdout


@pytest.mark.parametrize("damaged", [True, False])
def test_a_loaded_update_with_a_missing_file_does_not_come_into_the_boot_menu(pc, damaged):
    r, calls = pc.run(broken=("old",) if damaged else (), staged=True, prune="")
    gone = [c.replace("undeploy 1", "undeploy 0") for c in leaves(pc, "old")]
    assert calls[:len(steps(pc, DIGEST["runs"])) + 3] == steps(pc, DIGEST["runs"]) + (gone if damaged else [])
    assert ("The update that was loaded for the next start is damaged too, and goes." in r.stdout) == damaged


@pytest.mark.parametrize("holds", ["", None])
def test_another_version_that_does_not_say_where_it_came_from_goes(pc, holds):
    """rpm-ostree stops at such a file, and `ujust tgos-updates back`, which the repair advised, asks rpm-ostree."""
    pc.origin_of("old").write_text("") if holds is not None else pc.origin_of("old").unlink()
    r, calls = pc.run(rpm_ostree=f"grep -q 'undeploy 1' {pc.calls} || {{ echo 'error: Parsing origin' >&2; exit 1; }}")
    assert r.returncode == 0 and calls == steps(pc, DIGEST["runs"]) + leaves(pc, "old")


@pytest.mark.parametrize("packages", [False, True])
@pytest.mark.parametrize("holds", ["", None])
def test_this_version_knows_its_own_address(pc, holds, packages):
    pc.origin.write_text("") if holds is not None else pc.origin.unlink()
    r, calls = pc.run(with_packages=("runs",) if packages else (), rpm_ostree=f"grep -qxF 'container-image-reference={ADDRESS}:stable' {pc.origin}")
    assert r.returncode == 0 and calls[1:] == steps(pc, DIGEST["runs"])[1:] and pc.origin.read_text() == f"[origin]\ncontainer-image-reference={ADDRESS}:stable\n"
    assert ("They go with the next update. Add them again after it." in r.stdout) == packages


def test_every_other_version_goes_only_when_nothing_less_helps(pc):
    r, calls = pc.run(answers="error: Status: Missing base image ref ostree/container/blob/x")
    assert r.returncode == 1 and calls == steps(pc, DIGEST["runs"]) + [NOTE.format(pc.at, "cc"), *leaves(pc, "pinned", "old")]


@pytest.mark.parametrize("where", ["answers", "prune"])
def test_no_whole_version_goes_when_something_else_stops_the_update_system(pc, where):
    """Another program that holds the store for minutes, for example. The program called the older version damaged, and removed it."""
    r, calls = pc.run(**{where: "error: Locking repo exclusive failed: Resource temporarily unavailable"})
    assert r.returncode == 1 and calls == steps(pc, DIGEST["runs"]) and GOES not in r.stdout
    assert "still stops with this error: error: Locking repo exclusive failed: Resource temporarily unavailable\nRestart the PC, then run the same command again." in r.stdout


def test_an_update_that_starts_during_the_load_is_waited_for(pc):
    """The load takes up to an hour. No version goes while an update works on the same store."""
    pc.record("old").unlink()
    r, calls = pc.run(tools={"systemctl": f"[[ $1 != is-active ]] || {{ grep -q 'image pull' {pc.at}/calls && echo active || echo inactive; }}"}.items())
    assert r.returncode == 1 and calls == steps(pc, DIGEST["runs"]) and "An update has started meanwhile. Run the same command again when it has finished." in r.stdout


def test_a_second_try_goes_on_where_the_first_one_broke_off(pc):
    """The first load brought layer aa and broke off at bb. The second one must not load aa again."""
    pc.record("runs").unlink()
    r, calls = pc.run(pulls=False, broken=("aa", "bb"))
    assert r.returncode == 1 and calls == steps(pc, DIGEST["noted"], "aa", "bb")
    r, calls = pc.run(broken=("bb",))
    assert r.returncode == 0 and calls == steps(pc, DIGEST["noted"], "bb")


def test_a_damaged_list_goes_before_the_image_is_loaded(pc):
    """ostree takes a list of a folder without content for an empty folder. With one, the next update came without that folder's files, and they were tidied away under the running version,
    while this program had said "Done" (second review of KI-609). Files stay, whatever is in them."""
    good = [pc.object(kind, f"a good {kind}") for kind in ("dirtree", "dirmeta", "file")] + [pc.record("old")]
    bad = [pc.object("dirtree", "a", ""), pc.object("dirtree", "b", "junk"), pc.object("dirmeta", "c", ""), pc.object("commit", "a layer's record", "")]
    r, calls = pc.run()
    assert r.returncode == 0 and calls == steps(pc, DIGEST["runs"]) and not [b for b in bad if b.exists()] and all(g.exists() for g in good)


def test_a_file_that_the_disk_cannot_read_goes_so_that_its_layer_is_loaded_again(pc):
    """`ostree ls` finds only what is missing. The repair said "Done", and each next version took the damaged file along. An empty file is one that a power loss left, unless its name says that it is empty."""
    good, bad, left_empty, empty = pc.object("file", "good"), pc.object("file", "in a bad place"), pc.object("file", "was full", ""), pc.object("file", "", "")
    reads = f'for f; do [[ $f != {bad} ]] || {{ echo "cat: $f: Input/output error" >&2; bad=1; }}; done; [[ ! ${{bad-}} ]]'
    r, calls = pc.run(tools={"cat": reads}.items())
    assert r.returncode == 0 and calls == steps(pc, DIGEST["runs"]) and [f.exists() for f in (good, bad, left_empty, empty)] == [True, False, False, True]


def test_when_the_disk_cannot_be_read_in_many_places_nothing_goes(pc):
    file = pc.object("file", "x")
    r, calls = pc.run(tools={"cat": f'for n in {{1..1001}}; do echo "cat: {file}: Input/output error" >&2; done'}.items())
    assert r.returncode == 1 and file.exists() and len(calls) == 1 and "The disk can't be read in 1001 places, so nothing was changed. Copy your own files to another drive first." in r.stdout


def test_when_the_reading_is_cut_short_no_good_list_goes(pc):
    """The program that reads the lists is ended once, as without memory: everything that it didn't read looked damaged."""
    good = [pc.object("dirtree", f"list {n}") for n in range(9)] + [pc.record(who) for who in pc.names]
    ended = f'if [[ $# -gt 1 && ! -e {pc.at}/once ]]; then touch {pc.at}/once; kill -9 $$; fi; exec /usr/bin/sha256sum "$@"'
    r, calls = pc.run(tools={"sha256sum": ended}.items())
    assert r.returncode == 0 and (pc.at / "once").exists() and all(g.exists() for g in good) and calls == steps(pc, DIGEST["runs"])
    bad = pc.object("dirtree", "a", "")
    r, calls = pc.run(tools={"sha256sum": f'case "$*" in *dirtree) kill -9 $$ ;; esac; exec /usr/bin/sha256sum "$@"'}.items())
    assert r.returncode == 1 and "Run the same command again." in r.stdout and bad.exists() and len(calls) == 1


def test_a_layer_that_is_whole_keeps_its_note(pc):
    """Without the notes bootc gives no answer, and the load can break off: a PC without any damage then had no working update system."""
    r, calls = pc.run(pulls=False)
    assert r.returncode == 0 and calls == steps(pc, DIGEST["runs"]) and not [c for c in calls if "blob" in c]


def test_a_damaged_package_goes_from_the_store_and_no_version_does(pc):
    r, calls = pc.run(broken=("rpmostree/pkg/foo/1-1.x86__64",), packages=("rpmostree/pkg/bar/2-1.x86__64", "rpmostree/pkg/foo/1-1.x86__64"))
    assert r.returncode == 0 and calls == steps(pc, DIGEST["runs"]) + [f"ostree refs --repo={pc.at}/repo --delete rpmostree/pkg/foo/1-1.x86__64"]
    assert "The stored copy of the package foo is damaged too" in r.stdout and GOES not in r.stdout


def test_when_only_rpm_ostree_stops_no_version_goes(pc):
    """A wrong line in its settings, or a version whose rpm-ostree crashes: the older version is the way out then."""
    r, calls = pc.run(rpm_ostree="echo 'first line'; echo 'error: a fatal signal' >&2; exit 1")
    assert r.returncode == 1 and calls == steps(pc, DIGEST["runs"]) and GOES not in r.stdout
    assert "still stops with this error: error: a fatal signal\n" in r.stdout and "ujust tgos-updates back" in r.stdout


def test_rpm_ostree_gets_a_moment(pc):
    r, _ = pc.run(rpm_ostree=f"echo x >>{pc.at}/asked; [[ $(wc -l <{pc.at}/asked) -ge 3 ]]")
    assert r.returncode == 0


def test_a_version_with_packages_whose_image_lost_its_record_goes(pc):
    """rpm-ostree reads that record too, and neither bootc nor `ostree prune` says that it is gone. Seen with the base's own rpm-ostree."""
    r, calls = pc.run(rpm_ostree=f"grep -q undeploy {pc.calls}", no_image_below=("old",))
    assert r.returncode == 0 and calls == steps(pc, DIGEST["runs"]) + leaves(pc, "old")


def test_the_starts_of_the_next_update_are_counted_again(pc):
    """The check at this start passed without an answer (D-565), so TGOS noted nothing. An update that is loaded now and never starts would stay for good."""
    r, calls = pc.run(checked=True)
    assert r.returncode == 0 and calls == steps(pc, DIGEST["runs"]) + ["updates record", "systemctl start tgos-count-after-check.service"]
    assert (ROOT / "image/files/usr/lib/systemd/system/tgos-count-after-check.service").exists()


@pytest.mark.parametrize("note, again", [('"boot_id": "this-start", "kind": "went_back"', False), ('"boot_id": "this-start", "kind": "no_updates", "blind": true', True), ('"boot_id": "earlier", "kind": "none"', True)])
def test_a_start_is_noted_once(pc, note, again):
    """greenboot's words about its way back are still in the journal of this start, but the menu's second line is another version once the failed one has gone: the good older one was put on the list."""
    (pc.at / "update-notice.json").write_text(f"{{{note}}}")
    r, calls = pc.run(checked=True)
    assert r.returncode == 0 and calls == steps(pc, DIGEST["runs"]) + ["updates record"] * again + ["systemctl start tgos-count-after-check.service"]


def test_in_an_older_version_the_note_of_the_newer_one_is_not_taken(pc):
    """Picked in the boot menu, with its own record gone: the program loaded the newer version, up to 10 GB, and never got further."""
    pc.record("runs").unlink()
    (pc.at / "os-release").write_text("OSTREE_VERSION='45.20261215-tgos.0.8.0'\n")
    r, calls = pc.run()
    assert r.returncode == 1 and calls == [] and "choose the other version in the boot menu, and run the same command there" in r.stdout


def test_a_build_that_the_note_names_wrongly_is_said(pc):
    pc.record("runs").unlink()
    r, calls = pc.run(tools={"sha256sum": '[[ "$*" != *' + pc.names["runs"][2:] + '* ]] || { echo other; exit; }; exec /usr/bin/sha256sum "$@"'}.items())
    assert r.returncode == 1 and "is another build than the one that runs" in r.stdout and "undeploy" not in "".join(calls)


@pytest.mark.parametrize("pulls", [True, "late"])
def test_another_build_of_the_same_number_is_said_at_once(pc, pulls):
    """ostree's load ends with an error there, because it reads the running version's record at the end. So the program said "Run the same command again", each time after 10 GB."""
    pc.record("runs").unlink()
    r, calls = pc.run(pulls=pulls, other_build=True)
    assert r.returncode == 1 and "TGOS 0.9.0 is another build than the one that runs. Restart the PC, choose the other version in the boot menu, and run the same command there.\n" in r.stdout
    assert "undeploy" not in "".join(calls) and "Run the same command again" not in r.stdout


def test_a_load_that_broke_off_is_not_called_a_change_on_this_pc(pc):
    """All layers were there, and a list of the version itself was gone. The network dropped before that came. The person was sent to the other version, whose repair would have removed this one."""
    r, calls = pc.run(pulls=False, broken=("runs",))
    assert r.returncode == 1 and calls == steps(pc, DIGEST["runs"]) and "changed on this PC" not in r.stdout and "All of" not in r.stdout
    assert "Loading it didn't work (above). Run the same command again." in r.stdout


@pytest.mark.parametrize("folder, says", [("repair", "and run the same command there."), ("none", "and run these two commands there:\n  sudo ostree admin undeploy 0\n  sudo ostree refs --delete ostree/container/image\n"
                                                                                           "They remove TGOS 0.9.0 with the settings and accounts that were made in it. After them, `ujust update` works again."), ("none, and damaged", "says what else you can do."), ("no other", "says what else you can do.")])
def test_the_way_out_is_one_that_is_there(pc, folder, says):
    """0.1.10 has no `repair`. The person restarted into it for nothing, and was left with a new installation."""
    for who in ("old", "pinned"):
        there = pc.at / f"ostree/deploy/default/deploy/{pc.names[who]}.0"
        if folder.startswith("none"):
            (there / "usr/libexec/tgos/tgos-repair-updates").unlink()
        elif folder == "no other":
            shutil.rmtree(there)
    pc.origin.write_text(pc.origin.read_text() + "[packages]\nrequested=htop;\n")
    pc.record("runs").unlink()
    r, calls = pc.run(broken=("old", "pinned") if "damaged" in folder else ())
    assert r.returncode == 1 and calls == [] and says in r.stdout and ("Restart the PC" in r.stdout) == (folder in ("repair", "none")) and "doesn't have your change" not in r.stdout


def test_ostree_may_crash_before_the_damaged_records_are_gone(pc):
    """`ostree admin status` reads them all, and some end it. The start option names the running version as well."""
    pc.record("old").write_text("\0" * 4000)
    there = pc.at / f"ostree/deploy/default/deploy/{pc.names['runs']}.0"
    (pc.at / "sysroot/ostree/boot.1/default/x").mkdir(parents=True)
    (pc.at / "sysroot/ostree/boot.1/default/x/0").symlink_to(there)
    (pc.at / "cmdline").write_text("BOOT_IMAGE=(hd0,gpt2)/x root=UUID=1 ostree=/ostree/boot.1/default/x/0 rw\n")
    r, calls = pc.run(status=f"[[ ! -s {pc.record('old')} ]] || kill -SEGV $$")
    assert r.returncode == 0 and calls == steps(pc, DIGEST["runs"]) + leaves(pc, "old")


@pytest.mark.parametrize("holds, goes", [("\0" * 80, True), ("junk", True), ("", False), ("[origin]\ncontainer-image-reference=x\n", False)])
def test_a_damaged_origin_file_of_another_version_goes(pc, holds, goes):
    """ostree and bootc give no answer at all then. An empty file does no harm."""
    file = pc.at / f"ostree/deploy/default/deploy/{pc.names['old']}.0.origin"
    file.write_text(holds)
    r, _ = pc.run()
    assert r.returncode == 0 and file.exists() == (not goes) and pc.origin.exists()


def test_nothing_goes_when_this_version_cannot_be_whole_again(pc):
    """The program removed the other version first, and then advised to start it."""
    pc.origin.write_text(pc.origin.read_text() + "[packages]\nrequested=htop;\n")
    pc.record("old").unlink()
    r, calls = pc.run(broken=("runs",))
    assert r.returncode == 1 and calls == steps(pc, DIGEST["runs"]) and GOES not in r.stdout and "was changed on this PC" in r.stdout


def test_the_note_on_an_image_below_a_version_with_packages_goes(pc):
    """rpm-ostree keeps it after the version has gone, and `ostree prune` stopped at the missing list for good."""
    base = "rpmostree/base/1"
    r, calls = pc.run(broken=("old", base), bases=("rpmostree/base/0", base))
    assert r.returncode == 0 and calls == steps(pc, DIGEST["runs"]) + [f"ostree refs --repo={pc.at}/repo --delete {base}"] + leaves(pc, "old")


def test_a_whole_pinned_version_stays_when_the_image_below_another_ones_package_is_damaged(pc):
    """No version seemed damaged, so all of them went."""
    r, calls = pc.run(broken=("old^",), no_image_below=("old",))
    assert r.returncode == 0 and calls == steps(pc, DIGEST["runs"]) + leaves(pc, "old")


def test_without_the_server_a_damaged_list_stays(pc):
    bad = pc.object("dirtree", "a", "")
    assert pc.run(server=False)[0].returncode == 1 and bad.exists()


def test_with_good_records_the_image_is_loaded_all_the_same(pc):
    """Another piece can be missing, which the versions share. The layers that only the other version has stay known: without them bootc gives no answer for it."""
    r, calls = pc.run()
    assert r.returncode == 0 and calls == steps(pc, DIGEST["runs"])


@pytest.mark.parametrize("change, says", [({"answer": "\n"}, "Nothing changed."), ({"updating": "activating"}, "An update is running right now."), ({"server": False}, "The update server didn't answer")])
def test_nothing_changes_without_a_yes_during_an_update_or_without_the_server(pc, change, says):
    pc.record("old").unlink()
    r, calls = pc.run(**change)
    assert r.returncode == 1 and says in r.stdout and not [c for c in calls if c.startswith("ostree")]


def test_a_pc_that_does_not_know_its_build_is_left_alone(pc):
    pc.record("runs").unlink()
    (pc.at / "last-start.json").unlink()
    r, calls = pc.run()
    assert r.returncode == 1 and "nothing was changed" in r.stdout and calls == []


def test_added_packages_are_in_no_image(pc):
    """The version that runs was made on this PC then. With a good record the repair works as always; without one it would load 10 GB for nothing."""
    pc.origin.write_text(pc.origin.read_text() + "[packages]\nrequested=htop;\n")
    assert pc.run()[0].returncode == 0
    r, calls = pc.run(broken=("runs",))                     # a list of a package's own folder: nothing but this PC had it, and the other versions are no way out
    assert r.returncode == 1 and "because TGOS 0.9.0 was changed on this PC" in r.stdout and calls == steps(pc, DIGEST["runs"])
    pc.record("runs").unlink()
    r, calls = pc.run()
    assert r.returncode == 1 and "TGOS 0.9.0 was changed on this PC" in r.stdout and calls == []


@pytest.mark.parametrize("line, stops", [("regenerate-initramfs=true", True), ("initramfs-etc=/etc/x;", True), ("regenerate-initramfs=false", False), ("requested=", False)])
def test_start_files_made_on_this_pc_are_in_no_image_either(pc, line, stops):
    pc.origin.write_text(pc.origin.read_text() + f"[rpmostree]\n{line}\n")
    pc.record("runs").unlink()
    r, calls = pc.run()
    assert (r.returncode == 1 and calls == [] and "choose the other version in the boot menu" in r.stdout) if stops else r.returncode == 0


@pytest.mark.parametrize("change", [{"pulls": False}, {"answers": "error: something"}])
def test_what_did_not_help_is_said_with_the_next_step(pc, change):
    pc.record("runs").unlink()
    r, _ = pc.run(**change)
    assert r.returncode == 1 and "Done" not in r.stdout
    heading = re.search(r'"([^"]+)" on https://', r.stdout)[1]
    assert f'\n## "{heading}"\n' in (ROOT / "docs/when-something-goes-wrong.md").read_text()


def test_the_words_around_it():
    recipe, page = (ROOT / "image/files/usr/share/ublue-os/just/60-custom.just").read_text(), (ROOT / "docs/when-something-goes-wrong.md").read_text()
    helper = recipe.split('\ntgos-updates WHAT="":\n', 1)[1]
    assert helper.index("exec /usr/libexec/tgos/tgos-repair-updates") < helper.index("$(rpm-ostree status")                # it is for a PC on which that gives no answer
    assert "`ujust tgos-updates repair`" in page and os.access(PROGRAM, os.X_OK)
    code = "\n".join(line for line in PROGRAM.read_text().splitlines() if not line.startswith("#"))
    assert "fsck" not in code and code.count("'*.file'") == 2 and "rm" not in code.split("unreadable() {")[1].split("\nrefs() {")[0]      # with composefs the running system reads its files from the store: only what nobody can read goes
