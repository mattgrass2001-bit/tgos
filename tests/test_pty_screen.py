"""lab/pty-screen.py: the screen a full-screen terminal program leaves (used by lab/handoff-setup-test.sh, E-061)."""
import importlib.util
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("pty_screen", REPO / "lab" / "pty-screen.py")
ps = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ps)

ESC = "\x1b"


def test_words_placed_with_cursor_moves_make_one_line():
    """Claude Code draws 'Welcome to Claude Code' word by word, with colours and cursor moves between the words."""
    text = f"{ESC}[2J{ESC}[1;1H{ESC}[38;2;215;119;87mWelcome{ESC}[39m{ESC}[1Cto{ESC}[1;12H{ESC}[1mClaude{ESC}[22m Code{ESC}[2;3HLet's get started."
    screen = ps.render(text, rows=4, cols=40)
    assert screen[0] == "Welcome to Claude Code" and screen[1] == "  Let's get started." and screen[2:] == ["", ""]


def test_a_redraw_replaces_what_was_there():
    """Ink redraws by going up and erasing lines: only the last frame stays."""
    text = "frame one\r\nline two\r\n" + f"{ESC}[2A{ESC}[2K{ESC}[Gframe two{ESC}[1B{ESC}[2K{ESC}[Gshort"
    assert ps.render(text, rows=3, cols=20)[:2] == ["frame two", "short"]


def test_titles_charsets_and_the_alternate_screen_leave_no_marks():
    text = f"old{ESC}]0;window title{ESC}\\{ESC}(B{ESC}[?1049h{ESC}]2;other\x07new"
    assert ps.render(text, rows=2, cols=10) == ["   new", ""]


def test_the_last_line_scrolls():
    """The pty's line discipline turns a program's \\n into \\r\\n, so that is what the screen receives."""
    assert ps.render("a\r\nb\r\nc", rows=2, cols=5) == ["b", "c"]
