"""tools/linkcheck.py (KI-43, E-221): it exits with 1 when a link is broken, so a script or this test suite can stop on it. The last test keeps the
project's main documents free of broken links on every run of the suite, in CI too."""
from __future__ import annotations

import importlib.util
import re
import subprocess
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[1]
TOOL = REPO / "tools" / "linkcheck.py"


def check(root: Path, *files: str) -> subprocess.CompletedProcess:
    return subprocess.run([sys.executable, "-I", str(TOOL), str(root), *files], capture_output=True, text=True, timeout=120)


@pytest.fixture
def docs(tmp_path):
    (tmp_path / "sub").mkdir()
    (tmp_path / "sub" / "b.md").write_text("# Title\n\n## A heading, with `code`\n\n## Dup\n\n## Dup\n\n## Größe und Zeit\n\ntext\n")
    (tmp_path / "file.txt").write_text("x\n")
    return tmp_path


@pytest.mark.parametrize("link", ["sub/b.md", "sub/b.md#title", "sub/b.md#a-heading-with-code", "sub/b.md#dup", "sub/b.md#dup-1",
                                  "sub/b.md#größe-und-zeit", "/sub/b.md#title", "file.txt", "https://example.invalid/x.md#nothing",
                                  "mailto:someone@example.invalid", "#here"])
def test_a_good_link_exits_with_0(docs, link):
    (docs / "a.md").write_text(f"# Here\n\nSee [it]({link}).\n")
    r = check(docs, "a.md")
    assert (r.returncode, r.stdout) == (0, "0 broken links\n"), r.stderr


@pytest.mark.parametrize("link, said", [("sub/c.md", "missing file sub/c.md"), ("sub/b.md#nowhere", "missing anchor sub/b.md#nowhere"),
                                        ("#nowhere", "missing anchor #nowhere"), ("../outside-of-it.md", "missing file ../outside-of-it.md"),
                                        ("sub/b.md#dup-2", "missing anchor sub/b.md#dup-2"), ("/etc/hostname", "missing file /etc/hostname")])
def test_a_broken_link_exits_with_1_and_is_named(docs, link, said):
    (docs / "a.md").write_text(f"# Here\n\nSee [it]({link}).\n")
    r = check(docs, "a.md")
    assert r.returncode == 1 and r.stdout == f"a.md: {said}\n1 broken links\n", (r.stdout, r.stderr)


def test_every_broken_link_is_counted_over_several_files(docs):
    (docs / "a.md").write_text("[1](x.md) [2](sub/b.md#no)\n")
    (docs / "c.md").write_text("[3](y.md)\n")
    r = check(docs, "a.md", "c.md")
    assert r.returncode == 1 and r.stdout.splitlines()[-1] == "3 broken links"


def test_a_link_in_a_code_block_is_not_checked(docs):
    (docs / "a.md").write_text("```\n[it](nowhere.md)\n```\n")
    assert check(docs, "a.md").returncode == 0


def test_a_link_in_inline_code_is_not_checked_but_a_link_around_code_is(docs):
    (docs / "a.md").write_text("Write `[x](nowhere.md)` or ``[y](`gone.md`)``. See [`b.md`](sub/b.md) and [`c.md`](sub/c.md).\n")
    r = check(docs, "a.md")
    assert r.returncode == 1 and r.stdout == "a.md: missing file sub/c.md\n1 broken links\n"


def test_a_file_that_cannot_be_read_counts_and_does_not_end_in_a_traceback(docs):
    r = check(docs, "missing.md")
    assert r.returncode == 1 and r.stdout == "missing.md: cannot be read (No such file or directory)\n1 broken links\n" and "Traceback" not in r.stderr


@pytest.mark.parametrize("args", [[], ["."]])
def test_without_a_root_or_a_file_it_says_how_to_use_it(docs, args):
    """A shell glob that matched nothing leaves only the root: that must not look like "0 broken links"."""
    r = subprocess.run([sys.executable, "-I", str(TOOL), *args], capture_output=True, text=True, timeout=60, cwd=docs)
    assert r.returncode == 2 and "usage:" in r.stderr and r.stdout == ""


def test_the_main_documents_have_no_broken_link():
    """The documents to read first, and the homes that CONTRIBUTING.md's table names. A pull request that breaks a link or a heading anchor
    in them fails here."""
    files = ["README.md", "CONTRIBUTING.md", "CLAUDE.md", "DEVELOPMENT.md", "SECURITY.md", "evidence/README.md", "image/README.md", "docs/upstream/README.md",
             *(p.name for p in REPO.glob("HANDOFF-*.md")), *(f"docs/{p.name}" for p in sorted((REPO / "docs").glob("*.md")))]
    r = check(REPO, *files)
    assert r.returncode == 0, r.stdout


def test_no_document_still_waits_for_a_result():
    """While a run goes on, `@@NAME@@` holds the place of its result. None may be left when a pull request merges."""
    documents = [p for p in REPO.rglob("*.md") if not any(part.startswith(".") for part in p.relative_to(REPO).parts)]
    assert len(documents) > 100
    assert [f"{p.relative_to(REPO)}: {place}" for p in documents for place in re.findall(r"@@[A-Z0-9_-]+@@", p.read_text(errors="replace"))] == []


def test_a_program_points_only_at_sections_that_the_guide_has():
    """The guide's headings change with the guide, and a text of the system that names one must not lead nowhere (IN-12)."""
    guide = REPO / "docs/install-and-recovery.md"
    spec = importlib.util.spec_from_file_location("linkcheck", TOOL)
    spec.loader.exec_module(tool := importlib.util.module_from_spec(spec))
    links = [m for f in (REPO / "src/tgos").rglob("*.py") for m in re.findall(r"\{GUIDE\}#([\w-]+)", f.read_text())]
    assert len(links) >= 2 and not set(links) - tool.anchors(guide)
    headings = dict(re.findall(r"^#+ (\d+(?:\.\d+)?)\.? (.+)$", guide.read_text(), re.M))
    said = re.findall(r"guide, section (\d+(?:\.\d+)?)", (REPO / "tools/switch-from-bazzite.py").read_text())
    assert sorted(said) == ["2", "7.2"] and headings["2"] == "Install from the ISO" and "bad shim signature" in headings["7.2"]
