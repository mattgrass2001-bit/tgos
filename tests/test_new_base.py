"""tools/new-base.py: a newer Bazzite under TGOS in one step (D-342). The registry and the tools that read the images are stand-ins here; the whole step was run once against the real images
(evidence/fixes/kernel-in-time/)."""
import datetime
import importlib.util
import json
import re
import subprocess
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parent.parent
spec = importlib.util.spec_from_file_location("new_base", REPO / "tools/new-base.py")
nb = importlib.util.module_from_spec(spec)
spec.loader.exec_module(nb)

OLD, NEW = "7.3.9-ogc1.1.fc45.x86_64", "7.99.1-ogc1.1.fc45.x86_64"                 # a version and a day that never come, so that no real base is ever this one
VERSION = "99.0.0"                                                              # and a version of TGOS that never comes: the lists of the checkout will name the next ones
REPOS = {"desktop": "ublue-os/bazzite", "nvidia": "ublue-os/bazzite-nvidia-open"}


def image(variant, digit, version="45.20990101", day=28, kernel=NEW):
    return {"digest": "sha256:" + digit * 64, "version": version, "made": datetime.datetime(2026, 12, day, 4, tzinfo=datetime.UTC), "kernel": kernel, "repo": REPOS[variant]}


def pair(**more):
    return {"desktop": image("desktop", "c", **more), "nvidia": image("nvidia", "d", **more)}


PINNED = {v: image(v, digit, "45.20261221", 21, OLD) for v, digit in (("desktop", "a"), ("nvidia", "b"))}


@pytest.mark.parametrize("today, says", [
    (pair(), ""), (pair(kernel=OLD), ""), (pair(kernel="8.0-ogc1.1.fc45.x86_64"), ""),
    (pair() | {"nvidia": image("nvidia", "d", kernel=OLD)}, "not the same Bazzite today"), (pair() | {"nvidia": image("nvidia", "d", version="45.20261227")}, "not the same Bazzite today"),
    (pair(day=20), "older than the pinned one (desktop, nvidia)"), (pair(day=21), "older than"), (pair(kernel="7.3.6-ogc4.1.fc45.x86_64"), "older than"), (pair() | {"nvidia": image("nvidia", "d", day=20)}, "older than the pinned one (nvidia)"),
    (PINNED | {"nvidia": image("nvidia", "d", "45.20261221", 22, OLD)}, "only one edition has a new image today (nvidia). Bazzite publishes them one after the other"),
], ids=["a newer one", "the same kernel", "the next series", "one edition has another kernel", "one edition is behind", "an older image", "as old", "an older kernel", "one edition is older", "one edition made again"])
def test_only_a_newer_base_that_is_the_same_for_both_editions(today, says):
    why = nb.refusal(PINNED, today)
    assert says in why and bool(why) == bool(says)


def test_the_digests_stand_in_the_one_place():
    text = (REPO / "lab/bases.sh").read_text()
    changed = nb.with_bases(text, pair())
    assert f"\nDESKTOP_BASE=ghcr.io/ublue-os/bazzite@sha256:{'c' * 64}\n" in changed and f'\nNVIDIA_BASE="${{NVIDIA_BASE:-ghcr.io/ublue-os/bazzite-nvidia-open@sha256:{"d" * 64}}}"\n' in changed
    assert "(Bazzite 45.20990101, kernel 7.99.1-ogc1.1.)" in changed and nb.with_bases(changed, pair()) == changed
    differ = [(a, b) for a, b in zip(text.splitlines(), changed.splitlines(), strict=True) if a != b]
    assert len(differ) == 3 and all(re.sub(r"sha256:[0-9a-f]+|\(Bazzite.*\)", "", a) == re.sub(r"sha256:[0-9a-f]+|\(Bazzite.*\)", "", b) for a, b in differ)
    assert nb.with_bases(nb.with_bases(text, pair(version="testing-45.20990101.1")), pair()) == changed      # from `testing` back to `stable`
    for broken in (text.replace("\nDESKTOP_BASE=", "\nOTHER="), text.replace("(Bazzite", "(B"), text.replace("ublue-os/bazzite-nvidia-open@", "ublue-os/other@")):
        with pytest.raises(ValueError):
            nb.with_bases(broken, pair())


def test_an_earlier_base_of_the_same_version_goes_and_a_published_one_stays():
    entries = [{"releases": releases, "kernel_version": OLD, **more} for releases, more in ((["0.9.0"], {}), (["0.9.0"], {"withdrawn": "", "published_images": []}), (["0.9.0"], {"published_images": ["ghcr.io/x"]}), (["0.9.0"], {"withdrawn": "a flaw"}),
                                                                     (["0.9.0"], {"withdrawn_modules": {"a": "a flaw"}}), (["0.1.10"], {}))]
    for key in ("entries", "kernels"):
        lst = {key: [*entries, {"releases": ["0.1.10", "0.9.0"], "kernel_version": NEW}], "format": 1}
        assert nb.without_earlier(lst, key, "0.9.0") == (2, [NEW]) and lst == {key: [*entries[2:], {"releases": ["0.1.10"], "kernel_version": NEW}], "format": 1}
        assert nb.without_earlier(lst, key, "0.9.0") == (0, [])


@pytest.mark.parametrize("there, last, note", [("v0.1.8 v0.1.9 v0.1.10", "0.1.10", ""), ("v0.1.8 v0.1.9 v0.9.0", "0.1.9", "0.1.10 has no tag yet"), ("", "0.1.10", "0.1.10 has no tag yet"), (None, "0.1.10", "could not be looked up")])
def test_the_base_is_compared_with_a_version_that_has_a_tag(monkeypatch, there, last, note):
    """lab/github/run.sh takes the bases of that version from its tag; between a release run and its publication there is none."""
    def tags():
        if there is None:
            raise nb.subprocess.CalledProcessError(128, "git")
        return "".join(f"{'a' * 40}\trefs/tags/{t}\n{'b' * 40}\trefs/tags/{t}^{{}}\n" for t in there.split())
    monkeypatch.setattr(nb, "tags", tags)
    got, said = nb.last_published(["0.1.8", "0.1.9", "0.1.10"])
    assert got == last and note in said and bool(said) == bool(note)


def test_the_lines_for_the_lab():
    lines = nb.requests("0.1.10", pair())
    assert lines == ["bases compare-bases 0.1.10"] + [f"sweep-7.99.1-{m}-{i} sweep {'c' * 64} {m} {i} 2" for m in ("intel", "amd") for i in (1, 2)]
    known = (REPO / "lab/github/run.sh").read_text()
    assert "compare-bases VERSION" in known and "sweep DIGEST intel|amd I N" in known


@pytest.fixture
def checkout(monkeypatch, tmp_path):
    """A checkout with the files that the step changes; `run` writes down what it would start, and the tables come as empty files."""
    for name in ("lab/bases.sh", "data/reference/boot-files.json", "data/reference/kernel-modules.json"):
        (tmp_path / name).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / name).write_text((REPO / name).read_text())
    (tmp_path / "release").mkdir()
    (tmp_path / "release/tested-images.json").write_text(json.dumps({v: {} for v in ("0.1.8", "0.1.9", "0.1.10")}))
    (tmp_path / "fixtures").mkdir()
    monkeypatch.setattr(nb, "REPO", tmp_path)
    monkeypatch.setattr(nb, "BASES", tmp_path / "lab/bases.sh")
    monkeypatch.setattr(nb, "FIXTURES", tmp_path / "fixtures")
    monkeypatch.setattr(nb, "newest", lambda tag: (PINNED, pair()) if tag == "stable" else pytest.fail(f"asked for {tag}"))
    monkeypatch.setattr(nb, "tags", lambda: "a\trefs/tags/v0.1.9\n")
    (tmp_path / "records/cve/published/2026").mkdir(parents=True)
    (tmp_path / "records/cve/published/2026/CVE-2026-1.json").touch()
    started = []
    monkeypatch.setattr(nb, "run", lambda *command: started.append([str(c).removeprefix(f"{tmp_path}/") for c in command[2:]]))
    return started


def test_the_whole_step(checkout, capsys, tmp_path):
    assert nb.main([VERSION, "--records", str(tmp_path / "records"), "--keep", str(tmp_path / "kernel")]) == 0
    desktop, nvidia = (f"ghcr.io/{REPOS[v]}@sha256:{d * 64}" for v, d in (("desktop", "c"), ("nvidia", "d")))
    assert checkout[:4] == [[f"tools/{tool}", "add", "--image", name, "--release", VERSION, *more] for name, ref in (("tgos", desktop), ("tgos-nvidia", nvidia))
                            for tool, more in (("bootfiles.py", ["--base", ref, "--registry", ref, "--only-a-new-kernel"]), ("kernelmodules.py", [ref]))]
    assert [c[1] for c in checkout[4:8]] == ["fetch", "unpack", "early", "initcalls"] and checkout[4][2:] == ["kernel", desktop]
    assert checkout[6][3:] == [f"fixtures/early-words-{NEW}.tsv", NEW, "the base ghcr.io/ublue-os/bazzite@sha256:cccccccccccc"] and checkout[7][3] == f"fixtures/initcalls-{NEW}.tsv"
    assert checkout[8] == ["tools/kernel-fixes.py", "--records", "records"] and len(checkout) == 9
    said = capsys.readouterr().out
    assert f"Bazzite 45.20261221 with {OLD} -> 45.20990101 with {NEW}" in said and "sweep-7.99.1-amd-2 sweep" in said and "bases compare-bases 0.1.9" in said and "0.1.10 has no tag yet" in said and "tools/kernel-fixes.py, with" not in said
    assert "c" * 64 in (tmp_path / "lab/bases.sh").read_text()
    assert "Changed in this checkout:\n   could not be looked up" in said          # tmp_path is no checkout of git


def test_the_step_names_the_files_that_it_changed(checkout, capsys, tmp_path):
    """A table of a new kernel is a new file: left out of the commit, everything passes here and the build on GitHub stops (T-11 of the review of D-572)."""
    git = ["git", "-C", str(tmp_path), "-c", "user.name=t", "-c", "user.email=t@example.invalid"]
    for command in (["init", "-q"], ["add", "."], ["commit", "-qm", "before"]):
        subprocess.run(git + command, check=True)
    (tmp_path / "fixtures/early-words-new.tsv").touch()
    assert nb.main([VERSION]) == 0
    said = capsys.readouterr().out
    assert "\n   lab/bases.sh\n" in said and "\n   fixtures/early-words-new.tsv (new: git add)\n" in said and "data/reference/kernel-fixes.json\n" not in said


@pytest.mark.parametrize("tag", ["testing", "testing-45.20261229"])
def test_the_step_takes_the_tag_that_it_is_given(checkout, monkeypatch, capsys, tag):
    asked = []
    monkeypatch.setattr(nb, "newest", lambda t: asked.append(t) or (PINNED, pair()))
    assert nb.main([VERSION, "--tag", tag]) == 0 and asked == [tag]


def test_the_step_and_the_real_tool_name_a_new_kernel_and_can_start_again(checkout, monkeypatch, capsys, tmp_path):
    """D-572. tools/bootfiles.py itself runs in the step, on made-up roots in the place of the registry: a failure at the second edition leaves the first one named and lab/bases.sh as it was,
    and the second start ends with both."""
    from test_boot_files import fake_root
    root, _ = fake_root(tmp_path, kver=NEW)
    lst, fail = tmp_path / "data/reference/boot-files.json", [True]
    before = lst.read_text()

    def run(*command):
        c = [str(x) for x in command]
        if c[2].endswith("tools/bootfiles.py"):
            if "tgos-nvidia" in c and fail:
                fail.pop()
                raise nb.subprocess.CalledProcessError(1, "tool")
            at = c.index("--registry")
            subprocess.run([sys.executable, "-I", str(REPO / "tools/bootfiles.py"), "--file", str(lst), *c[3:at], "--root", str(root), *c[at + 2:]], check=True)
    monkeypatch.setattr(nb, "run", run)

    def named():
        return [k["image"] for k in json.loads(lst.with_name("base-kernels.json").read_text())["kernels"]]
    bases = (tmp_path / "lab/bases.sh").read_text()
    assert nb.main([VERSION]) == 2 and named() == ["tgos"] and (tmp_path / "lab/bases.sh").read_text() == bases
    assert nb.main([VERSION]) == 0 and named() == ["tgos", "tgos-nvidia"] and lst.read_text() == before
    assert not list(tmp_path.rglob("*.new"))


def test_a_kernel_that_was_examined_already_needs_no_second_sweep(checkout, capsys, tmp_path):
    for kind in ("early-words", "initcalls", "param-effects"):
        (tmp_path / f"fixtures/{kind}-{NEW}.tsv").touch()
    assert nb.main([VERSION]) == 0 and len(checkout) == 4
    said = capsys.readouterr().out
    assert "compare-bases" in said and "sweep" not in said and "\n3. tools/kernel-fixes.py, with a clone of the CVE records.\n4. As root, with podman: the packages of the everyday programs" in said and "\n5. The unit tests" in said
    assert ("\n2. Read what the comparison names, and the kernel's change log. The comparison's awaited.txt says whether a repair that TGOS waits for came with this base (tools/awaited-repairs.py). "
            "For ARRIVED, PARTLY, LOOK AGAIN or COULD NOT BE FOUND OUT, its line names the page that says what to do.\n") in said


@pytest.mark.parametrize("at", range(8))
def test_a_step_that_failed_can_be_started_again(checkout, monkeypatch, capsys, tmp_path, at):
    """lab/bases.sh says what TGOS is built on. Written first, it made the second run say "nothing to do", with half of the lists missing."""
    before, run, calls = (tmp_path / "lab/bases.sh").read_text(), nb.run, []

    def fails(*command):
        calls.append(command)
        if len(calls) == at + 1:
            raise nb.subprocess.CalledProcessError(1, "tool")
        run(*command)
    monkeypatch.setattr(nb, "run", fails)
    assert nb.main([VERSION]) == 2 and (tmp_path / "lab/bases.sh").read_text() == before
    monkeypatch.setattr(nb, "run", run)
    checkout.clear()
    assert nb.main([VERSION]) == 0 and len(checkout) == 8 and "c" * 64 in (tmp_path / "lab/bases.sh").read_text()


def test_what_an_earlier_base_of_this_version_left_is_taken_out_of_both_lists(checkout, capsys, tmp_path):
    lists = [tmp_path / f"data/reference/{name}.json" for name in ("boot-files", "kernel-modules")]
    before = [json.loads(p.read_text()) for p in lists]

    def named_in_a_shared_entry():
        for p, key in zip(lists, ("entries", "kernels")):
            data = json.loads(p.read_text())
            data[key][0]["releases"].append(VERSION)
            p.write_text(json.dumps(data))
    named_in_a_shared_entry()
    assert nb.main([VERSION]) == 0 and [json.loads(p.read_text()) for p in lists] == before
    capsys.readouterr()
    named_in_a_shared_entry()
    for p, key in zip(lists, ("entries", "kernels")):
        data = json.loads(p.read_text())
        data[key].append({**data[key][-1], "kernel_version": "7.98.0", "releases": [VERSION], "published_images": []})
        p.write_text(json.dumps(data))
    assert nb.main([VERSION]) == 0 and [json.loads(p.read_text()) for p in lists] == before
    said = capsys.readouterr().out
    assert said.count(f"1 entries of an earlier build or base for {VERSION} are gone") == 2 and said.count(f"{VERSION} no longer stands in the entry of ") == 2


def test_records_that_are_not_there_are_noticed_before_anything_is_read(checkout, capsys, tmp_path):
    assert nb.main([VERSION, "--records", str(tmp_path / "nothing")]) == 2 and not checkout and "has no records" in capsys.readouterr().err


@pytest.mark.parametrize("newest, code, says", [
    (lambda tag: (PINNED, PINNED), 1, "nothing to do"), (lambda tag: (PINNED, pair(day=20)), 2, "older than the pinned one"), (lambda tag: 1 / 0, 2, "ZeroDivisionError")], ids=["nothing newer", "an older one", "no answer"])
def test_nothing_is_changed_without_a_new_base(checkout, monkeypatch, capsys, tmp_path, newest, code, says):
    monkeypatch.setattr(nb, "newest", newest)
    before = (tmp_path / "lab/bases.sh").read_text()
    assert nb.main([VERSION]) == code and not checkout and (tmp_path / "lab/bases.sh").read_text() == before
    out = capsys.readouterr()
    assert says in out.out + out.err


@pytest.mark.parametrize("name, key", [("boot-files", "entries"), ("kernel-modules", "kernels")])
def test_a_list_with_a_key_twice_is_not_written_again(checkout, capsys, tmp_path, name, key):
    """One of the two values would be gone, a withdrawal perhaps (D-466)."""
    path = tmp_path / f"data/reference/{name}.json"
    text = json.dumps({**json.loads(path.read_text()), key: [{"releases": [VERSION], "kernel_version": OLD}]})
    text = text.replace('"kernel_version"', '"withdrawn": "a flaw", "withdrawn": "", "kernel_version"')
    path.write_text(text)
    assert nb.main([VERSION]) == 2 and path.read_text() == text and not checkout and "duplicate" in capsys.readouterr().err


@pytest.mark.parametrize("version", ["0.1.9", "0.9", "v0.9.0", "next"])
def test_a_version_that_is_out_keeps_its_base(checkout, capsys, version):
    with pytest.raises(SystemExit) as e:
        nb.main([version])
    assert e.value.code == 2 and not checkout


def test_what_the_registry_says_is_asked_for_both_editions(monkeypatch):
    asked = []
    monkeypatch.setattr(nb.news.base, "Registry", lambda repo: repo)
    monkeypatch.setattr(nb.news, "about", lambda registry, name: asked.append((registry, name)) or {"digest": name})
    pinned, today = nb.newest("testing")
    assert [r for r, _ in asked] == [REPOS["desktop"]] * 2 + [REPOS["nvidia"]] * 2 and [n for _, n in asked][1::2] == ["testing"] * 2
    assert today["nvidia"] == {"digest": "testing", "repo": REPOS["nvidia"]} and pinned["desktop"]["digest"] == nb.news.base.pinned("desktop")[1]
