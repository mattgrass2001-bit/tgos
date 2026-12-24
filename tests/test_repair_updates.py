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
    """A PC with the versions RUNS (it runs) and OLD. `gone`/`damaged`: whose record is; `pulls`: whether the image comes; `answers`: whether it helps."""

    def __init__(self, at):
        self.at, self.calls = at, at / "calls"
        self.names = {who: hashlib.sha256(f"record of {who}".encode()).hexdigest() for who in ("runs", "old")}
        for who, name in self.names.items():
            path = self.record(who)
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(f"record of {who}")
            (at / f"ostree/deploy/default/deploy/{name}.0").mkdir(parents=True)
        (at / "boot").symlink_to(f"ostree/deploy/default/deploy/{self.names['runs']}.0")
        self.origin = at / f"ostree/deploy/default/deploy/{self.names['runs']}.0.origin"
        self.origin.write_text(f"[origin]\ncontainer-image-reference={ADDRESS}:stable\n")
        (at / "cmdline").write_text("BOOT_IMAGE=(hd0)/x rw ostree=/boot quiet\n")
        (at / "image-info.json").write_text('{"tgos_version": "0.9.0"}')
        (at / "last-start.json").write_text(f'{{"digest": "{DIGEST["noted"]}", "version": "45.20261221-tgos.0.9.0"}}')
        (at / "tools").mkdir()

    def record(self, who):
        name = self.names[who]
        return self.at / f"repo/objects/{name[:2]}/{name[2:]}.commit"

    def run(self, answer="y\n", pulls=True, answers=True, updating="inactive", server=True):
        repo, runs, old = self.at / "repo", self.names["runs"], self.names["old"]
        tools = {
            "ostree": f'''echo "ostree $*" >>{self.calls}
case "$*" in
"admin status") printf '* default {runs}.0\\n    origin: x\\n  default {old}.0 (rollback)\\n    origin: x\\n' ;;
"show --repo={repo} --print-metadata-key=ostree.manifest-digest {runs}") echo "'{DIGEST["runs"]}'" ;;
"container image pull "*) {f"printf 'record of runs' >{self.record('runs')}" if pulls else "exit 1"} ;;
esac''',
            "skopeo": f'echo "skopeo $*" >>{self.calls}; exit {0 if server else 1}', "bootc": f"exit {0 if answers else 1}", "rpm-ostree": f"exit {0 if answers else 1}",
            "systemctl": f"[[ $1 != is-active ]] || printf '{updating}\\ninactive\\n'", "mount": "exit 0", "unshare": 'shift 2; exec bash "$@"'}
        for name, body in tools.items():
            (self.at / "tools" / name).write_text(f"#!/bin/bash\n{body}\n")
            (self.at / "tools" / name).chmod(0o755)
        text = PROGRAM.read_text()
        for a, b in (("REPO=/ostree/repo", f"REPO={repo}"), ('"/sysroot$(', f'"{self.at}$('), ("/proc/cmdline", f"{self.at}/cmdline"), ("/usr/share/tgos/", f"{self.at}/"), ("/var/lib/tgos/", f"{self.at}/"),
                     ("[[ $EUID == 0 ]] ||", "[[ 0 == 0 ]] ||"), ('[[ $EUID != 0 ]] || exec "$0" now', 'exec bash "$0" now')):
            assert text.count(a) == 1, a
            text = text.replace(a, b)
        (self.at / "program").write_text(text)
        self.calls.write_text("")
        r = subprocess.run(["bash", self.at / "program"], input=answer, capture_output=True, text=True, env={**os.environ, "PATH": f"{self.at / 'tools'}:{os.environ['PATH']}"})
        assert not r.stderr, r.stderr
        return r, [c for c in self.calls.read_text().splitlines() if c != "ostree admin status" and "manifest-digest" not in c and "rev-parse" not in c]


@pytest.fixture
def pc(tmp_path):
    return Store(tmp_path)


def steps(pc, digest, undeploy=False):
    return [f"skopeo inspect --no-tags --raw docker://ghcr.io/mattgrass2001-bit/tgos@{digest}", *(["ostree admin undeploy 1"] if undeploy else []),
            f"ostree refs --repo={pc.at}/repo --delete ostree/container", f"ostree container image pull {pc.at}/repo {ADDRESS}@{digest}"]


@pytest.mark.parametrize("damage", ["gone", "damaged"])
def test_the_running_versions_record_comes_back_with_the_very_image(pc, damage):
    """Not with the address's tag: that can name a newer version by now, whose image has another record. A damaged record goes first, or it would be taken for present."""
    pc.record("runs").unlink() if damage == "gone" else pc.record("runs").write_text("junk")
    r, calls = pc.run()
    assert r.returncode == 0 and calls == steps(pc, DIGEST["noted"]) and "Done: the update system answers again." in r.stdout
    assert "TGOS 0.9.0" in r.stdout and "The other version" not in r.stdout and pc.record("old").exists()


@pytest.mark.parametrize("damage", ["gone", "damaged"])
def test_another_version_without_a_good_record_goes_and_that_is_said_first(pc, damage):
    pc.record("old").unlink() if damage == "gone" else pc.record("old").write_text("junk")
    r, calls = pc.run()
    assert r.returncode == 0 and calls == steps(pc, DIGEST["runs"], undeploy=True)
    said = r.stdout.split("Repair it?")[0]
    assert "The other version on this PC is damaged and goes, so until the next update there is none to go back to." in said


def test_with_good_records_the_image_is_loaded_all_the_same(pc):
    """Another piece can be missing, which the versions share."""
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


@pytest.mark.parametrize("change", [{"pulls": False}, {"answers": False}])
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
    assert "fsck" not in code and ".file" not in code       # with composefs the running system reads its files from the store: none may go
