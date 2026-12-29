"""British spelling, a few British phrases and day-first dates in the repository's text, and their American forms (CONTRIBUTING.md, "Writing style").

usage: python3 -I tools/american.py files ROOT     print each place in the files that git tracks; exit 1 when there is one
       python3 -I tools/american.py write ROOT     change them where the text is prose, then print what is left for a person
       python3 -I tools/american.py text  < TEXT   check a text, for example the text of a pull request

Only the words and phrases in the lists below change, never a word that only looks alike (promise, exercise, spectre). Names stay as they are:
identifiers, file names, paths, options, URLs, keys and values that are one word in quotes, code and link targets in Markdown, and the proper names
and quotations in KEEP. Records stay as they are (STAY). In a program or a settings file, `write` changes comments and sentences only; a word
anywhere else is printed "(by hand)", for a person who knows what else depends on it. What no list can judge (tick a box, any more, brackets for
parentheses, "analyses" as a verb) is for a reviewer.
"""
import bisect
import collections
import importlib.util
import io
import os
import pathlib
import re
import subprocess
import sys
import tokenize

# Files that stay as they are: raw and signed records, data taken from others, reviews that say they are quoted as written, the start files that are
# measured, the brief that is never edited, and this tool with its test.
STAY = re.compile(r"^(?:evidence/(?!.*\.md$)|evidence/.*/security-report\.md$"
                  r"|evidence/(?:handoff|outreach|fixes/(?:everyday-sound|gameperf-harness|linkcheck|updates-status|restart-tests))/"
                  r"(?:review|review-e179|review-e220|claim-check-2026-12-15)\.md$|evidence/fixes/real-pc/status/REPORT\.md$"
                  # reviews and first-hand reports that say of themselves that they are kept as written
                  r"|evidence/fixes/real-pc/(?:BRIEF-0\.1\.8|REVIEW-2026-12-15|final-review-2/[AB]|(?:base|installer|menu|status)/prover/PROVER|(?:base|kernel|menu)/REPORT)\.md$"
                  r"|evidence/fixes/(?:boot-counting|take-back-date|unfinalized-trigger|update-notice|bootc-shutdown|anaconda-flags|review-2-followups|everyday-on-the-base)/review\.md$"
                  r"|evidence/fixes/initrd-crash-reboot/review/REPORT\.md$|evidence/secureboot-certs/review/REPORT\.md$|evidence/games-refresh-2026-12-22/review-REPORT\.md$"
                  r"|evidence/first-hand-reports/fortnite-2026-12-15\.md$"
                  r"|tests/fixtures/|tests/vectors/|data/reference/.*\.json$|data/wellknown-keys/.*\.(?:pem|der)$"
                  r"|docs/project-brief\.md$|docs/upstream/patches/.*\.(?:txt|patch|diff)$|(?:.*/)?LICENSE(?:\.[^/]+)?$|image/files/usr/lib/dracut/|image/installer/bib-defs/(?!README\.md$)"
                  r"|tools/american\.py$|tests/test_american_english\.py$)|\.(?:log|patch|diff)$")

# Proper names, and words quoted from somebody else or read on a screen: they keep their spelling. ("" for every file, else the file they stand in.)
KEEP = [("", "Behaviour Interactive"),                                   # a game's publisher
        ("", "Grey Area"),                                               # the name of CVE-2018-6622
        ("", "Armoury Crate"),                                           # an ASUS program
        ("", "Lustre"), ("", "Calibre"),                                 # a file system and an e-book program
        ("", "Wireless Adaptor"),                                        # Sony's name for its USB receiver
        ("", "Can't synchronise"),                                       # chrony's own message
        ('research/R1-eac-linux-v2.md', 'NixOS "specialisation"'),        # NixOS calls it so
        ("data/games/games.yaml", "without unauthorised software"),      # quoted from a publisher's page
        ("docs/game-compatibility-matrix.md", "without unauthorised software"),
        ("data/games/games.yaml", "from 25th of November 2025 onwards"),
        ("docs/game-compatibility-matrix.md", "from 25th of November 2025 onwards"),
        ("evidence/games-refresh-2026-12-15/README.md", "from 25th of November 2025 onwards"),
        ("evidence/kernel-layer/survey.md", "a new path towards merging VBS support"),     # the title of a talk's page
        ("evidence/M5/0.1.6/by-hand-public/README.md", "25 November 2026"),               # read on the screen, as the pictures show
        ("evidence/M5/0.1.6/by-hand/README.md", "25 November, 2026"),
        ("", "Failed to initialise HW"),                                  # the kernel's i915 driver says it so, and graphics.py looks for it
        ("", "cancelling all in-flight rendering"),                       # the same
        ("", "Not synchronised"),                                         # chrony's state, which the installer's tests stand in for
        ("image/installer/clock.ks", '"not synchronised"'),
        ("bench/tests/test_ki82_gentle_run.py", "amdgpu unsignalled"),    # amdgpu's own list of fences
        ("bench/tests/test_ki82_gentle_run.py", "read fence:13:7   signalled"),
        ("bench/tests/test_ki82_gentle_run.py", "still ran afterwards with the same process id"),   # printed by evidence/…/gemwatch.py, a record
        ("lab/image-helper-test.sh", "kargsheld cancelled nodaemon"),     # the name of a case of lab/helper-harness.sh
        ("lab/image-helper-test.sh", "[cancelled]="),
        ("evidence/fixes/updates/review-0.1.6.md", "scenario cancelled"),
        ("bench/gameperf.py", "logs analysed after the fact"),                                  # stored in group.json and compared
        ("", "Operation was cancelled"),                                                        # GLib's message, as ostree and rpm-ostree print it
        ("docs/decisions.md", '"one round trip after enrolment"'),
        ("DEVELOPMENT.md", "From January 22, 2027 on,"),                                        # what the page said, quoted                             # a record quoting its own earlier words
        # What a program printed, quoted in a record or looked for by a test of a program that is itself a record.
        ("bench/tests/test_ki82_gentle_run.py", "DO NOT RUN ANY MORE WITH THE SAME PROCESS ID"),      # evidence/…/gemwatch.py
        ("bench/tests/test_ki82_trace_analyze.py", "no file has them any more."),                    # evidence/…/analyze.py
        ("evidence/fixes/restart-tests/rehearsal-2026-12-15/README.md", "no changed start any more"),
        ("evidence/fixes/keep-version/vm/README.md", "is not needed any more: it leaves this PC"),
        ("evidence/edge-case-rounds/round-8-memory-graphics-sleep.md", "has no limit any more"),
        ("evidence/edge-case-rounds/round-11-games-and-devices.md", "Nobody gets a name from the router any more"),
        ("evidence/the-look/apps/README.md", "nothing opens by itself any more"),
        ("evidence/edge-case-rounds/round-8-memory-graphics-sleep.md", "'a power cut then loses the update'"),
        ("evidence/edge-case-rounds/round-10-dashboard-notices-accounts.md", '"Dialog cancelled"'),                                                     # polkit's message
        ("evidence/edge-case-rounds/round-11-games-and-devices.md", "for honour"),                                                             # what was typed, to try the British spelling
        ("evidence/edge-case-rounds/round-11-games-and-devices.md", "recognised by its name"),                                                 # what the command printed then
        # Names in code.
        ("packaging/look/build/frame/frame.cpp", "inwards"),
        ("packaging/look/files/usr/share/plasma/plasmoids/org.kde.plasma.kickoff/contents/ui/Menu.qml", "afterwards"),
        ("packaging/look/files/usr/share/plasma/plasmoids/org.kde.plasma.volume/contents/ui/Panel.qml", "afterwards")]


def _words() -> dict[str, str]:
    """{British: American}, lower case. Each word is listed with its forms: a rule by ending would also change words that are American."""
    out: dict[str, str] = {}

    def add(prefixes: str, stems: str, british: str, american: str, endings: str):
        for p in [""] + prefixes.split():
            for s in stems.split():
                for e in [""] + endings.split():
                    out.setdefault(p + s + british + e, p + s + american + e)

    add("un dis mis re de in over multi mal", "arm behavi col endeav fav flav harb hon hum lab neighb od parl rum sav splend tum val vap vig rig cand clam ferv ranc demean savi",
        "our", "or", "s ed ing er ers ite ites itism able ably al ally ful fully less hood hoods ly y ist ists ism blind")
    ise = ("organ recogn normal initial author synchron custom minim maxim optim summar serial standard special random local final stabil scrutin virtual "
           "daemon parameter harmon general emphas priorit categor central capital visual util modern computer memor legal penal critic apolog synthes real "
           "mobil monopol neutral sanit formal personal incentiv weapon item sensit digit magnet polar econom jeopard hypothes sympath pressur container token "
           "vector anonym pseudonym canonical internal marginal material national natural privat public rational regular social subsid civil commercial "
           "familiar ideal individual industrial immun mechan mineral polit symbol victim vocal italic colon cauter external equal theor vandal brutal steril "
           "parenthes parallel linear segment global character plural revolution monet institutional contextual conceptual operational actual moral patron agon "
           "homogen hypnot oxid ion crystall antagon galvan human traumat amort dramat epitom energ eulog extempor fertil fratern hospital immortal legitim liberal "
           "memorial mesmer militar miniatur ostrac plagiar popular revital romantic satir stigmat trivial tyrann verbal western winter fantas glamor terror "
           "raster quant discret factor binar vapor modular parametr alphabet compartmental departmental metabol pulver pasteur urban atom international tabular "
           "singular bapt catech system systemat schemat democrat bureaucrat memo colour")
    for ending in "ise ises ised ising iser isers isation isations isable isably isability isational isationally".split():
        add("un re de dis in non mis pre over under auto multi para im", ise, ending, "iz" + ending[2:], "")
    for british in [k for k in out if k.startswith(tuple(p + "colouriz" for p in ("", "un", "re", "de", "dis", "in", "non", "mis", "pre", "over", "under",
                                                                                "auto", "multi", "para", "im")))]:
        del out[british]
    for british, american in list(out.items()):
        if "colouris" in british:
            out[british] = american.replace("colour", "color")
    for ending in "yse ysed ysing yser ysers".split():                  # not "analyses": it is the plural of "analysis" too
        add("un re over", "anal paral catal", ending, "yz" + ending[2:], "")
    add("kilo centi milli micro nano deci", "met lit", "re", "er", "s")
    add("epi re de", "cent", "re", "er", "s")
    add("", "theat fib calib somb meag sab lust", "re", "er", "s")
    add("", "licen", "ce", "se", "s")
    add("", "defen offen preten", "ce", "se", "s")
    add("un re de mis dis out multi", "label model cancel travel signal marshal level fuel dial equal quarrel panel tunnel funnel total initial channel chisel counsel "
        "enamel grovel jewel libel pedal pencil peril ravel revel rival shovel shrivel snivel spiral stencil swivel towel trowel yodel parcel barrel carol devil "
        "gambol gravel imperil nickel pommel hovel cruel duel kennel", "l", "", "")
    for base in [k for k, v in out.items() if k.endswith("l") and v == k[:-1]]:
        del out[base]
        for ending in ("ed", "ing", "ings", "er", "ers"):
            out.setdefault(base + ending, base[:-1] + ending)
    pairs = ("centred centered, centring centering, manoeuvre maneuver, manoeuvres maneuvers, manoeuvred maneuvered, manoeuvring maneuvering, fibred fibered, "
             "catalogue catalog, catalogues catalogs, catalogued cataloged, cataloguing cataloging, analogue analog, analogues analogs, "
             "enrol enroll, enrols enrolls, enrolment enrollment, enrolments enrollments, fulfil fulfill, fulfils fulfills, fulfilment fulfillment, "
             "instalment installment, instalments installments, instil instill, distil distill, appal appall, enthral enthrall, skilful skillful, "
             "skilfully skillfully, wilful willful, wilfully willfully, judgement judgment, judgements judgments, acknowledgement acknowledgment, "
             "acknowledgements acknowledgments, abridgement abridgment, ageing aging, artefact artifact, artefacts artifacts, sceptic skeptic, "
             "sceptics skeptics, sceptical skeptical, sceptically skeptically, scepticism skepticism, grey gray, greys grays, greyed grayed, "
             "greying graying, greyish grayish, greyscale grayscale, whilst while, amongst among, amidst amid, towards toward, afterwards afterward, "
             "onwards onward, upwards upward, downwards downward, inwards inward, outwards outward, backwards backward, sidewards sideward, learnt learned, "
             "misspelt misspelled, spelt spelled, dreamt dreamed, maths math, programme program, programmes programs, practise practice, "
             "practised practiced, practises practices, practising practicing, enquire inquire, enquiry inquiry, enquiries inquiries, aluminium aluminum, "
             "cheque check, cheques checks, tyre tire, tyres tires, kerb curb, storeys stories, cosy cozy, sizeable sizable, speciality specialty, "
             "specialities specialties, anticlockwise counterclockwise, mould mold, moulds molds, moulded molded, draught draft, draughts drafts, "
             "plough plow, pyjamas pajamas, jewellery jewelry, jeweller jeweler, gaol jail, routeing routing, focussed focused, focusses focuses, "
             "focussing focusing, biassed biased, connexion connection, aeroplane airplane, sulphur sulfur, moustache mustache, tranquillity tranquility, "
             "woollen woolen, marvellous marvelous, counsellor counselor, yoghurt yogurt, colouration coloration, discolouration discoloration, "
             "colourway colorway, colourways colorways, defenceless defenseless, licenced licensed, licencing licensing, adaptor adapter, "
             "adaptors adapters, datacentre datacenter, datacentres datacenters, sublicence sublicense, sublicences sublicenses, orientated oriented")
    for pair in pairs.split(", "):
        british, american = pair.split()
        out[british] = american
    return out


WORDS = _words()
MONTHS = "January|February|March|April|May|June|July|August|September|October|November|December"
SHORT_MONTHS = r"(?:Jan|Feb|Mar|Apr|Jun|Jul|Aug|Sept|Sep|Oct|Nov|Dec)"

GAP = r"(?:[ \t]+|[ \t]*\r?\n[ \t>#*]*)"                                   # between two words of a phrase, also over a line's end

# (pattern, the American form, whether `write` may change it: a phrase that can also be American, or that runs over a line's end, is left for a person)
PHRASES = [(re.compile(rx), to, safe) for rx, to, safe in (
    (r"\b([Pp]er) (cent)\b", r"\1\2", True),
    (rf"\b([Ff])or{GAP}ever\b(?!-| more\b| \w+er\b)", r"\1orever", True),
    (r"\b([Ii])n future(?=,)", r"\1n the future", False),
    (rf"\b[Mm]ains{GAP}power\b", "AC power", True),
    (r"\b([Ss])traight away\b", lambda m: ("Right" if m[1] == "S" else "right") + " away", True),
    (r"\b([Aa])t (the )?weekend(s?)\b", lambda m: f"{'On' if m[1] == 'A' else 'on'} {m[2] or ''}weekend{m[3]}", True),
    (rf"\b([Pp])ower{GAP}cut(s?)\b(?![- ](?:out|off|to|by|short)\b)", lambda m: m[1] + "ower loss" + ("es" if m[2] else ""), True),
    (r"\b([Dd])efence-in-depth\b", r"\1efense-in-depth", True),
    (r"\b(([Tt]urn(?:s|ed|ing)?|[Ww]ay)) round\b(?![- ](?:\d|of\b|trip))", r"\1 around", True),
    (rf"\b([Tt]urn(?:s|ed|ing)?(?:{GAP}(?:the|its|it|them|this|that|boot|menu))+{GAP})round\b(?![- ](?:\d|of\b|trip))", r"\1around", True),
    (rf"\b([Hh]as|[Hh]ave|[Hh]ad|[Hh]aving){GAP}got\b(?! to\b)", r"\1 gotten", False),        # "have got" for "have" wants another word
    (rf"\b([Aa])ny{GAP}more\b(?=[ \t]*(?:[.,;:!()\[\]{{}}\"'”’|`—]|$|\r?\n)|{GAP}(?:either|and|or|but|on|in|at|for|to|with|by|when|since|after|so|then|except|because|until|unless|anyway)\b)",
     r"\1nymore", False),
    (rf"\b((?:{MONTHS}) (?:3[01]|[12][0-9]|[1-9]), (?:19|20)\d\d)\b(?= (?!UTC\b|GMT\b|CST\b|CDT\b|at [0-9{{])[A-Za-z])", r"\1,", True),
)]

LETTERS = re.compile(r"[A-Za-z]+")
CHUNK = re.compile(r"[A-Za-z0-9_\-./\\#$@:=%~?&+*]*")
FILE_NAME = re.compile(r"\.(?:py|sh|md|txt|json|jsonl|yaml|yml|toml|conf|service|timer|socket|rules|policy|desktop|xml|html|svg|png|jpg|c|h|rs|js|qml|ks|just|tsv|csv|"
                       r"pem|der|cer|iso|img|efi|ko|log|list|patch|diff|ps1|bat|cfg|ini|env)\b", re.I)
DATE = re.compile(rf"(?<![\w./:])(3[01]|[12][0-9]|[1-9])(st|nd|rd|th)?( of)?(\s+)({MONTHS}|{SHORT_MONTHS}\b\.?)(?![\w\-])(?![ \t]+\d{{1,2}}[ \t]+(?:\d\d:\d\d|(?:19|20)\d\d)\b)(?:,?\s((?:19|20)\d\d)\b)?")
# A day that is one of several ("3 to 5 May", "3 and 4 May", "5-7 October") has no form that a list can write: a person does.
RANGE = re.compile(r"\d(?:st|nd|rd|th)?\s*(?:to|and|or|until|–|—|-|/|&)\s*$")
WEEKDAY = re.compile(r"\b(?:Mon|Tue|Wed|Thu|Fri|Sat|Sun),? $")                        # "Thu, 23 Apr 2026" is what a program printed
AFTER_MAY = re.compile(r"(?=$|[,.;:)\]|]|\s*\n|\s+(?:and|or|to|at|on|in|by|with|when|after|before|from|was|is|we|it|the)\b|\s+\d{1,2}:\d\d)")
ANYWHERE = re.compile(r"(?s)\{[^{}\s]*\}|%\([^)\s]*\)|\$\{?[A-Za-z_]\w*|[A-Za-z][A-Za-z0-9+.\-]*://[^\s<>\"'`]+|[\w.+\-]+@[\w\-]+(?:\.[\w\-]+)+")
TAG = re.compile(r"<(?:/?[A-Za-z][^<>\n]*|![A-Z][^<>]*)>")
STRING = re.compile(r'"(?:\\.|[^"\\\n])*"|\'[^\'\n]*\'')
PRODUCT = re.compile(r"\b(?:Windows|Ubuntu|Android|Fedora|Debian|macOS) $")               # "Windows 10 October 2025": the 10 is no day
QUOTED = re.compile(r"""(["'])([A-Za-z]+(?:-[A-Za-z]+)*)\1""")                  # one word in quotes: a key, a value, a pattern
RAW = re.compile(r"""\b(?:[bBfF]?[rR]|[rR][bBfF])(["'])((?:\\.|(?!\1)[^\\\n])*)\1""")   # a raw string of Python: a pattern


_LINKCHECK: list = []


class Unread(ValueError):
    """A program that Python's own reader cannot read: it is not changed, because its names cannot be told from its sentences."""


def _case(like: str, word: str) -> str | None:
    if like == like.lower():
        return word
    if like == like.capitalize():
        return word.capitalize()
    return word.upper() if like == like.upper() else None


def _kind(name: str, text: str) -> str:
    first, low = text.split("\n", 1)[0], name.lower()
    if not name or low.endswith(".md"):
        return "markdown"
    if low.endswith(".py") or first.startswith("#!") and "python" in first.lower():
        return "python"
    if low.endswith((".c", ".h", ".rs", ".go", ".js", ".css", ".qml")):
        return "c"
    if low.endswith((".html", ".xml", ".svg", ".policy")):
        return "markup"
    if low.endswith((".json", ".jsonl")):
        return "json"
    if low.endswith(".txt") or low.rsplit("/", 1)[-1] in ("notice", "readme", "authors"):
        return "plain"
    return "settings"                                                       # shell, YAML, units, kickstarts and every other file with "#" comments


def _lines(text: str) -> list[tuple[int, str]]:
    """[(where it starts, the line with its end)], split at "\\n" only, as Python's reader and Markdown do."""
    out, at = [], 0
    for line in io.StringIO(text, newline="\n"):
        out.append((at, line))
        at += len(line)
    return out


def _markdown_code(text: str) -> tuple[list[tuple[int, int]], list[tuple[int, int]]]:
    """(the fenced and indented blocks, the inline code, which may run over a line's end but not over a block's)."""
    blocks, inline, fence, start = [], [], "", 0
    block: list[tuple[int, int]] = []                                      # the lines of the paragraph, list item or row being read
    blank, listed, indented = True, False, False

    def flush():
        if block:
            a, b = block[0][0], block[-1][1]
            inline.extend((a + m.start(), a + m.end()) for m in re.finditer(r"(?s)(?<![`\\])(`+)(?!`)(.+?)(?<!`)\1(?!`)", text[a:b]))
            block.clear()

    for at, line in _lines(text):
        end, bare = at + len(line), line.strip()
        if fence:
            if re.match(rf"\s*(?:>\s*)*{re.escape(fence[0])}{{{len(fence)},}}\s*$", line):
                blocks.append((start, end))
                fence = ""
            continue
        if mark := re.match(r"\s*(?:>\s*)*(```+(?=[^`]*$)|~~~+)", line.rstrip("\r\n")):
            flush()
            fence, start, blank = mark[1], at, False
            continue
        if bare and re.match(r" {4}|\t", line) and (blank or indented) and not listed:
            blocks.append((at, end))
            blank, indented = False, True
            continue
        indented = False
        if not bare:
            flush()
            blank = True
            continue
        item = re.match(r"\s*(?:[-*+]|\d+[.)])\s", line)
        if item:
            listed = True
        elif blank and not line.startswith((" ", "\t")):
            listed = False
        if item or bare.startswith(("|", "#")):
            flush()
        block.append((at, end))
        if bare.startswith(("|", "#")):
            flush()
        blank = False
    flush()
    if fence:
        blocks.append((start, len(text)))
    return blocks, inline


def _read_python(text: str) -> tuple[list[tuple[int, int]], list[tuple[int, int]], set[str]]:
    """(the spans of identifiers, of strings without a space (keys, values, paths) and of raw strings (patterns, which are matched against what other
    programs write); the spans of the comments; the words that identifiers are made of). Comments and sentences are left to be read."""
    starts = [a for a, _ in _lines(text)] or [0]
    starts.append(len(text))

    def at(place: tuple[int, int]) -> int:
        return starts[min(place[0], len(starts)) - 1] + place[1]

    spans, comments, words, opened = [], [], set(), []
    fresh = True                                                             # at the start of a statement, where a string is a docstring
    begins = {getattr(tokenize, n) for n in ("FSTRING_START", "TSTRING_START") if hasattr(tokenize, n)}
    ends = {getattr(tokenize, n) for n in ("FSTRING_END", "TSTRING_END") if hasattr(tokenize, n)}
    try:
        for t in tokenize.generate_tokens(io.StringIO(text, newline="\n").readline):
            if t.type in begins:
                opened.append(at(t.start))
            elif t.type in ends:                                            # Python 3.12 reads an f-string in pieces: judge it as a whole
                a, b = opened.pop(), at(t.end)
                if not re.search(r"\s", text[a:b]) or re.match(r"[A-Za-z]*[rR]", text[a:b]):
                    spans.append((a, b))
            elif t.type == tokenize.NAME or t.type == tokenize.STRING and (not re.search(r"\s", t.string) or re.match(r"[bBuUfF]*[rR]", t.string)):
                spans.append((at(t.start), at(t.end)))
                if t.type == tokenize.NAME:
                    words.update(t.string.lower().split("_"))
            elif t.type == tokenize.COMMENT:
                comments.append((at(t.start), at(t.end)))
            if fresh and t.type == tokenize.STRING:                          # a docstring is a sentence, as a comment is
                comments.append((at(t.start), at(t.end)))
            if t.type not in (tokenize.NL, tokenize.COMMENT):
                fresh = t.type in (tokenize.NEWLINE, tokenize.INDENT, tokenize.DEDENT)
    except (tokenize.TokenError, SyntaxError) as e:
        raise Unread(str(e)) from e
    return spans, comments, words


def _prose(text: str, name: str, kind: str) -> list[tuple[int, int]] | None:
    """Where `write` may change a word of a program or a settings file: its comments and its sentences. None: everywhere."""
    if kind in ("markdown", "python", "plain", "markup"):
        return None
    spans = [m.span() for m in STRING.finditer(text) if re.search(r"\s", m[0])]
    if kind == "c":
        spans += [m.span() for m in re.finditer(r"(?s)//[^\n]*|/\*.*?\*/", text)]
    if kind != "settings":
        return spans
    spans += [m.span() for m in re.finditer(r"(?m)(?:^|(?<=[ \t;]))#[^\n]*", text)]
    spans += [m.span(2) for m in re.finditer(r"(?ms)^[^\n]*\bcat\b[^\n]*<<-?[ \t]*[\"']?([A-Za-z_]\w*)[^\n]*\n(.*?)^[ \t]*\1[ \t]*$", text)]
    spans += [m.span(1) for m in re.finditer(r"(?m)^(?:Description|Comment|Name|GenericName|Keywords)(?:\[\w+\])?=(.*)$", text)]
    if name.endswith((".yaml", ".yml")):
        spans += [m.span(1) for m in re.finditer(r"(?m)^[ \t]*(?:- )?(?!(?:run|script|cmd|if):)[\w.\-]+:[ \t]+(?![|>\"'&*\[{])([^#\n]*[^\s#][ \t]+[^\s#][^#\n]*)", text)]
        inside = -1                                                          # the indentation of the key whose block of text is being read
        for at, line in _lines(text):
            depth = len(line) - len(line.lstrip(" "))
            if inside >= 0 and (not line.strip() or depth > inside):
                spans.append((at, at + len(line)))
                continue
            key = re.match(r"[ \t]*(?:- )?([\w.\-]+):[ \t]*[|>][+-]?\d?[ \t]*$", line.rstrip("\r\n"))
            inside = depth if key and key[1] not in ("run", "script") else -1
    return spans


def _merged(spans: list[tuple[int, int]]) -> list[tuple[int, int]]:
    out: list[tuple[int, int]] = []
    for a, b in sorted(spans):
        if out and a <= out[-1][1]:
            out[-1] = (out[-1][0], max(out[-1][1], b))
        else:
            out.append((a, b))
    return out


def _meets(spans: list[tuple[int, int]], a: int, b: int) -> bool:
    i = bisect.bisect_left(spans, (b,))                                     # the spans that start before b
    return i > 0 and spans[i - 1][1] > a


def _inside(spans: list[tuple[int, int]], a: int, b: int) -> bool:
    i = bisect.bisect_right(spans, (a, len(spans) and spans[-1][1]))
    return i > 0 and spans[i - 1][0] <= a and b <= spans[i - 1][1]


def _is_a_name(text: str, a: int, b: int, kind: str) -> str:
    """"name" when the letters at [a, b) are part of a name that something else depends on, "quoted" when they are one word in quotes (a key, a
    value, a command), else ""."""
    before, after = text[a - 1:a], text[b:b + 1]
    if before and before in "'\"`" and after == before:
        return "quoted"
    if before.isdigit() or after.isdigit() or before == "_" or after == "_":
        return "name"
    left = a
    while left and CHUNK.fullmatch(text[left - 1]):
        left -= 1
    chunk = text[left:CHUNK.match(text, b).end()].rstrip(".:-?*")
    if "_" in chunk or chunk.startswith(("-", "#", "$", "/", "~/", "./")) or chunk.count("/") > 1 or chunk.count("-") > 1:
        return "name"
    if "=" in chunk or FILE_NAME.search(chunk) or re.match(r"[A-Za-z]:\\", chunk) or "\\\\" in chunk or re.search(r"[A-Za-z0-9]\.[a-z]", chunk):
        return "name"
    if kind != "markdown" and after == "(":                                 # a call
        return "name"
    line = text[text.rfind("\n", 0, a) + 1:a]
    return "name" if kind == "settings" and after == ")" and not line.strip() else ""     # a label of `case`


def _held(text: str, kind: str, comments: list[tuple[int, int]], kept: list[tuple[int, int]]) -> list[tuple[int, int, str]]:
    """The British words of a program or a settings file that stand alone in quotes or in a raw string. They are not changed, because something may
    compare them; and so a sentence with the same word must not be changed unseen."""
    words = [(m.start(2), m.end(2)) for m in QUOTED.finditer(text)]
    if kind == "python":
        words += [(m.start(2) + w.start(), m.start(2) + w.end()) for m in RAW.finditer(text) for w in re.finditer(r"(?<![\\A-Za-z])[A-Za-z]+", m[2])]
    return [(a, b, text[a:b]) for a, b in sorted(set(words))
            if text[a:b].lower() in WORDS and _case(text[a:b], WORDS[text[a:b].lower()]) and not _inside(comments, a, b) and not _meets(kept, a, b)]


# Texts in other languages, which have words that are spelled like British ones ("connexion", "Utilisation"). They are never changed.
# Desktop entries name the language in square brackets. Word lists of programs have it as a key; such a list has many languages, which tells
# it from a key that only happens to be two letters long.
LANGUAGES = "bg|ca|cs|da|de|el|es|et|eu|fi|fr|ga|gl|hr|hu|it|ja|ka|ko|lt|lv|nb|nl|nn|pl|pt|ro|ru|sk|sl|sr|sv|tr|uk|vi|zh"
BRACKET = rf"\[(?:{LANGUAGES})(?:_[A-Z]{{2}})?(?:\.[\w-]+)?(?:@\w+)?\]"
LOCALIZED = re.compile(rf"(?m)^[ \t]*[A-Za-z][\w-]*{BRACKET}[ \t]*=[^\n]*"                     # a desktop entry's line
                       rf'|"[A-Za-z][\w-]*{BRACKET}"[ \t]*:[ \t]*"(?:[^"\\\n]|\\.)*"')              # the same key in a JSON file's metadata
BY_LANGUAGE = re.compile(rf"(?<![\w-])([\"']?)((?:{LANGUAGES})(?:_[A-Z]{{2}})?)\1[ \t]*:\s*(?=[\"'`\[{{])")
MANY_LANGUAGES = 5


def _literal_end(text: str, i: int) -> int:
    """Where the string, list or object that begins at `i` ends."""
    depth, quote = 0, ""
    while i < len(text):
        c = text[i]
        if quote:
            if c == "\\":
                i += 1
            elif c == quote:
                quote = ""
        elif c in "\"'`":
            quote = c
        elif c in "[{":
            depth += 1
        elif c in "]}":
            depth -= 1
        i += 1
        if not quote and depth <= 0:
            break
    return i


def _translations(text: str) -> list[tuple[int, int]]:
    spans = [m.span() for m in LOCALIZED.finditer(text)]
    keys = list(BY_LANGUAGE.finditer(text))
    if len({m[2] for m in keys}) >= MANY_LANGUAGES:
        spans += [(m.end(), _literal_end(text, m.end())) for m in keys]
    return spans


def _kept(text: str, name: str) -> list[tuple[int, int]]:
    """The places that keep their words: what KEEP lists, and what is in another language."""
    spans = [m.span() for where, phrase in KEEP if not where or where == name for m in re.finditer(re.escape(phrase), text)]
    return spans + _translations(text)


def places(text: str, name: str = "") -> list[tuple[int, int, str, bool]]:
    """[(start, end, the American form, whether `write` may change it)] of what `text`, the content of the file `name`, writes the British way."""
    seen = set(LETTERS.findall(text.lower()))
    words = {w for w in seen if w in WORDS} | {w[1:] for w in seen if w[0] in "ntr" and w[1:] in WORDS}     # "\nAfterwards" in a string
    dates = list(DATE.finditer(text))
    phrases = [(m, to, safe) for pattern, to, safe in PHRASES for m in pattern.finditer(text)]
    if not (words or dates or phrases):
        return []                                                           # nothing to judge: the file is not taken apart
    kind = _kind(name, text)
    stay = [m.span() for m in ANYWHERE.finditer(text)]
    if kind == "markdown":
        blocks, inline = _markdown_code(text)
        stay += blocks + inline + [m.span() for m in TAG.finditer(text)]
        stay += [m.span(1) for m in re.finditer(r"\]\(\s*<?([^)\s>]*)", text)]
        stay += [m.span(1) for m in re.finditer(r"(?m)^\s*\[[^\]]+\]:\s*(\S+)", text)]
    elif kind == "markup":
        stay += [m.span() for m in TAG.finditer(text)]
    names: set[str] = set()                                                # British words that this program or settings file uses in names
    comments: list[tuple[int, int]] = []
    if kind == "python":
        spans, comments, names = _read_python(text)
        stay += spans
    elif kind == "settings":
        comments = [m.span() for m in re.finditer(r"(?m)(?:^|(?<=[ \t;]))#[^\n]*", text)]
    elif kind == "c":
        comments = [m.span() for m in re.finditer(r"(?s)//[^\n]*|/\*.*?\*/", text)]
    if kind in ("python", "settings", "c"):
        names |= {m[1].lower() for m in re.finditer(r"\$\{?([A-Za-z]+)", text)}
    kept = _kept(text, name)
    stay = _merged(stay + kept)
    found = []
    british = re.compile(r"(?i)(?:(?<![A-Za-z])|(?<=\\[ntr]))(?:" + "|".join(sorted(words, key=len, reverse=True)) + r")(?![A-Za-z])") if words else None
    for m in british.finditer(text) if british else ():
        a, b = m.span()
        right = _case(m[0], WORDS[m[0].lower()])
        if not right or _meets(stay, a, b):
            continue
        if what := _is_a_name(text, a, b, kind):
            if what == "name" and kind in ("python", "settings", "c"):
                names.add(m[0].lower())
            continue
        found.append((a, b, right, True))
    if names:                                                              # half a name changed would break the program
        comments = _merged(comments)
        found = [(a, b, right, _inside(comments, a, b) or text[a:b].lower() not in names) for a, b, right, _ in found]
    for m in dates:
        a, b = m.span()
        before = text[max(0, a - 16):a]
        if _meets(stay, a, b) or WEEKDAY.search(before) or before.endswith(("-", "–")) and not RANGE.search(before):
            continue
        day, ordinal, of, gap, month, year = m.groups()
        plain = not ordinal and not of and "\n" not in gap and not RANGE.search(before) and not PRODUCT.search(before)
        if month == "May" and not year and not AFTER_MAY.match(text, b):
            plain = False
        found.append((a, b, f"{month} {day}" + (f", {year}" if year else ""), plain))
    found += [(m.start(), m.end(), m.expand(to) if isinstance(to, str) else to(m), safe and "\n" not in m[0])
              for m, to, safe in phrases if not _meets(stay, *m.span())]
    if kind in ("python", "settings", "c"):
        held = _held(text, kind, _merged(comments), _merged(kept))
        meant = {text[a:b].lower() for a, b, _, _ in found if not _inside(_merged(comments), a, b)} & {w.lower() for _, _, w in held}
        if meant:                                                          # a sentence may be what the quoted word is looked for in: a person
            found = [(a, b, right, safe and (_inside(_merged(comments), a, b) or text[a:b].lower() not in meant)) for a, b, right, safe in found]
            found += [(a, b, _case(w, WORDS[w.lower()]), False) for a, b, w in held if w.lower() in meant]
    prose = _prose(text, name, kind)
    if prose is not None:
        prose = _merged(prose)
        found = [(a, b, right, safe and _inside(prose, a, b)) for a, b, right, safe in found]
    return sorted(found)


def _slug(heading: str) -> str:
    """tools/linkcheck.py's rule for the anchor of a heading."""
    if not _LINKCHECK:
        spec = importlib.util.spec_from_file_location("tgos_linkcheck", pathlib.Path(__file__).with_name("linkcheck.py"))
        _LINKCHECK.append(importlib.util.module_from_spec(spec))
        spec.loader.exec_module(_LINKCHECK[0])
    return _LINKCHECK[0].slug(heading)


def _anchors(text: str) -> list[str]:
    """The anchors of the headings of a Markdown file, in their order, as tools/linkcheck.py makes them."""
    out, seen = [], {}
    code = _merged(_markdown_code(text)[0])
    for at, line in _lines(text):
        if not _meets(code, at, at + len(line)) and (m := re.match(r"#{1,6}\s+(.*)$", line.rstrip("\r\n"))):
            a = _slug(m[1])
            n = seen.get(a, 0)
            seen[a] = n + 1
            out.append(a if n == 0 else f"{a}-{n}")
    return out


def relinked(text: str, renamed: dict[str, dict[str, str]], name: str = "") -> str:
    """`text` with each link to a renamed heading pointed at its new anchor. `renamed`: {file: {old anchor: new anchor}}."""
    def point(m: re.Match) -> str:
        path, anchor = m[1], m[2]
        target = name if not path else os.path.normpath(os.path.join(os.path.dirname(name), path) if not path.startswith("/") else path.lstrip("/"))
        return f"]({path}#{renamed.get(target, {}).get(anchor, anchor)}"

    return re.sub(r"\]\(([^)#\s]*)#([^)\s]*)", point, text)


def _apply(text: str, found: list[tuple[int, int, str, bool]]) -> str:
    out, at = [], 0
    for a, b, right, writable in found:
        if writable and a >= at:
            out += [text[at:a], right]
            at = b
    return "".join(out) + text[at:]


def _respelled(text: str, name: str) -> str:
    try:
        new = _apply(text, places(text, name))
        return _apply(new, places(new, name))                              # a date that has just been turned gets its comma
    except Unread:
        return text


def converted(text: str, name: str = "") -> str:
    """One file's text written the American way, with its links to its own headings."""
    new = _respelled(text, name)
    if _kind(name, text) != "markdown":
        return new
    return relinked(new, {name: dict(zip(_anchors(text), _anchors(new)))}, name)


def read(path: pathlib.Path) -> str | None:
    """The content of a text file; None for a link, a binary file or one that is not UTF-8."""
    if path.is_symlink() or not path.is_file():
        return None
    data = path.read_bytes()
    if b"\0" in data:
        return None
    try:
        return data.decode("utf-8")
    except UnicodeDecodeError:
        return None


def files(root: pathlib.Path) -> list[str]:
    # safe.directory: GitHub runs the tests as root in a container, where git refuses a checkout of another account. A copy without git is walked.
    git = subprocess.run(["git", "-c", "safe.directory=*", "-C", str(root), "ls-files", "-z", "--cached", "--others", "--exclude-standard"],
                         capture_output=True) if (root / ".git").exists() else None
    if git and git.returncode == 0:
        names = map(os.fsdecode, git.stdout.split(b"\0"))
    else:
        names = (os.path.relpath(os.path.join(folder, f), root) for folder, folders, fs in os.walk(root)
                 if not {".git", "__pycache__"} & set(pathlib.Path(folder).relative_to(root).parts) for f in fs)
    return sorted({n for n in names if n and not STAY.search(n)})


def report(text: str, name: str = "") -> list[str]:
    try:
        found = places(text, name)
    except Unread as e:
        return [f"{name}: not read, it is not valid Python ({e})"]
    return [f"{name or 'line'}:{text.count(chr(10), 0, a) + 1}: {text[a:b]!r} -> {right!r}" + ("" if writable else " (by hand)") for a, b, right, writable in found]


def write(root: pathlib.Path) -> list[str]:
    """Changes what may be changed in the files under `root`, and the links to the headings that changed with it. Returns the quoted words that
    stayed although the same word was changed somewhere: in another file, a test may look for what a program now writes differently."""
    texts = {name: text for name in files(root) if (text := read(root / name)) is not None}
    new = {name: _respelled(text, name) for name, text in texts.items()}
    renamed = {name: {a: b for a, b in zip(_anchors(texts[name]), _anchors(new[name])) if a != b} for name in texts if name.endswith(".md")}
    for name, text in new.items():
        if name.endswith(".md"):
            text = relinked(text, renamed, name)
        if text != texts[name]:
            (root / name).write_bytes(text.encode("utf-8"))
        new[name] = text
    changed = {w for name in texts if new[name] != texts[name]
               for w in collections.Counter(LETTERS.findall(texts[name].lower())) - collections.Counter(LETTERS.findall(new[name].lower())) if w in WORDS}
    return [f"{name}:{text.count(chr(10), 0, a) + 1}: {w!r} stays, quoted: see what it is compared with"
            for name, text in new.items() if (kind := _kind(name, text)) in ("python", "settings", "c")
            for a, _, w in _held(text, kind, [], _merged(_kept(text, name)))
            if w.lower() in changed]


def main(argv: list[str]) -> int:
    if argv[1:] == ["text"]:
        found = report(sys.stdin.buffer.read().decode("utf-8", "replace"))
    elif len(argv) == 3 and argv[1] in ("files", "write") and pathlib.Path(argv[2]).is_dir():
        root = pathlib.Path(argv[2])
        if argv[1] == "write":
            for line in write(root):
                print(line)
        found = [line for name in files(root) if (text := read(root / name)) is not None for line in report(text, name)]
    else:
        print(__doc__.strip(), file=sys.stderr)
        return 2
    print(*found, f"{len(found)} British spellings, phrases or dates", sep="\n")
    return 1 if found else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
