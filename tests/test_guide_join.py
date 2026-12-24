"""The guide's lines that join and check the published installer ISO, run as typed (.github/scripts/guide-join.py, E-271).

The script must read the step of the guide, not a copy, refuse a step whose parts, SHA-256, lines or "must print" disagree, and
call a run "as the guide says" only when the lines print what the guide promises and fail when two parts are swapped. Releases
are stood in for by files served through file:// links; Windows' shells cannot run here, so only their commands are checked.
"""
from __future__ import annotations

import hashlib
import importlib.util
import os
import re
import shutil
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / ".github/scripts/guide-join.py"
WORKFLOW = ROOT / ".github/workflows/guide-join.yml"
GUIDE = "docs/install-and-recovery.md"
# The installer that the guide offers now, so that no release has to change this file. Its SHA-256 comes from release/, not from the guide.
NAME, VERSION = re.search(r"tgos-[\d.]+-tgos\.([\d.]+)-x86_64-installer\.iso", (ROOT / GUIDE).read_text(encoding="utf-8")).group(0, 1)
SHA = (ROOT / "release" / f"{NAME}.sha256").read_text(encoding="utf-8").split()[0]


def load():
    spec = importlib.util.spec_from_file_location("guide_join", SCRIPT)
    mod = importlib.util.module_from_spec(spec)
    sys.modules["guide_join"] = mod
    spec.loader.exec_module(mod)
    return mod


gj = load()


def tree(tmp_path: Path, edit=None, sha_file: str | None = None) -> Path:
    """A checkout with the real guide (changed by edit) and release/'s checksum file."""
    root = tmp_path / "root"
    (root / "docs").mkdir(parents=True)
    (root / "release").mkdir()
    text = (ROOT / GUIDE).read_text(encoding="utf-8")
    if edit:
        text = edit(text)
    (root / GUIDE).write_text(text, encoding="utf-8")
    if sha_file is not False:
        body = sha_file if sha_file is not None else (ROOT / "release" / f"{NAME}.sha256").read_text(encoding="utf-8")
        (root / "release" / f"{NAME}.sha256").write_text(body, encoding="utf-8")
    return root


def step_of(text: str) -> str:
    return gj.STEP.search(text).group(0)


def in_step(old: str, new: str, count: int = 1):
    """An edit that changes the step only, and fails the test if old is not there."""

    def edit(text: str) -> str:
        step = step_of(text)
        assert old in step, old
        return text.replace(step, step.replace(old, new, count))

    return edit


def test_the_real_step_is_consistent(capsys):
    assert gj.main(["check"]) == 0
    assert f"consistent: {NAME}, 4 parts, release v{VERSION}, lines for Windows, Linux, macOS" in capsys.readouterr().out


def test_the_real_step_as_read():
    step, bad = gj.check(ROOT)
    assert bad == []
    assert (step.repo, step.tag, step.version, step.sha) == ("mattgrass2001-bit/tgos", f"v{VERSION}", VERSION, SHA)
    assert step.parts == [f"{NAME}.part{i}" for i in (1, 2, 3, 4)]
    assert step.blocks["windows"][0].startswith("cmd /c copy /b ")
    assert step.blocks["linux"][1].endswith("| sha256sum -c")
    assert step.blocks["macos"][1].endswith("| shasum -a 256 -c")
    assert step.expect == {"windows": "True", "linux": f"{NAME}: OK", "macos": f"{NAME}: OK"}


P1, P2, P3, P4 = (f"{NAME}.part{i}" for i in (1, 2, 3, 4))
BROKEN = {
    "windows join out of order": (in_step(f"copy /b {P1} + {P2}", f"copy /b {P2} + {P1}"), "join line for Windows names the parts"),
    "linux join without part 3": (in_step(f"{P2} {P3} {P4} > {NAME}", f"{P2} {P4} > {NAME}"), "join line for Linux names the parts"),
    "macos check with another SHA-256": (
        in_step(f'echo "{SHA}  {NAME}" | shasum', f'echo "{"0" * 64}  {NAME}" | shasum'),
        "check line for macOS does not compare",
    ),
    "join into another name": (in_step(f"{P4} {NAME}\n", f"{P4} other.iso\n"), "does not end with the ISO's name"),
    "prose names three parts": (in_step("Download the four parts", "Download the three parts"), '"three parts" but lists 4'),
    "windows must print False": (in_step("must print `True`", "must print `False`"), "must print `False`"),
    "no macOS bullet": (in_step("**On macOS:**", "**On a Mac:**"), 'has 0 bullets "**On macOS:**"'),
    "release link of another version": (in_step(f"releases/tag/v{VERSION}", "releases/tag/v0.0.1"), "links the release v0.0.1"),
    "three lines in a block": (
        in_step(f'| sha256sum -c\n     ```', f"| sha256sum -c\n     rm {P1}\n     ```"),
        "block for Linux has 3 lines",
    ),
    "a part skipped in the list": (in_step("`, `.part2`, `.part3` and `.part4`", "`, `.part3` and `.part4`"), "lists the parts 1, "),
    "two SHA-256 in the prose": (in_step("SHA-256 written here", "SHA-256 written here, `" + "1" * 64 + "`, and the"), None),
}


@pytest.mark.parametrize("case", sorted(BROKEN))
def test_an_inconsistent_step_is_refused(tmp_path, capsys, case):
    edit, words = BROKEN[case]
    root = tree(tmp_path, edit)
    assert gj.main(["check", str(root)]) == 1
    out = capsys.readouterr().out
    assert "NOT CONSISTENT" in out and "consistent: " not in out
    if words:
        assert words in out


def test_release_file_must_agree(tmp_path, capsys):
    assert gj.main(["check", str(tree(tmp_path, sha_file=f"{'0' * 64}  {NAME}\n"))]) == 1
    assert f"release/{NAME}.sha256 says" in capsys.readouterr().out
    assert gj.main(["check", str(tree(tmp_path / "b", sha_file=False))]) == 1
    assert "is missing" in capsys.readouterr().out


def test_no_step_and_no_guide(tmp_path, capsys):
    assert gj.main(["check", str(tree(tmp_path, lambda t: t.replace("Download, join and check the file", "Get it")))]) == 1
    assert "has no step" in capsys.readouterr().out
    assert gj.main(["check", str(tmp_path / "nothing")]) == 2


@pytest.mark.parametrize("argv", [[], ["run"], ["run", "dos"], ["check", "a", "b"], ["run", "linux", "a", "b"], ["fly"]])
def test_wrong_use(argv, capsys):
    assert gj.main(argv) == 2
    assert "guide-join.py run windows|linux|macos" in capsys.readouterr().err


def test_swapped_exchanges_whole_words_only():
    line = "cat a.part1 a.part2 a.part10 > a"
    assert gj.swapped(line, "a.part1", "a.part2") == "cat a.part2 a.part1 a.part10 > a"
    assert gj.swapped("x a.part1", "a.part1", "a.part2") == "x a.part2"


def test_windows_lines_are_typed_into_both_powershells():
    (n1, c1, _), (n2, c2, _) = gj.shells("windows")
    assert (n1, c1) == ("Windows PowerShell", ["powershell", "-NoLogo", "-NoProfile", "-Command", "-"])
    assert (n2, c2) == ("PowerShell 7", ["pwsh", "-NoLogo", "-NoProfile", "-Command", "-"])
    assert gj.shells("macos")[0][1] == ["zsh", "-s"]
    assert gj.shells("linux")[0][1] == ["bash", "-s"]


# A release made of small files: the guide's names, a small ISO, sizes written into the step's prose.
ISO = bytes(range(256)) * 4000 + b"end"


def release(tmp_path: Path, monkeypatch, iso: bytes = ISO, parts: int = 4, digest=True, serve=None):
    """Serve iso in parts through file:// links; the guide's SHA-256 and sizes become the small ISO's."""
    sha = hashlib.sha256(ISO).hexdigest()
    gb = f"{len(ISO) / 1e9:.2f}"
    root = tree(
        tmp_path,
        lambda t: re.sub(rf"(`{re.escape(NAME)}` \()[\d.]+(?= GB;)", rf"\g<1>{gb}", t.replace(SHA, sha)),
        sha_file=f"{sha}  {NAME}\n",
    )
    files = tmp_path / "served"
    files.mkdir()
    k = -(-len(iso) // parts)
    assets = []
    for i in range(parts):
        data = iso[i * k : (i + 1) * k]
        f = files / f"{NAME}.part{i + 1}"
        f.write_bytes(data)
        a = {"name": f.name, "size": len(data), "browser_download_url": f.as_uri()}
        if digest:
            a["digest"] = "sha256:" + (hashlib.sha256(data).hexdigest() if digest is True else digest)
        assets.append(a)
    assets.append({"name": "SHA256SUMS", "size": 1, "browser_download_url": "file:///nonexistent"})
    seen = []

    def fake(repo, tag):
        seen.append((repo, tag))
        return serve(assets) if serve else assets

    monkeypatch.setattr(gj, "release_assets", fake)
    return root, seen


def go(system: str, root: Path, tmp_path: Path):
    report: list[str] = []
    ok = gj.run(system, root, str(tmp_path / "work"), report)
    return ok, "\n".join(report)


needs_sh = pytest.mark.skipif(not shutil.which("bash") or not shutil.which("sha256sum"), reason="needs bash and sha256sum")


@needs_sh
def test_linux_lines_as_the_guide_says(tmp_path, monkeypatch):
    root, seen = release(tmp_path, monkeypatch)
    ok, report = go("linux", root, tmp_path)
    assert ok, report
    assert seen == [("mattgrass2001-bit/tgos", f"v{VERSION}")]
    assert f"as expected: bash" in report and f"last line '{NAME}: OK'" in report
    assert f"parts 1 and 2 swapped: last line '{NAME}: FAILED'" in report
    assert "(equal to GitHub's digest)" in report
    assert report.endswith("result: AS THE GUIDE SAYS on Linux")
    assert sorted(p.name for p in (tmp_path / "work").iterdir()) == []  # parts and ISO removed


@needs_sh
def test_a_release_whose_parts_do_not_give_the_iso(tmp_path, monkeypatch):
    bad = bytearray(ISO)
    bad[len(ISO) // 2] ^= 1
    root, _ = release(tmp_path, monkeypatch, iso=bytes(bad))
    ok, report = go("linux", root, tmp_path)
    assert not ok
    assert f"NOT AS EXPECTED: bash" in report and f"last line '{NAME}: FAILED' (expected '{NAME}: OK')" in report
    assert report.endswith("result: NOT AS THE GUIDE SAYS on Linux")


@needs_sh
def test_a_broken_join_line_fails(tmp_path, monkeypatch):
    root, _ = release(tmp_path, monkeypatch)
    g = root / GUIDE
    # A join line that ends on a part, not the ISO: refused before anything is downloaded.
    g.write_text(g.read_text().replace(f"{P4} > {NAME}\n", f"{P4} > {NAME}.part9\n", 1))
    ok, report = go("linux", root, tmp_path)
    assert not ok and "does not end with the ISO's name" in report and "downloaded" not in report


@needs_sh
def test_more_or_fewer_parts_than_the_step(tmp_path, monkeypatch):
    root, _ = release(tmp_path, monkeypatch, parts=5)
    ok, report = go("linux", root, tmp_path)
    assert not ok and "the release serves the parts" in report
    root, _ = release(tmp_path / "b", monkeypatch, parts=4, serve=lambda a: a[1:])
    ok, report = go("linux", root, tmp_path / "b")
    assert not ok and "the release serves the parts" in report


@needs_sh
def test_sizes_in_the_prose_must_fit(tmp_path, monkeypatch):
    root, _ = release(tmp_path, monkeypatch)
    g = root / GUIDE
    g.write_text(re.sub(r"needs about [\d.]+ GB", "needs about 0 GB", g.read_text().replace(f"({len(ISO) / 1e9:.2f} GB;", "(6.21 GB;")))
    ok, report = go("linux", root, tmp_path)
    assert not ok
    assert "the step says 6.21 GB" in report and "the step says 0 GB" in report


@needs_sh
def test_a_digest_that_differs_stops_the_run(tmp_path, monkeypatch):
    root, _ = release(tmp_path, monkeypatch, digest="0" * 64)
    with pytest.raises(gj.Unusable, match="GitHub's digest"):
        go("linux", root, tmp_path)


@needs_sh
def test_a_missing_shell_stops_the_run(tmp_path, monkeypatch):
    root, _ = release(tmp_path, monkeypatch)
    monkeypatch.setattr(gj, "shells", lambda s: [("nosh", ["no-such-shell-here", "-s"], ["no-such-shell-here"])])
    with pytest.raises(gj.Unusable, match="no-such-shell-here is not installed"):
        go("linux", root, tmp_path)


@pytest.mark.skipif(not shutil.which("bash") or not shutil.which("shasum"), reason="needs bash and shasum")
def test_macos_lines_with_shasum(tmp_path, monkeypatch):
    # The Mac's lines, typed into bash where zsh is missing: shasum -c prints the same "NAME: OK" and "NAME: FAILED".
    root, _ = release(tmp_path, monkeypatch)
    if not shutil.which("zsh"):
        monkeypatch.setattr(gj, "shells", lambda s: [("bash", ["bash", "-s"], ["bash", "-c", "echo $BASH_VERSION"])])
    ok, report = go("macos", root, tmp_path)
    assert ok, report
    assert f"parts 1 and 2 swapped: last line '{NAME}: FAILED'" in report


@needs_sh
def test_main_writes_the_summary(tmp_path, monkeypatch, capsys):
    root, _ = release(tmp_path, monkeypatch)
    summary = tmp_path / "summary.md"
    monkeypatch.setenv("GITHUB_STEP_SUMMARY", str(summary))
    rc = gj.main(["run", "linux", str(tmp_path / "w")], root=root)
    assert rc == 0
    assert "- result: AS THE GUIDE SAYS on Linux" in summary.read_text()


def test_the_workflow():
    yaml = pytest.importorskip("yaml")
    wf = yaml.safe_load(WORKFLOW.read_text())
    on = wf.get("on", wf.get(True))
    assert set(on) == {"workflow_dispatch", "pull_request"}
    assert on["pull_request"]["branches"] == ["main"]
    assert {GUIDE, "release/**", ".github/scripts/guide-join.py", ".github/workflows/guide-join.yml"} <= set(on["pull_request"]["paths"])
    assert wf["permissions"] == {"contents": "read"}
    job = wf["jobs"]["lines"]
    assert sorted(m["system"] for m in job["strategy"]["matrix"]["include"]) == ["linux", "macos", "windows"]
    assert job["strategy"]["fail-fast"] is False
    text = WORKFLOW.read_text()
    assert "secrets." not in text
    for line in text.splitlines():
        if "uses:" in line:
            assert "@" in line and len(line.split("@")[1].split()[0]) == 40, line
    assert "guide-join.py run ${{ matrix.system }}" in text


@needs_sh
@pytest.mark.parametrize(
    "shell, words",
    [
        ("bash -s; exit 1", "exit 1"),  # the right last line, but the shell ends with an error
        ("bash -s >/dev/null", "last line ''"),  # the shell ends well, but prints nothing
    ],
)
def test_the_last_line_and_the_exit_code_both_count(tmp_path, monkeypatch, shell, words):
    root, _ = release(tmp_path, monkeypatch)
    monkeypatch.setattr(gj, "shells", lambda s: [("bash", ["bash", "-c", shell], ["bash", "-c", "echo x"])])
    ok, report = go("linux", root, tmp_path)
    assert not ok
    assert "NOT AS EXPECTED: bash x:" in report and words in report


@needs_sh
def test_main_exits_1_when_not_as_the_guide_says(tmp_path, monkeypatch, capsys):
    bad = bytearray(ISO)
    bad[7] ^= 1
    root, _ = release(tmp_path, monkeypatch, iso=bytes(bad))
    assert gj.main(["run", "linux", str(tmp_path / "w")], root=root) == 1
    assert "result: NOT AS THE GUIDE SAYS on Linux" in capsys.readouterr().out


@pytest.mark.parametrize(
    "system, good, want, got, rc, joined, fine",
    [
        ("windows", True, "True", "True", 0, 10, True),
        ("windows", True, "True", "True", 1, 10, False),
        # Windows: `-eq` prints False and PowerShell ends with 0 (its exit code follows $?): the swapped run passes on its line.
        ("windows", False, "False", "False", 0, 10, True),
        ("windows", False, "False", "True", 0, 10, False),
        ("linux", False, "x: FAILED", "x: FAILED", 1, 10, True),
        ("linux", False, "x: FAILED", "x: FAILED", 0, 10, False),
        ("macos", False, "x: FAILED", "x: FAILED", 1, 10, True),
        ("macos", True, "x: OK", "x: OK", 0, 9, False),  # a joined file of the wrong size
    ],
)
def test_how_a_run_is_judged(system, good, want, got, rc, joined, fine):
    assert gj.as_expected(system, good, want, got, rc, joined, 10) is fine


@pytest.mark.parametrize("text, fits", [("6.21", True), ("6.2", True), ("6", True), ("6.22", False), ("6.3", False), ("7", False)])
def test_sizes_as_printed(text, fits):
    assert gj.within(text, 6_214_385_664 / 1e9) is fits


def test_a_guide_with_windows_line_ends(tmp_path, capsys):
    assert gj.main(["check", str(tree(tmp_path, lambda t: t.replace("\n", "\r\n")))]) == 0
    assert "consistent: " in capsys.readouterr().out


def test_the_folder(tmp_path, monkeypatch):
    assert gj.pick_folder(str(tmp_path / "given" / "x"), "linux") == tmp_path / "given" / "x"
    assert (tmp_path / "given" / "x").is_dir()
    monkeypatch.setenv("RUNNER_TEMP", str(tmp_path / "temp"))
    monkeypatch.setattr(gj.Path, "home", classmethod(lambda cls: tmp_path / "home"))
    got = gj.pick_folder(None, "macos")
    assert got in (tmp_path / "temp" / "guide-join", tmp_path / "home" / "guide-join")
    assert (tmp_path / "temp" / "guide-join").is_dir() and (tmp_path / "home" / "guide-join").is_dir()


@needs_sh
def test_a_release_in_five_parts(tmp_path, monkeypatch):
    # A later release may need another number of parts: the step changed in every place that names them still runs as the guide says.
    root, _ = release(tmp_path, monkeypatch, parts=5)
    g = root / GUIDE
    t = g.read_text()
    p5 = f"{NAME}.part5"
    t = (t.replace(f"{P4} {NAME}\n", f"{P4} + {p5} {NAME}\n", 1)
          .replace(f"{P4} > {NAME}", f"{P4} {p5} > {NAME}")
          .replace("`, `.part2`, `.part3` and `.part4`", "`, `.part2`, `.part3`, `.part4` and `.part5`")
          .replace("four parts", "five parts"))
    g.write_text(t)
    ok, report = go("linux", root, tmp_path)
    assert ok, report
    assert "5 parts" in report


@needs_sh
def test_main_writes_the_summary(tmp_path, monkeypatch, capsys):
    root, _ = release(tmp_path, monkeypatch)
    summary = tmp_path / "summary.md"
    monkeypatch.setenv("GITHUB_STEP_SUMMARY", str(summary))
    rc = gj.main(["run", "linux", str(tmp_path / "w")], root=root)
    assert rc == 0
    assert "- result: AS THE GUIDE SAYS on Linux" in summary.read_text()


def test_the_workflow():
    yaml = pytest.importorskip("yaml")
    wf = yaml.safe_load(WORKFLOW.read_text())
    on = wf.get("on", wf.get(True))
    assert set(on) == {"workflow_dispatch", "pull_request"}
    assert on["pull_request"]["branches"] == ["main"]
    assert {GUIDE, "release/**", ".github/scripts/guide-join.py", ".github/workflows/guide-join.yml"} <= set(on["pull_request"]["paths"])
    assert wf["permissions"] == {"contents": "read"}
    job = wf["jobs"]["lines"]
    assert sorted(m["system"] for m in job["strategy"]["matrix"]["include"]) == ["linux", "macos", "windows"]
    assert job["strategy"]["fail-fast"] is False
    text = WORKFLOW.read_text()
    assert "secrets." not in text
    for line in text.splitlines():
        if "uses:" in line:
            assert "@" in line and len(line.split("@")[1].split()[0]) == 40, line
    assert "guide-join.py run ${{ matrix.system }}" in text


@needs_sh
@pytest.mark.parametrize(
    "shell, words",
    [
        ("bash -s; exit 1", "exit 1"),  # the right last line, but the shell ends with an error
        ("bash -s >/dev/null", "last line ''"),  # the shell ends well, but prints nothing
    ],
)
def test_the_last_line_and_the_exit_code_both_count(tmp_path, monkeypatch, shell, words):
    root, _ = release(tmp_path, monkeypatch)
    monkeypatch.setattr(gj, "shells", lambda s: [("bash", ["bash", "-c", shell], ["bash", "-c", "echo x"])])
    ok, report = go("linux", root, tmp_path)
    assert not ok
    assert "NOT AS EXPECTED: bash x:" in report and words in report


@needs_sh
def test_main_exits_1_when_not_as_the_guide_says(tmp_path, monkeypatch, capsys):
    bad = bytearray(ISO)
    bad[7] ^= 1
    root, _ = release(tmp_path, monkeypatch, iso=bytes(bad))
    assert gj.main(["run", "linux", str(tmp_path / "w")], root=root) == 1
    assert "result: NOT AS THE GUIDE SAYS on Linux" in capsys.readouterr().out


@pytest.mark.parametrize(
    "system, good, want, got, rc, joined, fine",
    [
        ("windows", True, "True", "True", 0, 10, True),
        ("windows", True, "True", "True", 1, 10, False),
        # Windows: `-eq` prints False and PowerShell ends with 0 (its exit code follows $?): the swapped run passes on its line.
        ("windows", False, "False", "False", 0, 10, True),
        ("windows", False, "False", "True", 0, 10, False),
        ("linux", False, "x: FAILED", "x: FAILED", 1, 10, True),
        ("linux", False, "x: FAILED", "x: FAILED", 0, 10, False),
        ("macos", False, "x: FAILED", "x: FAILED", 1, 10, True),
        ("macos", True, "x: OK", "x: OK", 0, 9, False),  # a joined file of the wrong size
    ],
)
def test_how_a_run_is_judged(system, good, want, got, rc, joined, fine):
    assert gj.as_expected(system, good, want, got, rc, joined, 10) is fine


@pytest.mark.parametrize("text, fits", [("6.21", True), ("6.2", True), ("6", True), ("6.22", False), ("6.3", False), ("7", False)])
def test_sizes_as_printed(text, fits):
    assert gj.within(text, 6_214_385_664 / 1e9) is fits


def test_a_guide_with_windows_line_ends(tmp_path, capsys):
    assert gj.main(["check", str(tree(tmp_path, lambda t: t.replace("\n", "\r\n")))]) == 0
    assert "consistent: " in capsys.readouterr().out


def test_the_folder(tmp_path, monkeypatch):
    assert gj.pick_folder(str(tmp_path / "given" / "x"), "linux") == tmp_path / "given" / "x"
    assert (tmp_path / "given" / "x").is_dir()
    monkeypatch.setenv("RUNNER_TEMP", str(tmp_path / "temp"))
    monkeypatch.setattr(gj.Path, "home", classmethod(lambda cls: tmp_path / "home"))
    got = gj.pick_folder(None, "macos")
    assert got in (tmp_path / "temp" / "guide-join", tmp_path / "home" / "guide-join")
    assert (tmp_path / "temp" / "guide-join").is_dir() and (tmp_path / "home" / "guide-join").is_dir()


@needs_sh
def test_a_release_in_four_parts(tmp_path, monkeypatch):
    # The next release may need four parts: the step changed in every place that names them still runs as the guide says.
    root, _ = release(tmp_path, monkeypatch, parts=4)
    g = root / GUIDE
    t = g.read_text()
    p4 = f"{NAME}.part4"
    t = (t.replace(f"{P3} {NAME}\n", f"{P3} + {p4} {NAME}\n", 1)
          .replace(f"{P3} > {NAME}", f"{P3} {p4} > {NAME}")
          .replace("`, `.part2` and `.part3`", "`, `.part2`, `.part3` and `.part4`")
          .replace("three parts", "four parts"))
    g.write_text(t)
    ok, report = go("linux", root, tmp_path)
    assert ok, report
    assert "4 parts" in report


@needs_sh
def test_main_writes_the_summary_when_it_cannot_run(tmp_path, monkeypatch):
    root, _ = release(tmp_path, monkeypatch, digest="0" * 64)
    summary = tmp_path / "summary.md"
    monkeypatch.setenv("GITHUB_STEP_SUMMARY", str(summary))
    assert gj.main(["run", "linux", str(tmp_path / "w")], root=root) == 2
    assert "- could not run: " in summary.read_text() and "GitHub's digest" in summary.read_text()
    assert list((tmp_path / "w").iterdir()) == []  # the part downloaded before the stop is removed


def test_a_download_that_breaks_off_is_tried_again(tmp_path, monkeypatch, capsys):
    f, waits, n = tmp_path / "x.part1", [], []
    f.write_bytes(b"whole file")
    asset = {"name": f.name, "size": 10, "browser_download_url": f.as_uri()}
    real = gj.urllib.request.urlopen
    monkeypatch.setattr(gj.time, "sleep", waits.append)

    class Short:                                                  # a connection that ends early, without an error
        def __init__(self): self.left = [b"who", b""]
        def __enter__(self): return self
        def __exit__(self, *a): pass
        def read(self, _n): return self.left.pop(0)

    def flaky(req, timeout):
        n.append(timeout)
        if len(n) == 1:
            raise TimeoutError("The read operation timed out")
        return Short() if len(n) == 2 else real(req, timeout=timeout)

    monkeypatch.setattr(gj.urllib.request, "urlopen", flaky)
    assert gj.download(asset, tmp_path / "got") == hashlib.sha256(b"whole file").hexdigest()
    assert (tmp_path / "got").read_bytes() == b"whole file" and len(n) == 3 and waits == [gj.PAUSE] * 2
    out = capsys.readouterr().out
    assert "timed out; tried again" in out and "3 bytes downloaded, the release says 10; tried again" in out

    monkeypatch.setattr(gj.urllib.request, "urlopen", lambda req, timeout: Short())      # it never gets better: the run stops
    with pytest.raises(gj.Unusable, match="3 bytes downloaded, the release says 10"):
        gj.download(asset, tmp_path / "got")
    assert len(waits) == 2 + gj.TRIES - 1
