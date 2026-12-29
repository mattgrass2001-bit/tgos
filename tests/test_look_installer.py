"""TGOS's look for the installer (packaging/look/installer, packaging/look/draw/installer.py, lab/iso-interactive-finish.sh).

Anaconda itself has drawn every page with it (lab/installer-pages); here is what a change could break without anybody seeing it before the next installation: a file that is missing, an English text
that lost the installer's own %s or its warning, a color without a name, a text that can't be read on its ground, and a fault in the look that would end the installer."""
import gettext
import importlib.util
import itertools
import json
import re
import subprocess
import sys
import types
from pathlib import Path

import pytest

from test_look import LOOK, contrast, program

REPO = LOOK.parents[1]
INSTALLER = LOOK / "installer"
ADDON = "usr/share/anaconda/addons/org_tgos_look"
PIXMAPS = "usr/share/anaconda/pixmaps/tgos"
draw, colors = program(LOOK / "draw/installer.py"), program(LOOK / "draw/colors.py")
FONTS = ["AdwaitaSans-Regular.ttf", "NotoSansThai[wght].ttf"]
WORDS = draw.words((INSTALLER / "words.txt").read_text())


@pytest.fixture(scope="module", params=["dark", "light"])
def product(request, tmp_path_factory):
    out = tmp_path_factory.mktemp(request.param)
    for font in FONTS:
        (out / font).write_bytes(b"letters")
    draw.main(out / "tree", request.param, *(out / font for font in FONTS))
    return out / "tree"


def test_every_file_is_at_the_place_where_the_installer_looks(product):
    names = {str(p.relative_to(product)) for p in product.rglob("*") if p.is_file()}
    assert {f"{ADDON}/look.py", f"{ADDON}/gui/spokes/look.py", f"{PIXMAPS}/look.css", f"{PIXMAPS}/ground.jpg", f"{PIXMAPS}/sign.svg", f"{PIXMAPS}/gtk-3.0/gtk.css", f"{PIXMAPS}/gtk-3.0/settings.ini",
            "usr/share/icons/TGOS/index.theme", *(f"usr/share/fonts/tgos/{font}" for font in FONTS), "usr/share/locale/en/LC_MESSAGES/anaconda.mo", "usr/share/locale/en_GB/LC_MESSAGES/anaconda.mo"} <= names
    assert not [n for n in names if "__pycache__" in n] and not [p for p in product.rglob("*") if p.is_symlink()]        # product.img may hold only files and folders
    code = (product / ADDON / "look.py").read_text()
    for asked in re.findall(r'OURS \+ "([^"]+)"', code):
        assert f"{PIXMAPS}/{asked}" in names, asked
    settings = (product / PIXMAPS / "gtk-3.0/settings.ini").read_text()
    assert ("prefer-dark-theme=1" in settings) == ("/* dark */" in (product / PIXMAPS / "look.css").read_text())
    assert (product / PIXMAPS / "gtk-3.0" / re.search(r'url\("(.*?)"\)', (product / PIXMAPS / "gtk-3.0/gtk.css").read_text())[1]).resolve() == (product / PIXMAPS / "look.css").resolve()


def test_every_color_of_the_style_sheet_has_a_name_and_every_bracket_an_end(product):
    css = re.sub(r"/\*.*?\*/", "", (product / PIXMAPS / "look.css").read_text(), flags=re.S)
    given = set(re.findall(r"@define-color (\w+)", css))
    assert set(re.findall(r"@(\w+)", css)) - {"define"} <= given and css.count("{") == css.count("}")
    assert not re.search(r"text-transform|font-size:\s*[0-8](\.\d+)?pt", css)                                        # nothing in capitals only, nothing too small to read


@pytest.mark.parametrize("c", [colors.DARK, colors.LIGHT], ids=["dark", "light"])
def test_every_text_can_be_read(c):
    card = c["window2" if c is colors.DARK else "view"]
    rgb = colors.rgb
    for ground in {c["window"], card, c["view"]}:
        for text in ("text", "mute", "good", "warn", "bad", "link"):
            assert contrast(rgb(c[text]), rgb(ground)) >= 4.5, (text, ground)
    assert contrast("255,255,255", rgb(c["select"])) >= 4.5                                                          # the main button and a chosen line


def test_our_english_words_are_the_ones_that_anaconda_finds(product):
    for language, program in itertools.product(("en", "en_GB"), ("anaconda", "blivet-gui")):
        with (product / f"usr/share/locale/{language}/LC_MESSAGES/{program}.mo").open("rb") as f:
            found = gettext.GNUTranslations(f)              # what the installer reads it with: a broken file would end it before the look can say anything
        for old, new in WORDS.items():
            assert found.gettext(old) == new
        assert found.gettext("a text without words of ours") == "a text without words of ours"


@pytest.mark.parametrize("old", WORDS)
def test_our_words_keep_what_the_installer_puts_in_and_what_it_warns_of(old):
    new, said = WORDS[old], old.rpartition("\x04")[2]
    put_in = lambda text: sorted(re.findall(r"%(?:\(\w+\))?[sd]|\{\w*\}", text))                                     # noqa: E731
    left_out = {"%(name)s", "%(version)s", "{version}"} | ({"{}"} if said.startswith("Deployment ") else set())      # TGOS, the number of Fedora's version, and a checksum
    assert not set(put_in(new)) - set(put_in(said)) and set(put_in(said)) - set(put_in(new)) <= left_out
    assert said.count("_") >= new.count("_") <= 1 and ("_" in new) == ("_" in said)                                  # the key that opens it with Alt
    for danger in ("delete", "erase", "destroy", "lost", "<b>warning"):
        assert (danger in said.lower()) <= (danger in new.lower()), danger
    assert not re.search(r"[A-Z]{5,}", new.replace("iSCSI", "")), "in capitals only"


ANACONDA = {"get_product_name": lambda: "TGOS", "get_product_version": lambda: "45", "_": lambda text: text, "C_": lambda where, text: text}


@pytest.fixture
def anaconda(product, monkeypatch):
    """The installer's Python without its windows: PyGObject is not there, so the look loads and is not put on. `said` is its log."""
    said = []
    log = types.SimpleNamespace(exception=lambda text, *a: said.append((text, sys.exc_info()[1])), info=lambda text, *a: said.append((text, None)))
    for name in "pyanaconda", "pyanaconda.core":
        monkeypatch.setitem(sys.modules, name, types.ModuleType(name))
    for name, has in (("pyanaconda.anaconda_loggers", {"get_module_logger": lambda name: log}), ("pyanaconda.core.i18n", ANACONDA), ("pyanaconda.core.product", ANACONDA)):
        monkeypatch.setitem(sys.modules, name, types.SimpleNamespace(**has))
    monkeypatch.setitem(sys.modules, "gi", None)
    monkeypatch.syspath_prepend(str(product / ADDON).rpartition("/")[0])
    monkeypatch.setattr(sys, "dont_write_bytecode", True)
    for name in [n for n in sys.modules if n.startswith("org_tgos_look")]:
        monkeypatch.delitem(sys.modules, name)
    yield types.SimpleNamespace(said=said, put_on=lambda: load(product / ADDON / "gui/spokes/look.py"), look=product / ADDON / "look.py")
    for name in [n for n in sys.modules if n.startswith("org_tgos_look")]:
        del sys.modules[name]


def load(path):
    spec = importlib.util.spec_from_file_location("spokes.look", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_the_installer_without_gtk_goes_on_without_the_look(anaconda):
    anaconda.put_on()
    assert [text for text, _ in anaconda.said] == ["TGOS: the installer has other windows than the look was made for; it goes on without the look"]


@pytest.mark.parametrize("fault, kind", [("def (", SyntaxError), ("import nothing_there", ImportError), ("nothing_there()", NameError), ("raise RuntimeError('x')", RuntimeError)])
def test_no_fault_in_the_look_ends_the_installer(anaconda, fault, kind):
    """Anaconda lets only an ImportError pass when it loads its pages. With any other fault it stopped before its first page."""
    whole = anaconda.look.read_text()
    anaconda.look.write_text(whole + "\n" + fault + "\n")
    try:
        anaconda.put_on()
    finally:
        anaconda.look.write_text(whole)
    assert [isinstance(e, kind) for text, e in anaconda.said if text == "TGOS: the installer goes on without the look"] == [True]


@pytest.mark.parametrize("language, text, seen", [
    ("en_US.UTF-8", "NETWORK & HOST NAME", "Network & host name"), ("en_US.UTF-8", "Disk", "Disk"), ("en_US.UTF-8", "WELCOME TO TGOS", "Welcome to TGOS"), ("fr_FR.UTF-8", "DISTRIBUTION DU CLAVIER", "Distribution du clavier"),
    ("de_DE.UTF-8", "NETZWERK UND RECHNERNAME", "Netzwerk und Rechnername"), ("ar_EG.UTF-8", "ملخص التثبيت", "ملخص التثبيت")])
def test_a_heading_in_capitals_becomes_a_sentence(anaconda, monkeypatch, language, text, seen):
    anaconda.put_on()
    monkeypatch.setenv("LANG", language)
    assert sys.modules["org_tgos_look.look"].sentence(text) == seen


def test_the_name_goes_without_the_number_of_fedoras_version(anaconda):
    anaconda.put_on()
    ours = sys.modules["org_tgos_look.look"].unnumbered
    assert ours("TGOS 45 is installed") == "TGOS is installed" and ours("TGOS-45 INSTALLATION") == "TGOS INSTALLATION" and ours("TGOS 450, Fedora 45") == "TGOS 450, Fedora 45"


def test_the_look_has_no_page_of_its_own_and_writes_to_no_disk():
    """It is only a look: nothing in it may answer a question, choose a disk or run a program."""
    code = (INSTALLER / "product" / ADDON / "look.py").read_text() + (INSTALLER / "product" / ADDON / "gui/spokes/look.py").read_text()
    assert "Spoke)" not in code and code.count("__all__ = []") == 2
    assert not re.search(r"\b(subprocess|os\.system|execWith\w+|get_proxy|open\([^)]*['\"][wax+])", code)


def test_a_walk_that_lost_a_text_is_noticed(tmp_path, capsys):
    """lab/installer-pages/same_words.py compares every text of the plain installer with the pages in the look."""
    walk = program(REPO / "lab/installer-pages/same_words.py")
    plain = {"disk": ["INSTALLATION DESTINATION", "Encryption", "All data on this disk will be erased!"], "main": ["TGOS 45 INSTALLATION", "_Begin".strip("_")]}
    look = {"disk": ["Disk", "All data on this disk will be erased!", "Encrypt my data."], "main": ["Begin", "Install TGOS"]}
    for name, texts in ("plain", plain), ("look", look), ("lost", look | {"disk": ["Disk", "All data on this"]}):
        (tmp_path / name).mkdir()
        (tmp_path / name / "texts.json").write_text(json.dumps(texts))
    assert walk.main([str(tmp_path / "plain"), str(tmp_path / "look")]) == 0
    capsys.readouterr()
    assert walk.main([str(tmp_path / "plain"), str(tmp_path / "lost")]) == 1 and "All data on this disk will be erased!" in capsys.readouterr().out
    # a text that the look leaves out needs the one that says the same, on the same page
    note = "Note:  The settings you make on this screen will not be applied until you click on the main menu's 'Begin Installation' button."
    for name, texts in ("plain", {"custom": [note]}), ("look", {"custom": ["Nothing is written to your disks until you press Install TGOS."]}), ("lost", {"custom": ["Custom partitioning"]}):
        (tmp_path / name / "texts.json").write_text(json.dumps(texts))
    assert [walk.main([str(tmp_path / "plain"), str(tmp_path / name)]) for name in ("look", "lost")] == [0, 1]
    # what is put into a text counts, and a walk that ended early is no result
    for name, texts in ("plain", {"main": ["America/New York timezone"]}), ("look", {"main": ["New York"]}), ("lost", {"main": ["Time and date"]}), ("short", {}):
        (tmp_path / name).mkdir(exist_ok=True)
        (tmp_path / name / "texts.json").write_text(json.dumps(texts))
    assert [walk.main([str(tmp_path / "plain"), str(tmp_path / name)]) for name in ("look", "lost", "short")] == [0, 1, 1] and walk.main([str(tmp_path / "short")] * 2) == 1


@pytest.mark.parametrize("looked, log, faults, ends_with", [
    ("True True", "TGOS: the look is on", "", 0), ("False False", "", "CUT a word of Fedora's", 0), ("True True", "TGOS: the look is on", "CUT a word", 1),
    ("True True", "TGOS: a part of the look failed; the installer goes on without it", "", 1), ("False True", "", "", 1)], ids=["good", "plain", "cut", "failed", "fell off"])
def test_a_walk_says_when_the_look_has_a_fault_or_is_not_there(tmp_path, monkeypatch, looked, log, faults, ends_with):
    monkeypatch.syspath_prepend(str(REPO / "lab/installer-pages"))
    walk = program(REPO / "lab/installer-pages/tour.py")

    class Stand:
        def __init__(self, name): pass
        def picture(self, *a): pass
        def log(self, name): return log
        def do(self, code, helpers=False): return faults if "check()" in code else '["words"]' if "texts()" in code else looked if "tgos_look" in code else ""
    monkeypatch.setattr(walk, "Installer", Stand)
    assert walk.main(["one", str(tmp_path / "out"), "main"]) == ends_with


@pytest.mark.parametrize("step, said, ends_with", [
    ("quit", {"asked()": "a question", "close()": "none left"}, 0),
    ("quit", {"asked()": "none: no question, none", "close()": "none left"}, 1),                                     # no such button
    ("quit", {"asked()": "a question", "close()": "closed"}, 1),                                                     # it does not go
    ("keyboard", {"enter(": "entered"}, 0), ("keyboard", {"enter(": "none: still the main page"}, 1), ("network", {"enter(": "off"}, 1),
    ("disk-passphrase", {"part('encryptionCheckbox').set_active(True)": "Traceback: StopIteration", "asked()": "a question", "close()": "none left"}, 1),
    ("languages", {"leave()": "still SpokeWindow"}, 1)], ids=["good", "no button", "stays", "page", "no page", "page is off", "fault before the question", "the page stays"])
def test_a_walk_says_when_a_step_did_not_come_about(tmp_path, monkeypatch, step, said, ends_with):
    """"Nothing reported" would otherwise also be the result of a walk that never left the first page."""
    monkeypatch.syspath_prepend(str(REPO / "lab/installer-pages"))
    walk = program(REPO / "lab/installer-pages/tour.py")
    good = {"enter(": "entered", "leave()": "main page", "asked()": "a question", "close()": "none left", "press(": "pressed", "SOON": "pressed", "check()": "", "texts()": '["words"]', "tgos_look": "True True"}

    class Stand:
        def __init__(self, name): pass
        def picture(self, *a): pass
        def log(self, name): return "TGOS: the look is on"
        def do(self, code, helpers=False): return next((what for part, what in {**said, **{k: v for k, v in good.items() if k not in said}}.items() if part in code), "")
    monkeypatch.setattr(walk, "Installer", Stand)
    monkeypatch.setattr(walk.time, "sleep", lambda seconds: None)
    assert walk.main(["one", str(tmp_path / "out"), step]) == ends_with


def test_stopping_an_installer_leaves_another_program_with_its_number_alone(tmp_path, monkeypatch):
    """The file with the number outlives a restart of the PC; the number then belongs to somebody else."""
    monkeypatch.setenv("INSTALLER_PAGES", str(tmp_path))
    run = program(REPO / "lab/installer-pages/run.py")
    with subprocess.Popen(["sleep", "60"], start_new_session=True) as other:
        try:
            one = run.Installer("one")
            one.dir.mkdir(parents=True, exist_ok=True)
            (one.dir / "pid").write_text(str(other.pid))
            one.stop()
            assert other.poll() is None and not (one.dir / "pid").exists() and str(one.dir).startswith(str(tmp_path))
        finally:
            other.kill()


def test_the_page_about_the_disk_says_once_that_nothing_is_written_yet():
    """The words stay in words.txt for the installer without the look, and look.py takes the second one away by its exact end."""
    told = re.search(r'^TOLD = "(.*?)"', (INSTALLER / "product" / ADDON / "look.py").read_text(), re.M)[1]
    assert next(new for old, new in WORDS.items() if old.startswith("Select the device(s)")).endswith(told)
