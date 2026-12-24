"""tools/newest-version.py: a page, a list or a file of release/ that still lacks the newest version is named, and in no state that is normal between two releases does anything fail.

The states are made here, with versions that do not exist, from a copy of the real pages. So these tests say the same on the day of a release as before it, whatever this repository's own version is."""
import contextlib
import importlib.util
import io
import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
TOOL = ROOT / "tools/newest-version.py"
spec = importlib.util.spec_from_file_location("newest_version", TOOL)
nv = importlib.util.module_from_spec(spec)
spec.loader.exec_module(nv)

README, GUIDE, HELP, LIST = "README.md", "docs/install-and-recovery.md", "docs/when-something-goes-wrong.md", "data/reference/deployments.json"
PAGES = (README, GUIDE, HELP)
SOURCE, TESTED, STEPS = "src/tgos/__init__.py", "release/tested-images.json", "docs/build-and-test.md"
OLD, NOW, NEW, URGENT, LATER = "9.8.0", "9.9.0", "9.10.0", "9.10.1", "9.11.0"               # 9.10 comes after 9.9


def change(root, name, how):
    (root / name).write_text(how((root / name).read_text()))


def named(root):
    """The version that the pages name, in whatever state the repository is."""
    return re.search(r"The page is for version (\d+\.\d+\.\d+)\.", " ".join((root / HELP).read_text().split()))[1]


def rename(root, version, *pages):
    """Step 10: these pages name VERSION where they named another one."""
    before = named(root)
    for page in pages or PAGES:
        change(root, page, lambda s: re.sub(rf"(?<!\d)(?<!\d\.){re.escape(before)}(?!\.?\d)", version, s))


def passed(root, version, notes="What changed.\n"):
    """Step 1: the version has passed the release run, and its files are in release/."""
    change(root, TESTED, lambda s: json.dumps(json.loads(s) | {version: {"tgos": "sha256:" + "1" * 64, "tgos-nvidia": "sha256:" + "2" * 64, "keys": []}}))
    (root / f"release/tgos-45.20270104-tgos.{version}-x86_64-installer.iso.sha256").write_text("x")
    (root / f"release/notes-{version}.md").write_text(notes)


def listed(root, version):
    """Step 4: its deployments are in the list."""
    add = [{"image": i, "cfs_sha256": "3" * 64, "releases": [version], "withdrawn": ""} for i in ("tgos", "tgos-nvidia")]
    change(root, LIST, lambda s: json.dumps({**json.loads(s), "entries": json.loads(s)["entries"] + add}))


def numbered(root, version):
    change(root, SOURCE, lambda s: re.sub(r'^__version__ = "[^"]+"', f'__version__ = "{version}"', s, flags=re.M))


def withdraw(root, version):
    change(root, f"release/notes-{version}.md", lambda s: "**Withdrawn.** It does not start on some PCs. Take the version before.\n\n" + s)


def ask(root, *option):
    """What the command says: its exit status, the files that it names, and its last line."""
    with contextlib.redirect_stdout(io.StringIO()) as said:
        status = nv.main(["newest-version.py", *option, str(root)])
    *found, last = said.getvalue().splitlines()
    return status, sorted({line.split(": ")[0].split(" ")[0] for line in found}), last


def fine(root):
    return ask(root)[0] == ask(root, "--finished")[0] == 0


@pytest.fixture
def repo(tmp_path):
    """What the tool reads, on the day before a release: NOW is out and everything names it, and the source has the number NEW already."""
    for name in (*PAGES, SOURCE):
        (tmp_path / name).parent.mkdir(parents=True, exist_ok=True)
        shutil.copy(ROOT / name, tmp_path / name)
    for name, empty in ((TESTED, {}), (LIST, {"entries": []})):
        (tmp_path / name).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / name).write_text(json.dumps(empty))
    for version in (OLD, NOW):
        passed(tmp_path, version)
        listed(tmp_path, version)
    rename(tmp_path, NOW)
    numbered(tmp_path, NEW)
    return tmp_path


def test_this_repository_names_its_version():
    assert ask(ROOT)[:2] == (0, [])


def test_from_one_release_to_the_next(repo):
    assert fine(repo) and ask(repo)[2].endswith(f"is {NOW}: everything names it")
    passed(repo, NEW)                                                          # step 1: its unit tests have to pass, and the pages still name the version that is out
    assert ask(repo)[:2] == (0, []) and ask(repo, "--finished")[:2] == (1, sorted([*PAGES, LIST]))
    listed(repo, NEW)                                                          # step 4, on dev
    numbered(repo, LATER)
    assert ask(repo)[:2] == (0, []) and ask(repo, "--finished")[:2] == (1, sorted(PAGES))
    rename(repo, NEW)                                                          # step 10
    assert fine(repo) and ask(repo)[2].endswith(f"is {NEW}: everything names it")


@pytest.mark.parametrize("page", PAGES)
def test_as_soon_as_one_page_names_the_new_version_all_have_to(repo, page):
    passed(repo, NEW)
    listed(repo, NEW)
    rename(repo, NEW, *(p for p in PAGES if p != page))
    assert ask(repo)[:2] == ask(repo, "--finished")[:2] == (1, [page])


def test_a_version_from_before_is_never_right(repo):
    rename(repo, OLD, README)
    assert ask(repo)[:2] == (1, [README])
    passed(repo, NEW)                                                          # not while a release is under way either
    assert ask(repo)[:2] == (1, [README])


def test_the_list_that_main_got_without_step_4_is_noticed(repo):
    passed(repo, NEW)
    rename(repo, NEW)
    assert ask(repo)[:2] == ask(repo, "--finished")[:2] == (1, [LIST])


def test_an_urgent_version_between_two_releases(repo):
    passed(repo, NEW)
    numbered(repo, URGENT)                                                     # a branch from the tag of NEW, which has neither the pages nor the lists that name it
    assert ask(repo)[:2] == (0, [])
    passed(repo, URGENT)                                                       # its own step 1: now they are two versions behind
    assert ask(repo)[:2] == (1, sorted([*PAGES, LIST]))
    listed(repo, NEW)                                                          # with main in the branch they are not
    rename(repo, NEW)
    assert ask(repo)[:2] == (0, [])
    numbered(repo, LATER)                                                      # and the same on dev, whose number is higher, when it gets the tag
    assert ask(repo)[:2] == (0, [])
    listed(repo, URGENT)
    rename(repo, URGENT)
    assert fine(repo)


@pytest.mark.parametrize("installer", [True, False])
def test_a_bad_version_is_taken_back(repo, installer):
    passed(repo, NEW)
    listed(repo, NEW)
    rename(repo, NEW)
    numbered(repo, URGENT)
    withdraw(repo, NEW)
    assert ask(repo)[:2] == ask(repo, "--finished")[:2] == (1, sorted(PAGES))                                 # they still send people to the bad installer
    rename(repo, NOW)
    assert fine(repo) and ask(repo)[2].endswith(f"is {NOW}: everything names it")
    passed(repo, URGENT, "What changed.\n" if installer else "What changed.\n\n**No installer.** Take the one of the version before.\n")
    assert ask(repo)[:2] == (0, []) and ask(repo, "--finished")[1] == sorted([*PAGES, LIST] if installer else [LIST])
    listed(repo, URGENT)
    if installer:
        rename(repo, URGENT)
    assert fine(repo)


def test_a_version_that_never_came_out_does_not_stop_the_one_after_it(repo):
    passed(repo, NEW)                                                          # its tag had a fault, and URGENT takes its place
    passed(repo, URGENT)
    assert ask(repo)[0] == 1
    withdraw(repo, NEW)
    assert ask(repo)[:2] == (0, [])


def test_what_the_notes_say_about_another_version_withdraws_nothing(repo):
    passed(repo, NEW, f"**{NOW} is withdrawn.** This version takes its place. **Withdrawn.** is what its notes say.\n")
    listed(repo, NEW)
    rename(repo, NEW)
    assert fine(repo)


def test_a_forgotten_file_in_release_is_named(repo):
    passed(repo, NEW)
    (repo / f"release/notes-{NEW}.md").unlink()
    assert ask(repo)[:2] == (1, [f"release/notes-{NEW}.md"])
    passed(repo, NEW)
    checksum = next(repo.glob(f"release/*{NEW}*.sha256"))
    shutil.copy(checksum, repo / f"release/tgos-45.20270105-tgos.{NEW}-x86_64-installer.iso.sha256")          # the one of a candidate before
    assert ask(repo)[:2] == (1, ["release/"])
    for file in repo.glob(f"release/*{NEW}*.sha256"):
        file.unlink()
    assert ask(repo)[:2] == (1, ["release/"]) and ask(repo, "--finished")[1] == sorted([*PAGES, LIST, "release/"])


def test_the_readme_may_lose_a_warning_and_its_link_but_not_the_two_to_the_installer(repo):
    text = " ".join((repo / README).read_text().split())
    download, step = (re.search(p + r"\([^)]+\)", text)[0] for p in (r"\[\*\*Download\*\*\]", r"\*\*Download TGOS\*\* from the \[release page\]"))
    warning = f"The [release page](https://github.com/someone/tgos/releases/tag/v{NOW}) names the boards."
    for words, status in ((f"{download} {step}", 0), (f"{download} {step} {warning}", 0), (f"{download} {step} {warning.replace(NOW, OLD)}", 1), (f"{download} {warning}", 1), (f"{step} {warning}", 1)):
        (repo / README).write_text(words)
        assert ask(repo)[:2] == (status, [README] * status), words


def test_the_lines_that_check_the_installer_name_the_one_that_is_downloaded(repo):
    """`gh attestation verify FILE`, the links to the checksum and to the release stand below the blocks that everybody looks at in step 10."""
    passed(repo, NEW)
    listed(repo, NEW)
    rename(repo, NEW)
    assert fine(repo)
    good = (repo / GUIDE).read_text()
    for line in (f"gh attestation verify tgos-45.20261221-tgos.{NOW}-x86_64-installer.iso", f"[release `v{NOW}`](https://github.com/x/tgos/releases/tag/v{NEW})"):
        (repo / GUIDE).write_text(good + line + "\n")
        assert ask(repo)[:2] == ask(repo, "--finished")[:2] == (1, [GUIDE])


def test_a_sentence_that_was_rewritten_is_not_passed_over(repo):
    change(repo, HELP, lambda s: s.replace("The page is for version", "The page is\nfor version"))
    assert fine(repo)                                                           # wrapped in another place it is the same sentence
    change(repo, HELP, lambda s: s.replace("The page is\nfor version", "This is about version"))
    assert ask(repo)[:2] == (1, [HELP])


def test_the_command(repo):
    run = lambda *w: subprocess.run([sys.executable, "-I", TOOL, *w], capture_output=True, text=True)
    passed(repo, NEW)
    p = run(repo)
    assert p.returncode == 0 and p.stdout == f"The newest version with an installer is {NEW}: its release is not finished, and everything still names {NOW}\n"
    p = run("--finished", repo)
    assert p.returncode == 1 and f'README.md: the link "Download" at the top names {NOW}, not {NEW}\n' in p.stdout and f"{LIST} has no deployment of {NEW} for tgos-nvidia\n" in p.stdout
    assert "everything names it" not in p.stdout
    (repo / README).unlink()
    assert run(repo).returncode == run("--help").returncode == run(repo, repo).returncode == 2


@pytest.mark.parametrize("state", ["a release is under way", "it is finished", "it is withdrawn"])
def test_these_tests_do_not_depend_on_the_state_of_the_repository(repo, state):
    """The unit tests of step 1 are these: when they fail there, no version can be released."""
    for name in (STEPS, TOOL.relative_to(ROOT), Path(__file__).relative_to(ROOT)):
        (repo / name).parent.mkdir(parents=True, exist_ok=True)
        shutil.copy(ROOT / name, repo / name)
    passed(repo, NEW)
    if state != "a release is under way":
        listed(repo, NEW)
        rename(repo, NEW)
        numbered(repo, LATER)
    if state == "it is withdrawn":
        withdraw(repo, NEW)
        rename(repo, NOW)
    p = subprocess.run([sys.executable, "-B", "-m", "pytest", "-q", "-p", "no:cacheprovider", "--tb=short", "-k", "not do_not_depend", "tests/test_newest_version.py"], cwd=repo, capture_output=True, text=True)
    assert p.returncode == 0, p.stdout


def test_the_steps_of_a_release_name_it():
    steps = (ROOT / STEPS).read_text().split("### Publishing a version")[1].split("\n### ")[0]
    assert "tools/newest-version.py --finished" in steps and "gh workflow run iso.yml --ref main -f tag=vVERSION" in steps
    assert nv.WITHDRAWN in steps and nv.NO_INSTALLER in steps
