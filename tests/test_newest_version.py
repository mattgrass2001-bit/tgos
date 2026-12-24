"""tools/newest-version.py: a new version that README, the guide, the help page, the notes or the list of deployments still lack is noticed (RL-19).

With README's three links on an older version, or a new version in the lists alone, no test and no check had anything to say."""
import importlib.util
import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("newest_version", ROOT / "tools/newest-version.py")
nv = importlib.util.module_from_spec(spec)
spec.loader.exec_module(nv)

NOW = nv.problems(ROOT)[0]
NEXT = f"{nv.number(NOW)[0] + 1}.0.0"
GUIDE, HELP, LIST = "docs/install-and-recovery.md", "docs/when-something-goes-wrong.md", "data/reference/deployments.json"


@pytest.fixture
def copy(tmp_path):
    """What the tool reads, with one made-up newer version that has passed the release test and has an installer. The source has its number."""
    for name in ("README.md", GUIDE, HELP, LIST, "src/tgos/__init__.py", "release/tested-images.json"):
        (tmp_path / name).parent.mkdir(parents=True, exist_ok=True)
        shutil.copy(ROOT / name, tmp_path / name)
    for f in (ROOT / "release").glob("*.sha256"):
        shutil.copy(f, tmp_path / "release")
    change(tmp_path, "release/tested-images.json", lambda s: json.dumps(json.loads(s) | {NEXT: {"tgos": "sha256:" + "1" * 64, "tgos-nvidia": "sha256:" + "2" * 64, "keys": []}}))
    (tmp_path / f"release/tgos-45.20270104-tgos.{NEXT}-x86_64-installer.iso.sha256").write_text("x")
    (tmp_path / f"release/notes-{NEXT}.md").write_text("x")
    change(tmp_path, "src/tgos/__init__.py", lambda s: re.sub(r'"[\d.]+"', f'"{NEXT}"', s, count=1))
    return tmp_path


def change(root, name, how):
    (root / name).write_text(how((root / name).read_text()))


def name_it(root, *names):
    for name in names:
        change(root, name, lambda s: s.replace(f"tag/v{NOW}", f"tag/v{NEXT}").replace(f"ISO of {NOW}", f"ISO of {NEXT}").replace(f"for version {NOW}.", f"for version {NEXT}."))


def list_it(root):
    def add(s):
        doc = json.loads(s)
        doc["entries"] += [{"image": i, "cfs_sha256": "3" * 64, "releases": [NEXT], "withdrawn": ""} for i in ("tgos", "tgos-nvidia")]
        return json.dumps(doc)
    change(root, LIST, add)


def lacking(root, finished=True):
    newest, found = nv.problems(root, finished)
    return newest, sorted({f.split(":")[0].split(" ")[0] for f in found})


def test_this_repository_names_its_newest_version():
    assert nv.problems(ROOT) == (NOW, [])


def test_each_place_that_lacks_the_new_version_is_named(copy):
    assert lacking(copy) == (NEXT, sorted(["README.md", GUIDE, HELP, LIST]))
    (copy / f"release/notes-{NEXT}.md").unlink()
    assert lacking(copy)[1] == sorted(["README.md", GUIDE, HELP, LIST, f"release/notes-{NEXT}.md"])
    (copy / f"release/notes-{NEXT}.md").write_text("x")
    for n, name in enumerate(("README.md", GUIDE, HELP)):
        name_it(copy, name)
        assert name not in lacking(copy)[1] and len(lacking(copy)[1]) == 3 - n
    list_it(copy)
    assert nv.problems(copy, True) == (NEXT, [])


def test_a_release_that_is_under_way_may_still_name_the_version_before(copy):
    assert lacking(copy, finished=False) == (NEXT, [])                           # the number of the source is the new version's
    name_it(copy, HELP)
    assert lacking(copy, finished=False) == (NEXT, [])
    change(copy, "src/tgos/__init__.py", lambda s: s.replace(NEXT, f"{nv.number(NEXT)[0]}.0.1"))           # the last step: the work on the version after it begins
    assert lacking(copy, finished=False)[1] == sorted(["README.md", GUIDE, LIST])


@pytest.mark.parametrize("nth", range(3))
def test_one_link_of_three_that_stayed_old_is_found_at_any_time(copy, nth):
    name_it(copy, "README.md")
    parts = (copy / "README.md").read_text().split(f"tag/v{NEXT}")
    (copy / "README.md").write_text("".join(p + (f"tag/v{NOW if n == nth else NEXT}" if n < len(parts) - 1 else "") for n, p in enumerate(parts)))
    assert [f for f in nv.problems(copy)[1]] == [f"README.md: a link to the page of the release names {NOW} and {NEXT}"]
    change(copy, "README.md", lambda s: s.replace(f"v{NOW}", "v0.1.8"))
    assert nv.problems(copy)[1][0] == "README.md: a link to the page of the release names 0.1.8"


def test_a_version_without_an_installer_is_not_the_one_to_download(copy):
    """For example one that takes a bad version back. Its notes are still wanted."""
    next(copy.glob(f"release/*{NEXT}*.sha256")).unlink()
    assert nv.problems(copy) == (NOW, [])
    (copy / f"release/notes-{NEXT}.md").unlink()
    assert nv.problems(copy)[1] == [f"release/notes-{NEXT}.md is missing"]


def test_a_sentence_that_was_rewritten_is_not_passed_over(copy):
    change(copy, HELP, lambda s: s.replace("The page is for version", "This is about version"))
    assert "found 0 times, not 1 times" in nv.problems(copy)[1][0]


def test_the_command(copy):
    ask = lambda *w: subprocess.run([sys.executable, "-I", ROOT / "tools/newest-version.py", *w], capture_output=True, text=True)
    assert ask().returncode == 0 and ask(copy).returncode == 0
    p = ask("--finished", copy)
    assert p.returncode == 1 and f"README.md: a link to the page of the release names {NOW}\n" in p.stdout and f"{LIST} has no deployment of {NEXT} for tgos-nvidia\n" in p.stdout
    (copy / "README.md").unlink()
    assert ask(copy).returncode == ask("--help").returncode == ask(copy, copy).returncode == 2


def test_the_steps_of_a_release_name_it():
    steps = (ROOT / "docs/build-and-test.md").read_text().split("### Publishing a version")[1].split("\n### ")[0]
    assert "tools/newest-version.py --finished" in steps and "gh workflow run iso.yml --ref main -f tag=vVERSION" in steps
