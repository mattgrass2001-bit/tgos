"""KI-609: `ujust tgos-updates repair`, for an update system that stops at a version's record that is gone or damaged. The program runs here as it is in the image. A small folder stands for ostree's
store, and stand-ins for the commands that need a real one; that ostree and bootc work again after these steps is in evidence/recovery-round-13/ and a case of the lab (lab/edge-cases.py)."""
import hashlib
import os
import re
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
PROGRAM = ROOT / "image/files/usr/libexec/tgos/tgos-repair-updates"
ADDRESS = "ostree-image-signed:docker://ghcr.io/mattgrass2001-bit/tgos"
DIGEST = {"runs": "sha256:" + "1" * 64, "noted": "sha256:" + "2" * 64}


class Store:
    """A PC with the versions RUNS (it runs), OLD and PINNED. `pulls`: whether the image comes ("late": it comes, and ostree stops after it, at another version's missing record); `answers`: whether it
    helps; `broken`: versions, layers and packages of which a list of a folder is gone; ostree stops at them until the last one has left. A piece of this image comes back with the load."""

    def __init__(self, at):
        self.at, self.calls = at, at / "calls"
        self.names = {who: hashlib.sha256(f"record of {who}".encode()).hexdigest() for who in ("runs", "old", "pinned")}
        for who, name in self.names.items():
            path = self.record(who)
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(f"record of {who}")
            (at / f"ostree/deploy/default/deploy/{name}.0").mkdir(parents=True)
        self.origin = at / f"ostree/deploy/default/deploy/{self.names['runs']}.0.origin"
        self.origin.write_text(f"[origin]\ncontainer-image-reference={ADDRESS}:stable\n")
        (at / "os-release").write_text('NAME="TGOS"\nOSTREE_VERSION="45.20261221-tgos.0.9.0"\n')
        (at / "image-info.json").write_text('{"tgos_version": "0.9.0"}')
        (at / "last-start.json").write_text(f'{{"digest": "{DIGEST["noted"]}", "version": "45.20261221-tgos.0.9.0"}}')
        (at / "tools").mkdir()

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

    def run(self, answer="y\n", pulls=True, answers: bool | str = True, prune="", updating="inactive", server=True, broken=(), rpm_ostree="exit 0", packages=(), checked=False, no_image_below=(), tools=()):
        repo, runs, old, pinned = self.at / "repo", self.names["runs"], self.names["old"], self.names["pinned"]
        ref = lambda x: self.names.get(x) or (x if "/" in x else f"ostree/container/blob/sha256_3A_{x}")
        lost = {ref(x): {"old": "admin undeploy 1", "pinned": "admin undeploy 2"}.get(x, "container image pull" if x in ("aa", "bb") else f"--delete.* {ref(x)}$") for x in broken}
        gone = "\n".join(f'case "${{@: -1}}" in {name}) grep -qE -- "{by}" {self.calls} || exit 1 ;; esac' for name, by in lost.items())
        stand_ins = {
            "ostree": f'''echo "ostree $*" >>{self.calls}
case "$*" in
"admin status") printf '* default {runs}.0\\n    origin: x\\n  default {old}.0 (rollback)\\n    origin: x\\n  default {pinned}.0\\n    origin: x\\n    Pinned: yes\\n' ;;
"show --repo={repo} --print-metadata-key=ostree.manifest-digest {runs}") echo "'{DIGEST["runs"]}'" ;;
"show --repo={repo} --print-metadata-key=rpmostree.clientlayer "*) case "$4" in {"|".join(self.names[x] for x in no_image_below) or "none"}) echo true ;; *) exit 1 ;; esac ;;
"rev-parse "*) exit 1 ;;
"refs --repo={repo} --list ostree/container/blob") printf 'ostree/container/blob/sha256_3A_%s\n' aa bb cc ;;
"refs --repo={repo} --list rpmostree/pkg") echo "{chr(10).join(packages)}" ;;
"prune "*) {f"echo {prune!r} >&2; exit 1" if prune else ""}
{" && ".join(f"grep -qE -- '{by}' {self.calls}" for by in lost.values()) or ":"} || {{ echo "error: No such metadata object ab.dirtree" >&2; exit 1; }} ;;
"ls --repo={repo} -R "*) {gone}
: ;;
"container image pull "*) {f"printf 'record of runs' >{self.record('runs')}" if pulls else ":"}; exit {0 if pulls is True else 1} ;;
esac''',
            "skopeo": f'echo "skopeo $*" >>{self.calls}; echo \'{{"layers": [{{"digest": "sha256:aa"}}, {{"digest": "sha256:bb"}}]}}\'; exit {0 if server else 1}', "bootc": f"{':' if answers is True else f'echo {answers!r} >&2; false'}", "rpm-ostree": rpm_ostree,
            "systemctl": f'''case "$*" in
"is-active -q greenboot-success.target") exit {0 if checked else 3} ;;
is-active*) printf '{updating}\\ninactive\\n' ;;
start*) echo "systemctl $*" >>{self.calls} ;;
esac''', "systemd-cat": f'echo "$3 $4" >>{self.calls}', "mount": "exit 0", "sleep": "exit 0", "unshare": 'shift 2; exec bash "$@"', **dict(tools)}
        for name, body in stand_ins.items():
            (self.at / "tools" / name).write_text(f"#!/bin/bash\n{body}\n")
            (self.at / "tools" / name).chmod(0o755)
        text = PROGRAM.read_text()
        for a, b in (("REPO=/ostree/repo", f"REPO={repo}"), ("origin=/ostree/", f"origin={self.at}/ostree/"), ("/usr/lib/os-release", f"{self.at}/os-release"), ("/usr/share/tgos/", f"{self.at}/"), ("/var/lib/tgos/", f"{self.at}/"),
                     ("[[ $EUID == 0 ]] ||", "[[ 0 == 0 ]] ||"), ('[[ $EUID != 0 ]] || exec "$0" now', 'exec bash "$0" now')):
            assert text.count(a) == 1, a
            text = text.replace(a, b)
        (self.at / "program").write_text(text)
        self.calls.write_text("")
        r = subprocess.run(["bash", self.at / "program"], input=answer, capture_output=True, text=True, env={**os.environ, "PATH": f"{self.at / 'tools'}:{os.environ['PATH']}"})
        assert not r.stderr, r.stderr
        return r, [c for c in self.calls.read_text().splitlines() if not re.match("ostree (admin status|show|rev-parse|prune|ls|refs .*--list)", c)]


@pytest.fixture
def pc(tmp_path):
    return Store(tmp_path)


def steps(pc, digest, *layers):
    """What it does on every PC: only the notes on LAYERS that aren't whole go."""
    return [f"skopeo inspect --no-tags --raw docker://ghcr.io/mattgrass2001-bit/tgos@{digest}", f"ostree refs --repo={pc.at}/repo --delete ostree/container/image",
            *(NOTE.format(pc.at, x) for x in layers), f"ostree container image pull {pc.at}/repo {ADDRESS}@{digest}"]


NOTE = "ostree refs --repo={}/repo --delete ostree/container/blob/sha256_3A_{}"
GOES = "The other version on this PC is damaged too, and goes."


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
    assert r.returncode == 0 and calls == steps(pc, DIGEST["runs"]) + ["ostree admin undeploy 1"]
    assert "If the other version on this PC is damaged too, it goes" in r.stdout.split("Repair it?")[0] and GOES in r.stdout


def test_no_version_goes_before_the_one_that_runs_is_whole_again(pc):
    """`ostree admin undeploy` tidies the store: files that only the missing record of the running version names would go, and that version reads them from there. The load can break off."""
    for who in ("runs", "old"):
        pc.record(who).unlink()
    r, calls = pc.run(pulls=False, broken=("bb",))
    assert r.returncode == 1 and calls == steps(pc, DIGEST["noted"], "bb") and "Run the same command again." in r.stdout
    r, calls = pc.run(pulls="late", broken=("bb",))
    assert r.returncode == 0 and calls == steps(pc, DIGEST["noted"], "bb") + ["ostree admin undeploy 1"] and "All of TGOS 0.9.0 is there now" in r.stdout


def test_two_entries_of_the_running_version_share_its_record(pc):
    """A changed kernel parameter puts the same version into the boot menu once more. The load brings the record back for both."""
    pc.record("runs").unlink()
    pc.names["old"] = pc.names["runs"]
    r, calls = pc.run()
    assert r.returncode == 0 and calls == steps(pc, DIGEST["noted"]) and GOES not in r.stdout


@pytest.mark.parametrize("broken, goes", [(("cc", "old"), ["ostree admin undeploy 1"]), (("cc", "pinned"), ["ostree admin undeploy 2"]), (("cc", "old", "pinned"), ["ostree admin undeploy 2", "ostree admin undeploy 1"]), (("cc",), [])])
def test_a_version_whose_lists_are_not_all_there_goes_last_and_a_whole_one_stays(pc, broken, goes):
    """Its record is good, so nothing says before the image was loaded that the missing piece is its own. Its layers go first, or ostree stops at them while it removes the version."""
    r, calls = pc.run(broken=broken)
    assert r.returncode == 0 and calls == steps(pc, DIGEST["runs"]) + [NOTE.format(pc.at, "cc"), *goes]
    assert r.stdout.count(GOES) == len(goes) and r.stdout.endswith("run: ujust update\n")


def test_every_other_version_goes_only_when_nothing_less_helps(pc):
    r, calls = pc.run(answers="error: Status: Missing base image ref ostree/container/blob/x")
    assert r.returncode == 1 and calls == steps(pc, DIGEST["runs"]) + [NOTE.format(pc.at, "cc"), "ostree admin undeploy 2", "ostree admin undeploy 1"]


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
    file = pc.object("file", "damaged", "junk")
    r, calls = pc.run()
    assert r.returncode == 0 and calls == steps(pc, DIGEST["runs"]) and not [b for b in bad if b.exists()] and all(g.exists() for g in good + [file])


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
    assert r.returncode == 0 and calls == steps(pc, DIGEST["runs"]) + ["ostree admin undeploy 1"]


def test_the_starts_of_the_next_update_are_counted_again(pc):
    """The check at this start passed without an answer (D-565), so TGOS noted nothing. An update that is loaded now and never starts would stay for good."""
    r, calls = pc.run(checked=True)
    assert r.returncode == 0 and calls == steps(pc, DIGEST["runs"]) + ["/usr/libexec/tgos/tgos-failed-updates record", "systemctl start tgos-count-after-check.service"]
    assert (ROOT / "image/files/usr/lib/systemd/system/tgos-count-after-check.service").exists()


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
    assert "fsck" not in code and "'*.file'" not in code       # with composefs the running system reads its files from the store: none may go
