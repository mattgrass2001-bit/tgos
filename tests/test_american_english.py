"""The repository is written in American English (CONTRIBUTING.md "Writing style", D-435): tools/american.py finds British spellings, phrases and dates.

The first test is the check itself. The others hold the converter to what it must not do: change a name that something depends on, or words that
belong to somebody else. Most of those cases are ones a second review broke a first version with."""
import importlib.util
import io
import types
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parent.parent
spec = importlib.util.spec_from_file_location("american", REPO / "tools" / "american.py")
american = importlib.util.module_from_spec(spec)
spec.loader.exec_module(american)


def test_the_repository_is_in_american_english():
    found = [line for name in american.files(REPO) if (text := american.read(REPO / name)) is not None for line in american.report(text, name)]
    assert not found, ("write it the American way (python3 -I tools/american.py write . does most of it), or add a name or a quotation to KEEP in "
                       "tools/american.py:\n" + "\n".join(found))


@pytest.mark.parametrize("name,before,after", [
    ("a.md", "The colour was cancelled.", "The color was canceled."),
    ("a.md", "Behaviour, BEHAVIOUR and behaviour.", "Behavior, BEHAVIOR and behavior."),
    ("a.md", "We organised, analysed and re-enrolled it, then enrolled it: enrol, pre-enrol, enrolment, licence, judgement, grey, towards.",
             "We organized, analyzed and re-enrolled it, then enrolled it: enroll, pre-enroll, enrollment, license, judgment, gray, toward."),
    ("a.md", "The kernel-labelled centre of a data centre's catalogue: a defence-in-depth rule.",
             "The kernel-labeled center of a data center's catalog: a defense-in-depth rule."),
    ("a.md", "Rasterise, quantise, parametrise, systematise and atomise it recognisably.",
             "Rasterize, quantize, parametrize, systematize and atomize it recognizably."),
    ("a.md", "For ever, a power cut, two power cuts in a row, mains power, straight away, at weekends, the other way round, it turned round.",
             "Forever, a power loss, two power losses in a row, AC power, right away, on weekends, the other way around, it turned around."),
    ("a.md", "It turns the menu round, and turned the boot menu round again.", "It turns the menu around, and turned the boot menu around again."),
    ("a.md", "On 10 December 2026 and on 8 May, one per cent. (dated 20 Dec)", "On December 10, 2026, and on May 8, one percent. (dated Dec 20)"),
    ("a.md", "On December 10, 2026 the build ran; on December 10, 2026 08:00 UTC.", "On December 10, 2026, the build ran; on December 10, 2026 08:00 UTC."),
    ("a.md", "On December 10, 2026 at 8:00 AM it ran, and on December 10, 2026 at home.", "On December 10, 2026 at 8:00 AM it ran, and on December 10, 2026, at home."),
    ("a.md", "# The licence\nSee [the licence](#the-licence).", "# The license\nSee [the license](#the-license)."),
    ("a.md", "```\ntext\n```python\ncolour\n```\nThe colour after it.", "```\ntext\n```python\ncolour\n```\nThe color after it."),
    ("a.py", "x = 1  # the colour\nsay('It was cancelled.')\n", "x = 1  # the color\nsay('It was canceled.')\n"),
    ("a.py", '"""A docstring about colour."""\ncolour = 1\n', '"""A docstring about color."""\ncolour = 1\n'),
    ("a.py", 'say(f"{n} times:\\nAfterwards it stops")\n', 'say(f"{n} times:\\nAfterward it stops")\n'),
    ("a.sh", "# the programme\necho 'it was recognised'\n", "# the program\necho 'it was recognized'\n"),
    ("a.sh", 'echo "${r:-no judgement}"\n', 'echo "${r:-no judgment}"\n'),
    ("a.c", "// the colour\nint x; /* the grey */\n", "// the color\nint x; /* the gray */\n"),
    ("a.yml", "# the colour\ndescription: >\n  The behaviour of it.\n", "# the color\ndescription: >\n  The behavior of it.\n"),
])
def test_it_writes_the_american_way(name, before, after):
    assert american.converted(before, name) == after, american.report(before, name)


@pytest.mark.parametrize("name,text", [
    ("a.md", "A promise to exercise the otherwise precise analyses of the disc in the armory, with glamour and burnt orange."),
    ("a.md", "Spectre, MITRE, spectre_v2=on and the Aeon gauge."),                       # names, not spellings
    ("a.md", "Run `ujust colour --grey` and\n\n```\nthe colour of another program\n```\n"),
    ("a.md", "Text.\n\n    colour = normalise(x)\n\nA `git log\ncolour` span and <span class=\"grey\">x</span>."),
    ("a.md", "See https://example.org/a,grey;colour and lab/behaviour.py, or behaviour.md, --colour, centre.example and labour@example.org."),
    ("a.md", "[x](docs/colour) [y](colour) ![p](img/grey)\n\n[r]: colour/grey\n"),
    ("a.md", "The case a-licence-that-is-cancelled and the key other-pcrs-labelled-as-the-bound-ones."),
    ("a.md", "Behaviour Interactive made Lustre."),
    ("a.py", "colour = grey.labelled(cancelled)\n"),                                       # identifiers
    ("a.py", 'x = {"licence": "cancelled"}\nwhy == "colour"\ns = "%(colour)s {x.colour} {0[grey]}"\n'),     # keys and values
    ("a.py", 'import re\nre.compile(r"cancelling all the work")\nrf"cancelled {n} times"\nf"cancelled{n}"\n'),    # patterns and keys in f-strings
    ("a.py", "x = 1\n\x0c\ncolour = 1\nprint(colour)\nbehaviour = colour + 1\n"),        # a form feed is no end of a line
    ("a.py", "colour = 1\nprint colour\nx = (\n"),                                         # not a program Python can read: nothing is changed
    ("a.sh", "cancelled)  exit 1 ;;\ncolour=1; echo $colour ${grey}\n"),
    ("a.sh", 'normalise() { :; }\nnormalise "$1"\nlocal colour\nfor colour in a b; do echo "$colour"; done\n'),
    ("a.yml", "if: ${{ !cancelled() && needs.build.result == 'cancelled' }}\n"),
    ("src/tgos/graphics.py", 'x = "i915: Failed to initialise HW following reset"\n'),     # the kernel writes it so
    ("a.py", 'out = "root root 5 Dec 1 00:00 x and 5 Dec 1 2025 y"\n'),                       # a size before a date, as `ls -l` prints them
    ("a.md", "Text for ever-changing things and for ever larger ones."),
    ("a.md", "Version 0.1.10 May warns. See E-31 March on. Thu, 23 Apr 2026. Tue 31 Mar 2026."),   # no date, or one that a program printed
])
def test_it_leaves_names_and_the_words_of_others(name, text):
    assert american.converted(text, name) == text, american.report(text, name)


@pytest.mark.parametrize("name,text,found", [
    ("a.md", "3 to 5 May 2026 and (5-7 October)", ["5 May 2026", "7 October"]),             # a range has no form a list can write
    ("a.md", "1st May 2026 and the 24th of December, or 24\nDecember 2026", ["1st May 2026", "24th of December", "24\\nDecember 2026"]),
    ("a.md", "The end of Windows 10 October 2025.", ["10 October 2025"]),                    # a product's number, not a day
    ("a.md", "Up to 3 May fail, and we have got them.", ["3 May", "have got"]),              # "May" the verb; "have got" for "have"
    ("a.md", "It is not there any more (KI-1). Nothing starts any\nmore.", ["any more", "any\\nmore"]),
    ("a.py", 'P = ("relabelled",)\nsay("it was relabelled here")\n', ["relabelled"]),     # the sentence may be what P is looked for in
    ("a.sh", 'grep -q "afterwards" log || echo "it was said afterwards"\n', ["afterwards"]),
    ("a.sh", "local colour\n", ["colour"]),
    ("a.py", "colour = 1\nsay('a colour of ' + str(colour))\n", ["colour"]),                 # half a name changed would break the program
    ("a.py", 'colour, x = 1, 2\ns = """\nfor colour in rows:\n"""\n', ["colour"]),           # a script inside a string
])
def test_what_it_cannot_judge_it_leaves_for_a_person(name, text, found):
    """`files` lists it, `write` does not touch it."""
    assert american.converted(text, name) == text
    lines = american.report(text, name)
    assert lines and all("(by hand)" in line for line in lines)
    assert all(any(repr(word)[1:-1].replace("\\\\", "\\") in line for line in lines) for word in found), lines


def test_a_program_that_cannot_be_read_is_told():
    assert "not read" in american.report("colour = (\n", "a.py")[0]


# A French "connexion" or "utilisation" is not British English. What is in another language keeps its words; the English entry does not.
WORD_LIST = ('.pragma library\nconst WORDS = {\n    en: ["The colour of the connexion."],\n    cs: ["Barva"],\n    de: ["Programme"],\n'
             '    es: ["Color"],\n    fr: ["Connexion impossible", "Utilisation"],\n    pt_BR: ["x"],\n};\n'
             'const NAMES = { fr: { "Only this screen": "Utiliser cet écran" } };\n')


@pytest.mark.parametrize("name,before,after", [
    ("words.js", WORD_LIST, WORD_LIST.replace("The colour of the connexion.", "The color of the connection.")),
    ("a.py", '{"cs": "x", "da": "y", "de": "Programme", "es": "z", "fr": "Utilisation du disque"}  # the colour\n',
             '{"cs": "x", "da": "y", "de": "Programme", "es": "z", "fr": "Utilisation du disque"}  # the color\n'),
    ("a.desktop", "Name[fr]=Utilisation du disque\nName[de]=Programme\n# the colour\n", "Name[fr]=Utilisation du disque\nName[de]=Programme\n# the color\n"),
    ("metadata.json", '{\n  "Description[fr]": "Utilisation du disque, connexion",\n  "Description": "The colour"\n}\n',
                      '{\n  "Description[fr]": "Utilisation du disque, connexion",\n  "Description": "The color"\n}\n'),
    ("a.yaml", 'de: the key of one entry\n# the colour\n', 'de: the key of one entry\n# the color\n'),
    ("a.py", 'x = {"it": "the word it"}  # the colour\n', 'x = {"it": "the word it"}  # the color\n'),
])
def test_other_languages_keep_their_words(tmp_path, name, before, after):
    (tmp_path / name).write_text(before, encoding="utf-8")
    american.write(tmp_path)
    assert (tmp_path / name).read_text(encoding="utf-8") == after


def test_write_follows_a_heading_in_the_links_of_other_files(tmp_path):
    (tmp_path / "docs").mkdir()
    (tmp_path / "docs" / "a.md").write_text("## Behaviour\n\n## Behaviour\n")
    (tmp_path / "b.md").write_text("[one](docs/a.md#behaviour) and [two](docs/a.md#behaviour-1) and [other](c.md#behaviour)\n")
    (tmp_path / "c.md").write_text("<a id=\"behaviour\"></a>\n")
    american.write(tmp_path)
    assert (tmp_path / "docs" / "a.md").read_text() == "## Behavior\n\n## Behavior\n"
    assert (tmp_path / "b.md").read_text() == "[one](docs/a.md#behavior) and [two](docs/a.md#behavior-1) and [other](c.md#behaviour)\n"


def test_write_names_the_quoted_words_that_stayed(tmp_path):
    (tmp_path / "a.py").write_text('say("it was relabelled here")\n')
    (tmp_path / "b.py").write_text('assert "relabelled" in out\n')
    said = american.write(tmp_path)
    assert (tmp_path / "a.py").read_text() == 'say("it was relabeled here")\n'
    assert len(said) == 1 and said[0].startswith("b.py:1: 'relabelled' stays")


def test_records_are_not_touched(tmp_path):
    for name in ("evidence/x/log.txt", "tests/fixtures/x.md", "evidence/handoff/review.md", "image/files/usr/lib/dracut/x.sh", "docs/project-brief.md", "x.md"):
        (tmp_path / name).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / name).write_text("# the colour\n")
    assert american.files(tmp_path) == ["x.md"]


def test_every_quotation_kept_in_a_file_is_still_in_it():
    """An entry whose text has gone would let the same words be respelled somewhere else in the file unnoticed."""
    gone = [(where, phrase) for where, phrase in american.KEEP if where and phrase not in (REPO / where).read_text(encoding="utf-8")]
    assert not gone


def test_no_word_is_given_as_another_british_one():
    assert not [(british, to) for british, to in american.WORDS.items() if to in american.WORDS or to == british]


def test_the_check_reads_a_text_from_standard_input(capsys, monkeypatch):
    monkeypatch.setattr(american.sys, "stdin", types.SimpleNamespace(buffer=io.BytesIO(b"a pull request about colour\n")))
    assert american.main(["american.py", "text"]) == 1
    assert "'colour' -> 'color'" in capsys.readouterr().out
