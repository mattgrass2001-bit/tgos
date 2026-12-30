"""What a player reads says what TGOS does and what to do next (D-390, CONTRIBUTING.md "Writing style").

A limit stands there when it is definite and the reader would otherwise decide wrongly. The phrases below never are that: they tell how little was tried or how small the
project is, and leave the reader with nothing to do. Say the fact instead, or leave the sentence out. How something was tested belongs in the records.
"""

import ast
import re
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parent.parent
EMPTY = re.compile(r"as far as (?:TGOS|we) (?:can|know)|as far as it can (?:tell|see)|to our knowledge|no promise|not a promise|cannot promise|can't promise|small project|early prototype|development version"
                   r"|hopefully|unfortunately|makes? no claim|TGOS has no information about|(?:do|does)(?:n't| not) know anything about|(?:TGOS|we|the project) (?:has|have)(?:n't| not) (?:tried|proven)\b"
                   r"|(?:has|have)(?:n't| not) recorded a (?:start|whole match)|\bnot tried (?:on|by|either)\b|\[UNTESTED\]", re.I)
PROGRAMS = sorted([p for d in ("dashboard", "policy", "status") for p in (REPO / "src/tgos" / d).glob("*.py")] + list((REPO / "src/tgos").glob("*.py"))
                  + [p for p in (REPO / "image/files/usr/libexec/tgos").iterdir() if p.is_file()] + list((REPO / "image/installer/product").rglob("*.py"))
                  + [REPO / "image/files/usr/share/ublue-os/just/60-custom.just", REPO / "tools/check-windows-pc.py", REPO / "tools/switch-from-bazzite.py"])
PAGES = [REPO / x for x in ("README.md", "SECURITY.md", "docs/when-something-goes-wrong.md", "docs/install-and-recovery.md")]
MARK = "[UNTESTED]"                         # on a page it is allowed: a step that nobody has tried keeps it (rule 2)


def said(path):
    """[(line number, text)]: the strings of a Python program without its docstrings (its own one counts when it prints it as its help), or the lines of a script without its comments."""
    text = path.read_text(encoding="utf-8")
    if path.suffix != ".py" and "python" not in text.split("\n", 1)[0]:
        return [(n, x) for n, x in enumerate(text.splitlines(), 1) if not x.lstrip().startswith("#")]
    tree = ast.parse(text)
    docs = {id(n.body[0].value) for n in ast.walk(tree) if isinstance(n, (ast.Module, ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)) and n.body and isinstance(n.body[0], ast.Expr)}
    if "__doc__" in text:
        docs.discard(id(tree.body[0].value))
    return [(n.lineno, n.value) for n in ast.walk(tree) if isinstance(n, ast.Constant) and isinstance(n.value, str) and id(n) not in docs]


@pytest.mark.parametrize("path", PROGRAMS, ids=lambda p: str(p.relative_to(REPO)))
def test_a_text_calls_the_terminal_what_the_start_menu_calls_it(path):
    """RL-13: "in Konsole" sent people to a name that TGOS's start menu doesn't show."""
    assert not [f"line {n}: {text!r}" for n, text in said(path) if "Konsole" in text]


@pytest.mark.parametrize("path", PROGRAMS, ids=lambda p: str(p.relative_to(REPO)))
def test_a_program_does_not_tell_how_little_was_tried(path):
    found = [f"line {n}: {m[0]!r} in {text[max(0, m.start() - 60):m.end() + 40]!r}" for n, text in said(path) for m in EMPTY.finditer(text)]
    assert not found, "say the fact, or leave it out (D-390):\n" + "\n".join(found)


@pytest.mark.parametrize("path", PAGES, ids=lambda p: str(p.relative_to(REPO)))
def test_a_page_for_players_does_not_belittle_itself(path):
    text = " ".join(path.read_text(encoding="utf-8").split())            # a phrase may stand across two lines
    found = [f"{m[0]!r} in {text[max(0, m.start() - 60):m.end() + 40]!r}" for m in EMPTY.finditer(text) if m[0] != MARK]
    assert not found, "say the fact, or leave it out (D-390):\n" + "\n".join(found)


def test_the_page_says_what_its_mark_means():
    for name in ("docs/when-something-goes-wrong.md", "docs/install-and-recovery.md"):
        text = " ".join((REPO / name).read_text(encoding="utf-8").replace("\n>", "\n").split())
        assert re.search(r"\*\*\[UNTESTED\]\*\* marks a step (?:of TGOS )?that nobody has tried", text), name


def test_what_must_be_known_is_still_said():
    """The other half of the rule: a reader who would decide wrongly without a limit is told it."""
    readme = " ".join((REPO / "README.md").read_text(encoding="utf-8").replace("\n>", "\n").split())
    for fact in ("The installation erases the disk", "Needs Windows", "on a spare PC", "no anti-cheat company has reviewed it", "Each game's maker decides that", "one real PC", "virtual PCs only"):
        assert fact in readme, fact
    from tgos import games
    from tgos.dashboard import simple
    assert "up to its publisher and its anti-cheat" in games.NOT_A_PROMISE and "up to its publisher and its anti-cheat" in simple.ABOUT


@pytest.mark.parametrize("text,empty", [
    ("As far as TGOS knows, it makes no difference.", True), ("The reason, as far as it can tell, is below.", True), ("This is no promise that a game lets you play.", True),
    ("Unfortunately, it stopped.", True), ("TGOS hasn't tried that.", True), ("Not tried on TGOS.", True), ("Restart the PC [UNTESTED].", True),
    ("TGOS hasn't recorded a crash on this PC.", False), ("The security chip hasn't recorded this start of the PC.", False), ("The game didn't tell TGOS why it closed.", False),
    ("It couldn't be checked: see above.", False),
])
def test_a_result_without_an_answer_is_no_empty_phrase(text, empty):
    assert bool(EMPTY.search(text)) is empty


# D-555 (CONTRIBUTING.md "Writing style"): written for adults who use computers. Only the clearest phrases; the rest needs a reader.
TALKS_DOWN = re.compile(r"an operating system is\b|is the program that runs your|is a window where you type|a guard that|don['’]t worry|do not worry|don['’]t panic|no worries"
                        r"|\bsimply (?:press|click|type|restart|open|tap|choose|pick)\b|(?<!not )\bjust (?:press|click|tap|open|start|keep|restart|play|type|run)\b|you['’]re (?:all )?set\b"
                        r"|\bcongratulations\b|happy gaming|\bhave fun\b|\bsit back\b|\bit(?: is|['’]s) easy\b"
                        r"|\bin the middle of your controller\b|\balways brings you back\b|\bwhen(?:ever)? you['’]re ready\b|\byou can keep playing\b|\byou install show up here\b|\bafter that it opens from here\b", re.I)
LOOK = sorted(p for d in ("packaging/look/files", "packaging/apps/files") for p in (REPO / d).rglob("*") if p.is_file() and (p.suffix == ".qml" or "libexec" in p.parts))
CONSOLE = sorted(p for d in ("packaging/console/qml", "packaging/console/settings", "src/tgos/console") for p in (REPO / d).iterdir() if p.suffix in (".qml", ".py"))
EVERY_PAGE = PAGES + [REPO / "docs/protected-gaming-mode.md"] + sorted((REPO / "release").glob("notes-*.md"))


@pytest.mark.parametrize("path", PROGRAMS + LOOK + CONSOLE, ids=lambda p: str(p.relative_to(REPO)))
def test_a_program_does_not_talk_down(path):
    found = [f"line {n}: {m[0]!r} in {text[max(0, m.start() - 60):m.end() + 40]!r}" for n, text in said(path) for m in TALKS_DOWN.finditer(text)]
    assert not found, "write for an adult who uses computers (D-555):\n" + "\n".join(found)


@pytest.mark.parametrize("path", EVERY_PAGE, ids=lambda p: str(p.relative_to(REPO)))
def test_a_page_does_not_talk_down(path):
    text = " ".join(path.read_text(encoding="utf-8").replace("*", "").split())
    found = [f"{m[0]!r} in {text[max(0, m.start() - 60):m.end() + 40]!r}" for m in TALKS_DOWN.finditer(text)]
    assert not found, "write for an adult who uses computers (D-555):\n" + "\n".join(found)


@pytest.mark.parametrize("text,down", [
    ("An operating system is the program that runs your PC.", True), ("Many games come with a guard that checks.", True), ("Don't worry.", True),
    ("The button in the middle of your controller always brings you back here.", True), ("Restart when you’re ready.", True), ("Games you install show up here.", True), ("Hold the center (home) button for 3 seconds.", False),
    ("Just start it again.", True), ("So just play on.", True), ("Simply click Next.", True), ("You're set", True), ("It's easy.", True),
    ("Do not just press Enter here.", False), ("Start it again.", False), ("It just started.", False), ("The disk was set up.", False),
])
def test_what_counts_as_talking_down(text, down):
    assert bool(TALKS_DOWN.search(text)) is down
