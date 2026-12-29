"""`tgos games` and the dashboard's "Your games on this PC" (src/tgos/games.py, decision D-045).

The Steam trees below are written by the tests in the layout and format that Steam uses (libraryfolders.vdf in the 2021 format with "path"
entries and in the older one where the value is the path; appmanifest_<id>.acf with AppState). No real Steam library was read (UNIT)."""
from __future__ import annotations

import datetime as dt
import json
import os
import re
from pathlib import Path

import pytest
import yaml

from tgos import games as G
from tgos.dashboard.model import Inputs, build_model

REPO = Path(__file__).resolve().parents[1]
REAL_LIST = REPO / "data/games/games.yaml"


# --- helpers: a Steam tree as Steam writes it ----------------------------------------------------------------------------------------------
def manifest(lib: Path, appid: int, name: str, flags: int = 4, extra: str = "") -> Path:
    d = lib / "steamapps"
    d.mkdir(parents=True, exist_ok=True)
    p = d / f"appmanifest_{appid}.acf"
    p.write_text(f'"AppState"\n{{\n\t"appid"\t\t"{appid}"\n\t"universe"\t\t"1"\n\t"name"\t\t"{name}"\n\t"StateFlags"\t\t"{flags}"\n'
                 f'\t"installdir"\t\t"x"\n{extra}}}\n', encoding="utf-8")
    return p


def library_file(root: Path, *paths: Path, where: str = "steamapps") -> Path:
    body = "".join(f'\t"{i}"\n\t{{\n\t\t"path"\t\t"{p}"\n\t\t"label"\t\t""\n\t\t"apps"\n\t\t{{\n\t\t}}\n\t}}\n' for i, p in enumerate(paths))
    f = root / where / "libraryfolders.vdf"
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_text(f'"libraryfolders"\n{{\n{body}}}\n', encoding="utf-8")
    return f


def steam(home: Path, rel: str = ".local/share/Steam") -> Path:
    root = home / rel
    (root / "steamapps").mkdir(parents=True, exist_ok=True)
    return root


def real_entries() -> list[dict]:
    data, _, err = G.load_game_list(str(REAL_LIST))
    assert not err, err
    entries, problems = G.list_entries(data)
    assert not problems, problems
    return entries


def entry(gid="g", status="platform_requirements_satisfied", profile="proton-runtime", ac=("easy-anti-cheat",), **kw) -> dict:
    return {"id": gid, "title": gid.upper(), "status": status, "profile": profile, "anti_cheat": list(ac), **kw}


# --- the KeyValues format --------------------------------------------------------------------------------------------------------------------
def test_vdf_reads_what_steam_writes():
    text = ('// written by Steam\n"AppState"\n{\n\t"appid"\t\t"730"\n\t"name"\t\t"Say \\"hi\\" \\\\ back"\n'
            '\t"UserConfig"\n\t{\n\t\t"language"\t\t"english"\n\t}\n\t"flag"\t\t"1" [$WIN32]\n\tunquoted value\n}\n')
    d = G.parse_vdf(text)
    st = G.get_ci(d, "appstate")
    assert st["appid"] == "730" and st["name"] == 'Say "hi" \\ back' and st["UserConfig"] == {"language": "english"}
    assert st["flag"] == "1" and st["unquoted"] == "value"
    assert G.get_ci(st, "USERCONFIG") == {"language": "english"} and G.get_ci(st, "missing", 7) == 7


@pytest.mark.parametrize("text, why", [
    ('"a"\n{\n"b" "c"\n', "missing '}'"),
    ('"a" "b" }', "'}' without '{'"),
    ('{ "a" "b" }', "'{' without a key"),
    ('"a" { "b" }', "has no value"),
    ('"a" "b" "c"', "has no value"),
    ('"a" "unterminated', "unterminated string"),
    ('"a" "b" [$WIN32', "unterminated condition"),
    ('"a" {' * (G.MAX_VDF_DEPTH + 2) + '}' * (G.MAX_VDF_DEPTH + 2), "nested deeper"),
])
def test_vdf_refuses_broken_files(text, why):
    with pytest.raises(G.VdfError, match=re.escape(why)):
        G.parse_vdf(text)


def test_a_manifest_that_is_a_link_or_too_large_or_not_a_file_is_refused(tmp_path):
    real = manifest(tmp_path / "lib", 1, "One")
    link = tmp_path / "link.acf"
    link.symlink_to(real)
    with pytest.raises(G.VdfError, match="can't open"):
        G.read_vdf(link)
    big = tmp_path / "big.acf"
    big.write_bytes(b'"a" "' + b"x" * G.MAX_VDF_BYTES + b'"')
    with pytest.raises(G.VdfError, match="too large"):
        G.read_vdf(big)
    with pytest.raises(G.VdfError, match="not a regular file"):
        G.read_vdf(tmp_path)
    fifo = tmp_path / "fifo.acf"
    os.mkfifo(fifo)
    with pytest.raises(G.VdfError, match="not a regular file"):         # and does not hang waiting for a writer
        G.read_vdf(fifo)


# --- Steam's folders and libraries -----------------------------------------------------------------------------------------------------------
def test_each_steam_folder_counts_once_and_flatpak_is_found(tmp_path):
    native = steam(tmp_path)
    (tmp_path / ".steam").mkdir()
    (tmp_path / ".steam/steam").symlink_to(native)                    # what Steam itself makes
    (tmp_path / ".steam/root").symlink_to(native)
    flat = steam(tmp_path, ".var/app/com.valvesoftware.Steam/.local/share/Steam")
    (tmp_path / "snap/steam/common/.local/share/Steam").mkdir(parents=True)   # no steamapps: not a Steam folder
    assert G.steam_roots(tmp_path) == [native, flat]
    assert G.steam_roots(tmp_path / "nobody") == []


def test_libraries_on_other_disks_new_and_old_format(tmp_path):
    root = steam(tmp_path / "home")
    second, third, gone = tmp_path / "disk2/SteamLibrary", tmp_path / "disk3/Games", tmp_path / "unmounted"
    library_file(root, root, second, gone)
    old = root / "config/libraryfolders.vdf"                           # the format before 2021, in the second place Steam writes
    old.parent.mkdir(parents=True)
    old.write_text(f'"LibraryFolders"\n{{\n\t"TimeNextStatsReport"\t\t"1"\n\t"ContentStatsID"\t\t"-1"\n\t"1"\t\t"{third}"\n'
                   f'\t"2"\t\t"relative/path"\n}}\n')
    manifest(root, 730, "Counter-Strike 2")
    manifest(second, 1172470, "Apex Legends")
    manifest(third, 413150, "Stardew Valley")
    lib = G.read_library(tmp_path / "home")
    assert lib.folders == ["~/.local/share/Steam", str(second), str(third)]          # the home directory is shown as ~
    assert sorted(a.appid for a in lib.apps) == [730, 413150, 1172470]
    assert lib.problems == [f"{gone}: the library is named by Steam but not there (a disk that's not mounted?)"]


def test_manifests_tools_flags_duplicates_and_broken_files(tmp_path):
    root = steam(tmp_path)
    other = tmp_path / "lib2"
    library_file(root, root, other)
    manifest(root, 1245620, "ELDEN RING", flags=4)
    manifest(other, 1245620, "ELDEN RING", flags=4)                   # the same game in two libraries: once
    manifest(root, 359550, "Rainbow Six Siege X", flags=1026)          # downloading: listed, not fully installed
    for appid, name in ((1628350, "Steam Linux Runtime 3.0 (sniper)"), (1493710, "Proton Experimental"), (228980,
                        "Steamworks Common Redistributables"), (1826330, "Proton EasyAntiCheat Runtime"), (1161040, "Proton BattlEye Runtime")):
        manifest(root, appid, name)
    manifest(root, 1, "", flags=4)                                     # no name: named by its id
    (root / "steamapps/appmanifest_2.acf").write_text('"AppState"\n{\n"name" "Two"\n}\n')        # no appid inside: from the file name
    (root / "steamapps/appmanifest_3.acf").write_text('"AppState"\n{\n"name" "broken"\n')       # broken
    (root / "steamapps/appmanifest_x.acf").write_text('"AppState"\n{\n"name" "no id"\n}\n')     # no id anywhere
    (root / "steamapps/appmanifest_4.acf").write_text('"Other"\n{\n}\n')                         # no AppState
    lib = G.read_library(tmp_path)
    got = {a.appid: (a.name, a.fully_installed) for a in lib.apps}
    assert got == {1: ("Steam app 1", True), 2: ("Two", False), 359550: ("Rainbow Six Siege X", False), 1245620: ("ELDEN RING", True)}
    assert lib.tools == 5
    assert [p.split(": ", 1)[1] for p in lib.problems] == ["missing '}'", "no 'AppState' section", "no app id"]


# --- matching and advice -----------------------------------------------------------------------------------------------------------------------
def test_match_orders_by_advice_and_names_unknown_games(tmp_path):
    root = steam(tmp_path)
    for appid, name in ((730, "Counter-Strike 2"), (1172470, "Apex Legends"), (359550, "R6"), (1245620, "ELDEN RING"),
                        (221100, "DayZ"), (413150, "Stardew Valley"), (105600, "Terraria")):
        manifest(root, appid, name)
    rep = G.match(G.read_library(tmp_path), real_entries(), "protected")
    assert [(m.id, m.advice.kind) for m in rep.listed] == [
        ("counter-strike-2", "open"), ("elden-ring", "open"), ("rainbow-six-siege-x", "pending"),
        ("apex-legends", "windows"), ("counter-strike-2-faceit", "windows"), ("dayz", "unknown")]
    assert rep.not_listed == ["Stardew Valley", "Terraria"] and rep.steam_found and not rep.problems
    faceit = next(m for m in rep.listed if m.id == "counter-strike-2-faceit")
    assert faceit.appid == 730 and faceit.steam_name == "Counter-Strike 2" and faceit.anti_cheat == ["faceit"]


def test_an_unusable_app_id_in_the_list_is_reported_not_guessed():
    by, problems = G.steam_index([entry("a", steam_appid="12x"), entry("b", steam_appid=True), entry("c", steam_appid=5),
                                  entry("d", steam_appid="5"), entry("e", played_via_steam_appid=5)])
    assert sorted(by) == [5] and [e["id"] for e in by[5]] == ["c", "d", "e"]
    assert problems == ["a: steam_appid '12x' isn't a number; left out", "b: steam_appid True isn't a number; left out"]


@pytest.mark.parametrize("status, profile, kind, words", [
    ("fully_verified", "proton-runtime", "verified", "whole match"),
    ("platform_requirements_satisfied", "proton-runtime", "open", "runs through Proton"),
    ("platform_requirements_satisfied", "native-linux", "open", "Linux version"),
    ("platform_requirements_satisfied", "eac-linux-v2", "open", "Protected Gaming Mode"),
    ("pending_publisher_authorization", "eac-linux-v2", "pending", "Play it on Windows"),
    ("blocked_proprietary_os_dependency", None, "windows", "Play it on Windows"),
    ("not_tested", "proton-runtime", "unknown", "missing or disagree"),
    ("something_new", "proton-runtime", "unknown", "missing or disagree"),
    (None, None, "unknown", "missing or disagree"),
])
def test_advice_follows_the_list_status_only(status, profile, kind, words):
    a = G.advice(entry(status=status, profile=profile), "protected")
    assert a.kind == kind and a.headline == G.HEADLINE[kind] and words in a.text and "General mode" not in a.text


def test_general_mode_is_named_only_for_eac_linux_v2_titles_that_are_open():
    fortnite = next(e for e in real_entries() if e["id"] == "fortnite")
    assert "ujust tgos-mode protected" in G.advice(fortnite, "general").text
    assert "General mode" not in G.advice(fortnite, "protected").text and "General mode" not in G.advice(fortnite, None).text
    rust = next(e for e in real_entries() if e["id"] == "rust")           # eac-linux-v2, but the publisher has not turned it on
    assert "General mode" not in G.advice(rust, "general").text
    elden = next(e for e in real_entries() if e["id"] == "elden-ring")    # EAC under Proton: no platform check that the mode changes
    assert "General mode" not in G.advice(elden, "general").text


def test_no_advice_promises_that_a_game_works():
    """The dashboard's rule (NOT_A_GAME_DECISION): the list's status is no promise that a publisher lets a player in."""
    banned = re.compile(r"\b(works?|working|supported|supports|playable|compatible|guarantee\w*|certified|safe)\b", re.I)
    for e in real_entries():
        for mode in ("protected", "general", None):
            a = G.advice(e, mode)
            assert not banned.search(a.text + " " + a.headline), (e["id"], a)
    assert not banned.search(G.NOT_A_PROMISE)


def test_every_status_of_the_real_list_has_a_kind_and_every_anti_cheat_a_name():
    for e in real_entries():
        assert e["status"] in G.KIND_BY_STATUS, e["id"]
        for ac in e["anti_cheat"]:
            assert ac.lower() in G.ANTI_CHEAT_NAMES, (e["id"], ac)


# --- tgos games --------------------------------------------------------------------------------------------------------------------------------
@pytest.fixture
def user(monkeypatch, tmp_path_factory):
    monkeypatch.setenv("HOME", str(tmp_path_factory.mktemp("home")))        # without --home: never the libraries of whoever runs the tests
    monkeypatch.setattr(os, "geteuid", lambda: 1000)
    monkeypatch.setattr(G, "current_mode", lambda *a, **k: "protected")


def run(capsys, *argv) -> tuple[int, str, str]:
    from tgos.cli import main
    rc = main(["games", *argv])
    out = capsys.readouterr()
    return rc, out.out, out.err


def test_cli_refuses_root(monkeypatch, capsys, tmp_path):
    monkeypatch.setattr(os, "geteuid", lambda: 0)
    rc, out, err = run(capsys, "--home", str(tmp_path))
    assert rc == 2 and not out and "without sudo" in err


def test_cli_without_steam_points_to_the_whole_list(user, capsys, tmp_path):
    rc, out, _ = run(capsys, "--home", str(tmp_path))
    assert rc == 1 and "No game library was found" in out and "tgos games --all" in out and "Fortnite" not in out
    rc, out, _ = run(capsys, "--home", str(tmp_path), "--all")
    assert rc == 1 and "[Played on TGOS] Fortnite, anti-cheat: Easy Anti-Cheat" in out            # fully_verified since E-122
    assert "[Needs Windows] VALORANT" in out or "[Needs Windows] Valorant" in out


def test_cli_text_and_json(user, capsys, tmp_path):
    root = steam(tmp_path)
    manifest(root, 1172470, "Apex Legends")
    manifest(root, 1245620, "ELDEN RING", flags=6)
    manifest(root, 413150, "Stardew Valley")
    rc, out, _ = run(capsys, "--home", str(tmp_path), "--details")
    assert rc == 0
    assert out.index("Linux path open:") < out.index("ELDEN RING") < out.index("Needs Windows:") < out.index("Apex Legends")
    assert "This start: Protected Gaming Mode." in out and "Not on TGOS's list (1)" in out and "Stardew Valley" in out
    assert "Why: " in out and G.NOT_A_PROMISE in out
    rc, out, _ = run(capsys, "--home", str(tmp_path), "--json", "--all")
    d = json.loads(out)
    assert rc == 0 and d["format"] == G.REPORT_FORMAT and d["mode"] == "protected" and d["not_listed"] == ["Stardew Valley"]
    assert [(m["id"], m["advice"]["kind"]) for m in d["listed"]] == [("elden-ring", "open"), ("apex-legends", "windows")]
    assert len(d["all"]) == len(real_entries()) and {a["id"] for a in d["all"]} >= {"fortnite", "valorant"}
    assert d["libraries"] == ["~/.local/share/Steam"] and str(tmp_path) not in out      # no home directory in the output


def test_cli_reports_an_unusable_game_list(user, capsys, tmp_path):
    bad = tmp_path / "games.yaml"
    bad.write_text("schema: tgos-games/2\ngames: []\n")
    rc, out, err = run(capsys, "--home", str(tmp_path), "--games", str(bad))
    assert rc == 2 and "unsupported game list schema" in err
    rc, out, err = run(capsys, "--home", str(tmp_path), "--games", str(tmp_path / "missing.yaml"))
    assert rc == 2 and "not found" in err


# --- the dashboard ------------------------------------------------------------------------------------------------------------------------------
def dashboard(lib, gm=None, status=None):
    data, _, _ = G.load_game_list(str(REAL_LIST))
    return build_model(Inputs(status=status, games=gm or data, games_path="games.yaml", library=lib, now=1796300000.0))


def test_dashboard_puts_your_games_first_with_the_same_advice(tmp_path):
    root = steam(tmp_path)
    manifest(root, 1172470, "Apex Legends")
    manifest(root, 730, "Counter-Strike 2")
    manifest(root, 413150, "Stardew Valley")
    gv = dashboard(G.read_library(tmp_path)).games
    first = [(g.id, g.on_this_pc) for g in gv.items[:4]]
    assert first == [("counter-strike-2", True), ("apex-legends", True), ("counter-strike-2-faceit", True), ("fortnite", False)]
    assert sum(g.on_this_pc for g in gv.items) == 3 and len(gv.items) == len(real_entries())
    apex = next(g for g in gv.items if g.id == "apex-legends")
    assert (apex.advice_kind, apex.advice_headline) == ("windows", "Needs Windows") and "Play it on Windows" in apex.advice
    faceit = next(g for g in gv.items if g.id == "counter-strike-2-faceit")
    assert faceit.played_through == '"Counter-Strike 2"' and not apex.played_through
    lib = gv.library
    assert lib.read and lib.steam_found and lib.installed == ["counter-strike-2", "apex-legends", "counter-strike-2-faceit"]
    # FACEIT is a way of playing Counter-Strike 2, not a third installed game (tester finding 4)
    assert lib.games_listed == 2 and lib.not_listed == ["Stardew Valley"]
    assert lib.message == "2 of the 3 games found on this PC are on TGOS's list of games with an anti-cheat."
    # the rest keep the list's order
    rest = [g.id for g in gv.items if not g.on_this_pc]
    assert rest == [e["id"] for e in real_entries() if e["id"] not in ("counter-strike-2", "apex-legends", "counter-strike-2-faceit")]


def test_dashboard_without_a_library_or_without_steam(tmp_path):
    gv = dashboard(None).games
    assert not gv.library.read and not any(g.on_this_pc for g in gv.items) and gv.items[0].id == "fortnite"
    assert all(g.advice_headline for g in gv.items)
    gv = dashboard(G.read_library(tmp_path)).games
    assert gv.library.read and not gv.library.steam_found and "No game library was found" in gv.library.message


def test_dashboard_mode_reaches_the_advice():
    import copy

    from test_dashboard_model import status
    st = status("tgos-0.1.2-protected")
    fortnite = next(g for g in dashboard(None, status=st).games.items if g.id == "fortnite")
    assert "General mode" not in fortnite.advice
    st = copy.deepcopy(st)                       # the same boot, measured as General mode (PM-1 is what the dashboard reads)
    pm1 = next(c for c in st["checks"] if c["id"] == "PM-1")
    pm1["evidence"]["mode"], pm1["detail"], pm1["status"] = "general", "Measured boot entry marker tgos.mode=general.", "fail"
    m = dashboard(None, status=st)
    fortnite = next(g for g in m.games.items if g.id == "fortnite")
    assert m.mode.current == "general" and "ujust tgos-mode protected" in fortnite.advice


def test_gather_reads_the_library_of_the_given_home_and_never_roots_own(monkeypatch, tmp_path):
    from tgos.dashboard import sources
    root = steam(tmp_path)
    manifest(root, 730, "Counter-Strike 2")
    inp = sources.gather(library_home=str(tmp_path))
    assert [a.appid for a in inp.library.apps] == [730]
    assert sources.gather(library_home=str(tmp_path), read_library=False).library is None
    monkeypatch.setattr(os, "geteuid", lambda: 0)
    assert sources.gather().library is None
    monkeypatch.setattr(os, "geteuid", lambda: 1000)
    monkeypatch.setenv("HOME", str(tmp_path))
    assert [a.appid for a in sources.gather().library.apps] == [730]


def test_the_dashboard_and_tgos_games_read_one_game_list():
    from tgos.dashboard import model, sources
    assert sources.GAMES_CANDIDATES is G.GAMES_CANDIDATES and model.ANTI_CHEAT_NAMES is G.ANTI_CHEAT_NAMES
    assert sources.load_games(str(REAL_LIST)) == G.load_game_list(str(REAL_LIST))


def test_a_list_that_could_not_be_read_once_is_read_again(monkeypatch, tmp_path):
    """The dashboard keeps the list while its file stays the same. A disk that failed for a moment left the page Games empty until the program ended."""
    from tgos.dashboard import sources
    path = tmp_path / "games.yaml"
    path.write_text(REAL_LIST.read_text())
    good, answers = G.load_game_list(str(path)), []
    monkeypatch.setattr(sources._games, "load_game_list", lambda *_a: answers.pop(0))
    answers += [(None, str(path), "Input/output error"), good]
    assert sources.load_games(str(path))[0] is None and sources.load_games(str(path)) == good
    assert sources.load_games(str(path)) == good and not answers                                                       # that one is kept


# --- ujust tgos-games ----------------------------------------------------------------------------------------------------------------------------
RECIPE_CASES = [("", 0, "games", 0), ("", 1, "games", 0), ("all", 1, "games --all", 0), ("details", 0, "games --details", 0),
                ("", 2, "games", 2), ("counter strike", 1, "games --find=counter strike", 0), ("--json; touch pwned", 0, "games --find=--json; touch pwned", 0),
                ("x$(touch pwned)", 0, "games --find=x$(touch pwned)", 0), ("it's `touch pwned`", 0, "games --find=it's `touch pwned`", 0)]


@pytest.mark.parametrize("what, rc, argv, recipe", RECIPE_CASES)
def test_the_games_recipe(tmp_path, what, rc, argv, recipe):
    """No password (no pkexec), a word is never run as code, and "no Steam library" (exit 1) is no failure of the
    recipe. just's quote() is modeled with shlex.quote (both wrap in single quotes); test_the_games_recipe_with_just runs the real just."""
    import shlex
    import stat
    import subprocess
    text = (REPO / "image/files/usr/share/ublue-os/just/60-custom.just").read_text(encoding="utf-8")
    body = text.split('\ntgos-games *WHAT:\n', 1)[1].split("\n\n", 1)[0]
    assert "pkexec" not in body.replace("Not through pkexec", "") and "{{ WHAT }}" not in body
    body = body.replace("{{ quote(WHAT) }}", shlex.quote(what)).replace("/usr/bin/tgos", str(tmp_path / "tgos"))
    script = tmp_path / "recipe"
    script.write_text("\n".join(line.removeprefix("    ") for line in body.splitlines()) + "\n")
    fake = tmp_path / "tgos"
    fake.write_text(f'#!/bin/sh\necho "$@"\nexit {rc}\n')
    for f in (script, fake):
        f.chmod(f.stat().st_mode | stat.S_IXUSR)
    r = subprocess.run(["bash", str(script)], capture_output=True, text=True, cwd=tmp_path)
    assert r.returncode == recipe and not (tmp_path / "pwned").exists(), (r.returncode, r.stdout, r.stderr)
    assert r.stdout.strip() == argv


@pytest.mark.parametrize("what, rc, argv, recipe", RECIPE_CASES)
def test_the_games_recipe_with_just(tmp_path, what, rc, argv, recipe):
    """The same with the real just, where one is installed (`pip install rust-just`); the whole 60-custom.just must parse."""
    import shutil
    import stat
    import subprocess
    just = shutil.which("just")
    if not just:
        pytest.skip("just is not installed")
    text = (REPO / "image/files/usr/share/ublue-os/just/60-custom.just").read_text(encoding="utf-8")
    (tmp_path / "justfile").write_text(text.replace("/usr/bin/tgos games", str(tmp_path / "tgos") + " games"))
    fake = tmp_path / "tgos"
    fake.write_text(f'#!/bin/sh\necho "$@"\nexit {rc}\n')
    fake.chmod(fake.stat().st_mode | stat.S_IXUSR)
    r = subprocess.run([just, "--justfile", str(tmp_path / "justfile"), "tgos-games", what], capture_output=True, text=True, cwd=tmp_path)
    assert r.returncode == recipe and not (tmp_path / "pwned").exists(), (r.returncode, r.stdout, r.stderr)
    assert r.stdout.strip() == argv


# --- the independent tester's findings (evidence/games/prover/PROVER.md) ------------------------------------------------------------------------
def test_f1_only_ascii_digits_are_numbers(tmp_path):
    """'²' passes str.isdigit() and breaks int(); '٧٣٠' passed as 730 (Counter-Strike 2). Both are a broken file now, not a crash."""
    root = steam(tmp_path)
    manifest(root, 5, "Flags", flags="4²")                                  # type: ignore[arg-type]
    (root / "steamapps/appmanifest_6.acf").write_text('"AppState"\n{\n"appid" "²"\n"name" "Id from the file name"\n"StateFlags" "4"\n}\n')
    (root / "steamapps/appmanifest_².acf").write_text('"AppState"\n{\n"appid" "²"\n"name" "No id"\n}\n')
    (root / "steamapps/appmanifest_٧٣٠.acf").write_text('"AppState"\n{\n"appid" "٧٣٠"\n"name" "Arabic-Indic"\n}\n')
    manifest(root, 7, "Long flags", flags="9" * 5000)                    # type: ignore[arg-type]
    lib = G.read_library(tmp_path)
    assert {a.appid: (a.name, a.fully_installed) for a in lib.apps} == {5: ("Flags", False), 6: ("Id from the file name", True),
                                                                        7: ("Long flags", False)}
    assert sorted(p.split(": ", 1)[1] for p in lib.problems) == ["no app id", "no app id"]
    by, problems = G.steam_index([entry("a", steam_appid="٧٣٠"), entry("b", steam_appid="²"), entry("c", steam_appid=10 ** 10),
                                  entry("d", steam_appid=-1)])
    assert by == {} and len(problems) == 4


def test_f2_a_file_or_folder_that_cannot_be_read_is_a_problem_not_a_crash(tmp_path, monkeypatch):
    root = steam(tmp_path)
    manifest(root, 1245620, "ELDEN RING")
    real_fdopen = os.fdopen

    def eio(fd, *a, **k):
        raise OSError(5, "Input/output error")
    monkeypatch.setattr(os, "fdopen", eio)
    lib = G.read_library(tmp_path)
    assert lib.apps == [] and lib.problems == ["~/.local/share/Steam/steamapps/appmanifest_1245620.acf: can't read: Input/output error"]
    monkeypatch.setattr(os, "fdopen", real_fdopen)
    real_scandir = os.scandir

    def denied(path=".", *a):
        if str(path).endswith("steamapps"):
            raise PermissionError(13, "Permission denied")
        return real_scandir(path, *a)
    monkeypatch.setattr(os, "scandir", denied)
    lib = G.read_library(tmp_path)
    assert lib.apps == [] and lib.problems == ["~/.local/share/Steam/steamapps: Permission denied"]
    real_is_file = Path.is_file

    def broken_is_file(self):
        if self.name == "libraryfolders.vdf":
            raise PermissionError(13, "Permission denied")
        return real_is_file(self)
    monkeypatch.setattr(os, "scandir", real_scandir)
    library_file(root, root)
    monkeypatch.setattr(Path, "is_file", broken_is_file)
    lib = G.read_library(tmp_path)
    assert [a.appid for a in lib.apps] == [1245620] and "Permission denied" in lib.problems[0]


def test_f3_flatpak_names_its_own_folder_as_the_native_one(tmp_path):
    """The Flatpak Steam writes library "0" as ~/.local/share/Steam, the path inside its sandbox (as protontricks reads it)."""
    flat = steam(tmp_path, ".var/app/com.valvesoftware.Steam/.local/share/Steam")
    library_file(flat, tmp_path / ".local/share/Steam", tmp_path / ".local/share/Steam/extra")
    manifest(flat, 1245620, "ELDEN RING")
    manifest(flat / "extra", 730, "Counter-Strike 2")
    lib = G.read_library(tmp_path)
    assert not lib.problems, lib.problems
    assert lib.folders == ["~/.var/app/com.valvesoftware.Steam/.local/share/Steam",
                           "~/.var/app/com.valvesoftware.Steam/.local/share/Steam/extra"]
    assert sorted(a.appid for a in lib.apps) == [730, 1245620]
    native = steam(tmp_path)                                    # a native Steam's own file is taken as written
    library_file(native, tmp_path / ".local/share/Steam")
    assert G.library_folders(native, [], tmp_path) == [native, native]


def test_f3_old_steamapps_spelling_and_hidden_snap_folder(tmp_path):
    snap = tmp_path / ".snap/data/steam/common/.local/share/Steam"
    (snap / "SteamApps").mkdir(parents=True)
    old = tmp_path / "old-library"
    (old / "SteamApps").mkdir(parents=True)
    (snap / "SteamApps/libraryfolders.vdf").write_text(f'"LibraryFolders"\n{{\n\t"1"\t\t"{old}"\n}}\n')
    (old / "SteamApps/appmanifest_221100.acf").write_text('"AppState"\n{\n"appid" "221100"\n"name" "DayZ"\n"StateFlags" "4"\n}\n')
    lib = G.read_library(tmp_path)
    assert lib.roots == ["~/.snap/data/steam/common/.local/share/Steam"] and [a.name for a in lib.apps] == ["DayZ"] and not lib.problems


def test_f5_a_library_that_blocks_does_not_hold_up_the_window(monkeypatch):
    import threading
    import time as _time

    from tgos.dashboard import sources
    gate = threading.Event()
    monkeypatch.setattr(G, "read_library", lambda home, **kw: gate.wait(5) or G.Library())
    t0 = _time.monotonic()
    lib, note = sources.read_library_in_time("/nowhere", seconds=0.2)
    assert lib is None and "took longer than 0.2 s" in note and _time.monotonic() - t0 < 2
    gate.set()

    def boom(home, **kw):
        raise ValueError("x" * 10000)
    monkeypatch.setattr(G, "read_library", boom)
    lib, note = sources.read_library_in_time("/nowhere")
    assert lib is None and note.startswith("Your game libraries couldn't be read: ValueError: xxx") and len(note) < 400


def test_f6_advice_says_only_what_the_list_says():
    by = {e["id"]: e for e in real_entries()}
    fortnite = G.advice(by["fortnite"], "protected").text
    assert "Easy Anti-Cheat Linux v2" in fortnite and "BattlEye" not in fortnite
    finals = G.advice(by["the-finals"], "protected").text
    assert "Denuvo" not in finals
    assert "missing or disagree" in G.advice(entry(status="not_tested")).text
    for mode, says in (("unmarked", "isn't in Protected Gaming Mode"), ("general", "is in General mode")):
        assert f" This PC {says}, so the game may refuse to start: restart into Protected Gaming Mode first (" in G.advice(by["fortnite"], mode).text
    verified = [entry("a", status="fully_verified"), entry("b")]
    assert G.promise_note(verified) == G.NOT_A_PROMISE and G.NO_MATCH_YET in G.promise_note([entry("b")])
    assert G.ANTI_CHEAT_NAMES["kss"] == "Krafton Security Services"


def test_f7_names_and_problems_are_cleaned_and_short(tmp_path):
    root = steam(tmp_path)
    manifest(root, 5, "Evil\x1b]0;owned\x07 \x1b[31mName‮")
    (root / "steamapps/appmanifest_6.acf").write_text('"AppState" {' + '\\' * 100000)
    lib = G.read_library(tmp_path)
    assert lib.apps[0].name == "Evil ]0;owned   [31mName"
    assert len(lib.problems) == 1 and len(lib.problems[0]) <= G.MAX_TEXT + 3 and "\x1b" not in lib.problems[0]


# --- other launchers: Heroic and legendary (Linux), the Epic Games Launcher and the Riot Client (Windows pre-check) -----------------------------
def legendary(home: Path, rel: str = ".config/heroic/legendaryConfig/legendary/installed.json", gone: tuple = (), **games) -> Path:
    """legendary's installed.json as legendary-gl 0.21.1 writes it: {AppName: InstalledGame.__dict__}. Each game's folder is made, except
    for the AppNames in `gone`."""
    f = home / rel
    f.parent.mkdir(parents=True, exist_ok=True)
    for k in games:
        if k not in gone:
            (home / "Games/Heroic" / k).mkdir(parents=True, exist_ok=True)
    f.write_text(json.dumps({k: {"app_name": k, "install_path": str(home / "Games/Heroic" / k), "title": t, "version": "1",
                                 "is_dlc": k.endswith("DLC"), "platform": "Windows"} for k, t in games.items()}, indent=2, sort_keys=True))
    return f


def test_heroic_and_legendary_add_epic_games(tmp_path):
    legendary(tmp_path, Fortnite="Fortnite", Sage="Overcooked", SomeDLC="An add-on")
    legendary(tmp_path, ".var/app/com.heroicgameslauncher.hgl/config/heroic/legendaryConfig/legendary/installed.json", Fortnite="Fortnite")
    broken = tmp_path / ".config/legendary/installed.json"
    broken.parent.mkdir(parents=True)
    broken.write_text("{not json")
    lib = G.read_library(tmp_path)
    assert [(o.launcher, o.id, o.name) for o in lib.others] == [("epic", "Fortnite", "Fortnite"), ("epic", "Sage", "Overcooked")]
    assert lib.other_sources == ["~/.config/heroic/legendaryConfig/legendary/installed.json",
                                 "~/.var/app/com.heroicgameslauncher.hgl/config/heroic/legendaryConfig/legendary/installed.json"]
    assert len(lib.problems) == 1 and lib.problems[0].startswith("~/.config/legendary/installed.json: not JSON")
    rep = G.match(lib, real_entries(), "general")
    assert rep.found and not rep.steam_found and rep.games_listed == 1 and rep.not_listed == ["Overcooked"]
    (m,) = rep.listed
    assert (m.id, m.appid, m.launcher, m.launcher_id, m.advice.kind) == ("fortnite", None, "epic", "Fortnite", "verified")
    assert "ujust tgos-mode protected" in m.advice.text
    assert not G.read_library(tmp_path, other_launchers=False).others


def test_a_game_in_two_launchers_is_listed_once(tmp_path):
    manifest(steam(tmp_path), 381210, "Dead by Daylight")
    legendary(tmp_path, Brill="Dead by Daylight")
    entries = real_entries()
    next(e for e in entries if e["id"] == "dead-by-daylight")["launcher_ids"] = {"epic": ["Brill"]}
    rep = G.match(G.read_library(tmp_path), entries)
    assert [m.id for m in rep.listed] == ["dead-by-daylight"] and rep.games_listed == 1 and rep.not_listed == []   # tester 2, finding 8


def test_launcher_ids_are_checked():
    by, problems = G.launcher_index([entry("a", launcher_ids={"epic": ["A"], "riot": ["a.live"]}), entry("b", launcher_ids=["x"]),
                                     entry("c", launcher_ids={"origin": ["c"]}), entry("d", launcher_ids={"epic": "D"}),
                                     entry("e", launcher_ids={"epic": ["A"]})])
    assert sorted(by) == [("epic", "A"), ("riot", "a.live")] and [e["id"] for e in by[("epic", "A")]] == ["a", "e"]
    assert len(problems) == 3
    real = {(launcher, name) for e in real_entries() for launcher, names in (e.get("launcher_ids") or {}).items() for name in names}
    assert real >= {("epic", "Fortnite"), ("riot", "valorant.live"), ("riot", "league_of_legends.live"), ("gog", "1564781494"), ("ubisoft", "4932")}
    assert {launcher for launcher, _ in real} == set(G.LAUNCHERS)


def epic_item(folder: Path, name: str, **fields) -> None:
    folder.mkdir(parents=True, exist_ok=True)
    (folder / f"{name}.item").write_text(json.dumps({"FormatVersion": 0, "bIsIncompleteInstall": False, "LaunchExecutable": "x.exe",
                                                     "InstallLocation": "C:\\\\Program Files\\\\Epic Games\\\\X", "bIsApplication": True,
                                                     **fields}), encoding="utf-8-sig")


def riot_product(folder: Path, product: str) -> None:
    (folder / product).mkdir(parents=True, exist_ok=True)
    (folder / product / f"{product}.product_settings.yaml").write_text("product_install_full_path: C:/Riot Games/X\n")


def windows_pc(tmp_path: Path) -> dict:
    """The three places of the Windows pre-check, filled as the launchers fill them."""
    steam_root = tmp_path / "Steam"
    manifest(steam_root, 1172470, "Apex Legends")
    manifest(steam_root, 359550, "Tom Clancy's Rainbow Six Siege X")
    manifest(steam_root, 1245620, "ELDEN RING")
    manifest(steam_root, 413150, "Stardew Valley")
    epic = tmp_path / "Epic/EpicGamesLauncher/Data/Manifests"
    epic_item(epic, "A1", AppName="Fortnite", DisplayName="Fortnite")
    epic_item(epic, "A2", AppName="UE_5.4", DisplayName="Unreal Engine", bIsApplication=False)
    epic_item(epic, "A3", AppName="Sage", DisplayName="Overcooked", bIsIncompleteInstall=True)
    (epic / "A4.item").write_text("[]")
    riot = tmp_path / "Riot Games/Metadata"
    riot_product(riot, "valorant.live")
    riot_product(riot, "league_of_legends.live")
    (riot / "Riot Client").mkdir()
    return {"steam": str(steam_root), "epic": str(epic), "riot": str(riot)}


def test_epic_manifests_and_riot_products(tmp_path):
    places = windows_pc(tmp_path)
    lib = G.Library()
    problems: list[str] = []
    G.read_epic_manifests(Path(places["epic"]), lib, problems)
    G.read_riot_metadata(Path(places["riot"]), lib, problems)
    assert [(o.launcher, o.id, o.name, o.fully_installed) for o in lib.others] == [
        ("epic", "Fortnite", "Fortnite", True), ("epic", "Sage", "Overcooked", False),
        ("riot", "league_of_legends.live", "league_of_legends.live", True), ("riot", "valorant.live", "valorant.live", True)]
    assert [p.rsplit("/", 1)[1] for p in problems] == ["A4.item: no AppName"]
    lib = G.Library()
    G.read_epic_manifests(tmp_path / "missing", lib, problems)                 # a launcher that is not installed: nothing, no problem
    G.read_riot_metadata(tmp_path / "missing", lib, problems)
    assert lib.others == [] and lib.other_sources == [] and len(problems) == 1


def precheck():
    import importlib.util
    spec = importlib.util.spec_from_file_location("check_windows_pc_games", REPO / "tools" / "check-windows-pc.py")
    pc = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(pc)
    return pc


def test_what_is_known_about_single_games_is_said():
    """KI-575: a closed part of an open game, an open part of a closed one, the copy from another store, and the Proton version that Valve chose."""
    e = {x["id"]: x for x in real_entries()}
    for mode in ("protected", "general", "unmarked", None):
        assert "Epic doesn't let Linux PCs into tournaments." in G.advice(e["fortnite"], mode, "epic").text
    assert "tournaments" in next(x for x in (REPO / "README.md").read_text(encoding="utf-8").splitlines() if "| Fortnite (" in x)
    closed = [x for x in e.values() if x.get("offline_play")]
    assert {"gta-online", "gta-v-legacy"} <= {x["id"] for x in closed}
    for x in closed:
        a = G.advice(x)
        assert a.headline == G.OFFLINE_ONLY and G.group_of(a.kind, a.headline) == "offline"
        assert f"Its {x['offline_play']} doesn't need {G.anti_cheat_names(x)[0]} and runs through Proton." in a.text and not a.text.endswith("Play it on Windows.")
    epic, steam, both = (G.advice(e["dead-by-daylight"], None, store).text for store in ("epic", "steam", None))
    assert "In September 2024, the copy from the Epic Games Store was reported as broken on Linux. Play the Steam copy." in epic and epic == both and "Epic" not in steam
    assert G.STEAM_VERSION in G.advice(e["the-crew-motorfest"], None, "ubisoft").text and G.STEAM_VERSION not in epic
    assert G.STEAM_VERSION not in G.advice(e["fortnite"], None, "epic").text                                                  # what is known about it is not from Steam
    for i in ("the-finals", "the-crew-motorfest"):
        assert "Valve chose Proton Experimental for it. If the game doesn't start, pick that version: in Steam, open the game's Properties > Compatibility." in G.advice(e[i], None, "steam").text
        assert "Proton Experimental" not in G.advice(e[i], None, "epic").text                                       # no other launcher has Steam's page
    rocket = {store: G.advice(e["rocket-league"], None, store).text for store in ("epic", "steam")}
    assert "GamingOnLinux played the copy from the Epic Games Store online on Linux" in rocket["epic"] and G.STEAM_VERSION not in rocket["epic"] and "Epic" not in rocket["steam"]
    crash = {i: G.when_it_closes(e[i], "steam") for i in e}
    assert {i for i, says in crash.items() if says} == {"fortnite", "counter-strike-2", "space-marine-2"} and "tournaments" not in crash["fortnite"][0]
    assert G.when_it_closes({"notes": [{"say": "Only Epic's.", "store": "epic", "on_crash": True}]}, "steam") == [] == G.when_it_closes({"notes": "x"}, "steam")
    assert G.when_it_closes(e["dead-by-daylight"], "epic") == G.when_it_closes(e["dead-by-daylight"], "epic", True) != [] == G.when_it_closes(e["fortnite"], "epic", True)
    for year in range(24, 28):                                                                                                  # the way players write it
        assert [x["id"] for x in G.find_entries(list(e.values()), f"madden {year}")] == [f"madden-nfl-{year}"]
    javelin = [x for x in e.values() if "javelin" in x["anti_cheat"]]
    assert len(javelin) >= 23 and all(G.advice(x).headline == "Needs Windows" for x in javelin)
    assert {1238840, 1238810, 2195250, 2669320, 4407750, 2140330, 2582560, 3230400, 2488620, 1849250, 1922560, 1262240, 1811260} <= {x["steam_appid"] for x in javelin}
    assert "Sober" not in G.advice(e["roblox"]).text and "D-482" in e["roblox"]["blocker"]
    for x in e.values():
        assert not re.search("SteamDeck|SteamOS=|GE-Proton", G.advice(x, "protected", "steam").text), x["id"]           # D-150


def test_the_windows_precheck_names_the_games_to_keep_on_windows(tmp_path):
    pc = precheck()
    rep = G.match(pc.read_games(windows_pc(tmp_path), tmp_path), real_entries(), None)
    lines, counts = pc.assess_games(rep)
    text = "\n".join(lines)
    assert lines[0] == "Keep Windows for these: their anti-cheat runs only on Windows:"
    order = ["Apex Legends (anti-cheat: Javelin)", "League of Legends", "VALORANT", "Keep Windows for these too", "Rainbow Six Siege X",
             "These have a Linux path that TGOS meets", "Fortnite (anti-cheat: Easy Anti-Cheat)", "ELDEN RING"]   # played first
    assert [text.index(x) for x in order] == sorted(text.index(x) for x in order), text
    assert "2 other installed game(s) are not on TGOS's list" in text and "start Windows from the PC's own boot menu" in text
    assert counts == {"read": True, "verified": 1, "open": 1, "pending": 1, "windows": 3, "unknown": 0, "not_listed": 2}   # finding 1
    assert not any(isinstance(v, str) for v in counts.values())                # the --json file gets no names


def test_the_windows_precheck_marks_a_launchers_name_as_a_name(tmp_path):
    places, pc = windows_pc(tmp_path), precheck()
    manifest(Path(places["steam"]), 730, "System Update Required")                # FACEIT's entry shows what Steam calls Counter-Strike 2
    lines, _counts = pc.assess_games(G.match(pc.read_games(places, tmp_path), real_entries(), None))
    assert [x for x in lines if x.endswith(', played through "System Update Required")')] and "System Update Required" not in "".join(lines).replace('"System Update Required"', "")


def test_the_windows_precheck_without_launchers_and_without_pyyaml(tmp_path, monkeypatch, capsys):
    pc = precheck()
    rep = G.match(pc.read_games({"steam": None, "epic": str(tmp_path / "no"), "riot": str(tmp_path / "no")}, tmp_path), real_entries())
    assert pc.assess_games(rep) == (["No list of installed games was found from Steam, the Epic Games Launcher and the Riot Client.", pc.READS_NOT], {"read": False})
    monkeypatch.setattr(pc.games, "load_game_list", lambda *a: (None, "", "PyYAML isn't installed; can't read the game list."))
    assert pc.print_games() is None
    assert "python -m pip install pyyaml" in capsys.readouterr().out          # the command of docs/install-and-recovery.md


def test_the_windows_precheck_reads_windows_style_library_paths_only_on_windows(tmp_path):
    root = steam(tmp_path)
    (root / "steamapps/libraryfolders.vdf").write_text('"libraryfolders"\n{\n"0"\n{\n"path" "C:\\\\Program Files (x86)\\\\Steam"\n}\n}\n')
    assert G.library_folders(root, [], tmp_path) == [root]                    # not an absolute path here: left out, no problem


def test_the_windows_precheck_prints_games_and_writes_only_counts(tmp_path, monkeypatch, capsys):
    from test_check_windows_pc import facts
    pc = precheck()
    places = windows_pc(tmp_path)
    monkeypatch.setattr(pc.sys, "platform", "win32")
    monkeypatch.setattr(pc, "collect", lambda: facts())
    monkeypatch.setattr(pc, "collect_games", lambda: places)
    out_file = tmp_path / "result.json"
    assert pc.main(["--json", str(out_file)]) == 0                             # the games never change the exit status
    out = capsys.readouterr().out
    assert "Your games (from the lists of Steam, the Epic Games Launcher and the Riot Client" in out and "    VALORANT (anti-cheat: Riot Vanguard)" in out
    saved = json.loads(out_file.read_text())
    assert saved[-1] == {"result": "INFO", "item": "Games", "counts": {"read": True, "verified": 1, "open": 1, "pending": 1, "windows": 3,
                                                                        "unknown": 0, "not_listed": 2}}
    assert "VALORANT" not in out_file.read_text() and "Stardew" not in out_file.read_text()
    assert pc.main(["--no-games"]) == 0 and "Your games" not in capsys.readouterr().out

    def boom():
        raise ModuleNotFoundError("No module named 'winreg'")
    monkeypatch.setattr(pc, "collect_games", boom)
    assert pc.main([]) == 0 and "Not checked: ModuleNotFoundError" in capsys.readouterr().out


# --- the second tester's findings (evidence/games/prover-2/FINDINGS.md) ----------------------------------------------------------------------
def test_p2_f2_json_that_nests_too_deep_is_a_problem_not_a_crash(tmp_path):
    f = tmp_path / ".config/heroic/legendaryConfig/legendary/installed.json"
    f.parent.mkdir(parents=True)
    f.write_text("[" * 100000)
    lib = G.read_library(tmp_path)
    assert lib.others == [] and len(lib.problems) == 1 and "not JSON" in lib.problems[0]
    epic = tmp_path / "Manifests"
    epic.mkdir()
    (epic / "deep.item").write_text("{\"a\":" * 100000)
    problems: list[str] = []
    G.read_epic_manifests(epic, lib, problems)
    assert len(problems) == 1 and "not JSON" in problems[0]


def test_p2_f3_the_precheck_names_no_user_folder_when_the_game_list_is_missing(monkeypatch, capsys, tmp_path):
    pc = precheck()
    monkeypatch.setattr(pc.games, "GAMES_CANDIDATES", (tmp_path / "home" / "someone" / "data/games/games.yaml",))
    monkeypatch.delenv("TGOS_GAMES_FILE", raising=False)
    assert pc.print_games() is None
    out = capsys.readouterr().out
    assert "Copy the folder data of this project next to src and tools." in out and "someone" not in out


def test_p2_f4_epic_add_ons_and_engine_plugins_are_no_games(tmp_path):
    epic = tmp_path / "Manifests"
    epic_item(epic, "A", AppName="Fortnite", DisplayName="Fortnite", AppCategories=["public", "games", "applications"])
    epic_item(epic, "B", AppName="ab12", MainGameAppName="Fortnite", DisplayName="A pack of Fortnite")
    epic_item(epic, "C", AppName="cd34", DisplayName="Some add-on", AppCategories=["public", "addons"])
    epic_item(epic, "D", AppName="ef56", DisplayName="A launchable add-on", AppCategories=["addons", "addons/launchable"])
    epic_item(epic, "E", AppName="gh78", DisplayName="An engine plugin", AppCategories=["plugins", "engine"])
    epic_item(epic, "F", AppName="ij90", DisplayName="Another plugin", CompatibleApps=["UE_5.3", "UE_5.4"])
    epic_item(epic, "G", AppName="Sage", MainGameAppName="Sage", DisplayName="Overcooked")
    lib = G.Library()
    G.read_epic_manifests(epic, lib, [])
    assert [o.name for o in lib.others] == ["Fortnite", "A launchable add-on", "Overcooked"]


def test_p2_f5_other_launchers_are_capped_once_and_quickly(tmp_path, monkeypatch):
    monkeypatch.setattr(G, "MAX_OTHER", 3)
    lib, problems = G.Library(), []
    for i in range(6):
        G._add_other(lib, G.OtherApp("epic", f"g{i % 5}", f"G{i}"), problems)
    assert [o.id for o in lib.others] == ["g0", "g1", "g2"] and len(problems) == 1 and "only the first 3" in problems[0]
    assert "_other_keys" not in G.asdict(lib)                                   # the --json output keeps its fields


def test_p2_f6_the_precheck_prints_names_the_console_cannot_show(monkeypatch):
    import io
    pc = precheck()
    out, err = (io.TextIOWrapper(io.BytesIO(), encoding="cp1252") for _ in range(2))   # a redirected console on Windows
    monkeypatch.setattr(pc.sys, "stdout", out)
    monkeypatch.setattr(pc.sys, "stderr", err)
    monkeypatch.setattr(pc.sys, "platform", "linux")
    assert pc.main([]) == 2 and out.errors == err.errors == "replace"
    print("\u30a8\u30eb\u30c7\u30f3\u30ea\u30f3\u30b0 ELDEN RING", file=out)             # would raise UnicodeEncodeError before
    out.flush()
    assert out.buffer.getvalue() == b"??????? ELDEN RING\n"


def test_p2_f7_fortnite_from_heroic_names_epics_own_way(tmp_path):
    legendary(tmp_path, Fortnite="Fortnite")
    (m,) = G.match(G.read_library(tmp_path), real_entries(), "protected").listed
    assert m.advice.kind == "verified" and m.advice.text.endswith(G.not_epics_way("heroic"))
    windows = tmp_path / "win"
    epic_item(windows / "Manifests", "A", AppName="Fortnite", DisplayName="Fortnite")
    lib = G.Library()
    G.read_epic_manifests(windows / "Manifests", lib, [])
    (m,) = G.match(lib, real_entries(), "protected").listed
    assert "Use that one" not in m.advice.text                                   # the Epic Games Launcher itself: no such note


def test_p2_f8_old_copies_test_versions_and_old_steam_folders(tmp_path):
    legendary(tmp_path, ".config/legendary/installed.json", gone=("Fortnite",), Fortnite="Fortnite")   # left behind after Heroic moved it
    (m,) = G.match(G.read_library(tmp_path), real_entries()).listed
    assert m.fully_installed is False
    lib = G.Library()
    riot = tmp_path / "Riot Games/Metadata"
    riot_product(riot, "league_of_legends.pbe")
    G.read_riot_metadata(riot, lib, [])
    rep = G.match(lib, real_entries())
    assert [(m.id, m.launcher_id) for m in rep.listed] == [("league-of-legends", "league_of_legends.pbe")] and rep.not_listed == []
    pc = precheck()
    old = tmp_path / "Old Steam"
    old.mkdir()                                                                  # the registry still names it; no steamapps in it
    rep = G.match(pc.read_games({"steam": str(old), "epic": None, "riot": None}, tmp_path), real_entries())
    assert not rep.steam_found and not rep.found


def test_p2_f10_home_with_backslashes_and_windows_paths(tmp_path):
    from pathlib import PureWindowsPath
    assert G._tilde("C:\\Users\\x\\Steam and C:\\Users\\x/Steam", PureWindowsPath("C:\\Users\\x")) == "~\\Steam and ~/Steam"
    if os.name != "nt":
        return
    root = steam(tmp_path)                                                        # only on Windows is C:\... an absolute path
    library_file(root, Path("D:\\SteamLibrary"))
    assert Path("D:\\SteamLibrary") in G.library_folders(root, [], tmp_path)


def test_no_text_says_that_no_match_was_recorded_once_one_was():
    """Release review of 0.1.8: the dashboard's default note and the test-environment list still said so after E-122."""
    from tgos.dashboard.model import LibraryView
    yaml = pytest.importorskip("yaml")
    assert G.NO_MATCH_YET not in LibraryView().note
    conclusion = yaml.safe_load((REPO / "data/games/anticheat-test-environments.yaml").read_text(encoding="utf-8"))["conclusion"]
    assert "E-122" in conclusion and "no record of the run" not in conclusion


def test_the_played_through_tooltip_is_a_whole_sentence():
    text = (REPO / "src/tgos/dashboard/app.py").read_text(encoding="utf-8")
    assert "this way of playing is not\"" not in text and "It has no entry of its own there.\"" in text


# --- what publishers said about Secure Boot, a TPM or attestation (the list's trust_signals; E-107, D-095, D-096) ----------------------------
FORBIDDEN_WORDS = ("playable", "supported", "works on", "compatible")
GOOD = {"kind": "required_on_windows", "signals": ["secure_boot", "tpm"], "said": "'Both are required'", "by": "A publisher",
        "date": "2026-01-02", "source": "https://example.org/req"}


def test_publisher_statements_are_read_as_the_list_holds_them_and_change_no_advice():
    entries = real_entries()
    by_id = {e["id"]: e for e in entries}
    for e in entries:
        got = G.trust_statements(e)
        assert len(got) == len(e.get("trust_signals") or []), e["id"]          # the real list has no malformed statement
        bare = {k: v for k, v in e.items() if k != "trust_signals"}
        assert G.advice(e) == G.advice(bare) and G.advice(e, "general") == G.advice(bare, "general")
        for t, raw in zip(got, e.get("trust_signals") or []):
            assert (t.kind, t.signals, t.said, t.by, t.source) == (raw["kind"], raw["signals"], raw["said"], raw["by"], raw["source"])
            assert t.date == raw["date"].isoformat() and t.label == G.TRUST_KINDS[t.kind]
            assert not any(w in t.meaning.lower() for w in FORBIDDEN_WORDS)
    riot = G.trust_statements(by_id["valorant"])
    assert [t.kind for t in riot] == ["said_missing_on_linux", "required_on_windows"]
    assert "No verifier of Riot Games checks a TGOS PC" in riot[0].meaning and "attest boot state" in riot[0].said
    assert "not which kernel modules were loaded" in riot[0].meaning              # TGOS does not attest them (VAN-1, TGOS-IMA-1)
    assert "names no such requirement for Linux" in riot[1].meaning
    assert "ujust tgos-status" in G.trust_statements(by_id["fortnite"])[0].meaning


@pytest.mark.parametrize("bad", [
    {"kind": "wanted"}, {"kind": ["required_on_windows"]}, {"signals": "tpm"}, {"signals": []}, {"signals": [["tpm"]]},
    {"signals": ["hvci"]}, {"said": " "}, {"said": None}, {"by": 5}, {"source": "evidence/x.md"}, {"source": None},
    {"date": "yesterday"}, {"date": 2026}, {"date": None},
])
def test_a_malformed_statement_is_left_out(bad):
    e = entry(trust_signals=[dict(GOOD, **bad), GOOD])
    got = G.trust_statements(e)
    assert [t.source for t in got] == [GOOD["source"]] and got[0].date == "2026-01-02"
    assert G.trust_statements(entry(trust_signals="Secure Boot")) == [] and G.trust_statements(entry(trust_signals=[None, 3])) == []
    long = G.trust_statements(entry(trust_signals=[dict(GOOD, said="x" * 5000, signals=["tpm", "tpm"])]))[0]
    assert long.said == "x" * G.MAX_STATEMENT + "..." and long.signals == ["tpm"]


@pytest.mark.parametrize("source", ["https://example.org/a b", "https://example.org/\x1b[2J", "https://example.org/\nfake line",
                                    "https://example.org/\u202e", "https://" + "a" * 400, "javascript:alert(1)"])
def test_a_statement_from_another_list_cannot_reach_the_terminal_with_control_characters(source):
    """Review finding 1: a list given with --games is not TGOS's; its words are printed, so escape sequences must not survive."""
    bad = dict(GOOD, said="'x'\x1b]0;title\x07 \x1b[31mred\r\nFake: line", by="A\x1b[2Jpublisher",
               source=source.encode().decode("unicode_escape"))
    assert G.trust_statements(entry(trust_signals=[bad])) == []
    t = G.trust_statements(entry(publisher="P\x1b[31m", trust_signals=[dict(bad, source=GOOD["source"])]))[0]
    assert not any(ord(c) < 32 or 0x7f <= ord(c) <= 0x9f for c in t.said + t.by + t.meaning)
    assert "Fake: line" in t.said and t.by == "A [2Jpublisher"         # the escape character is gone; what is left is printable text


def test_a_statement_date_is_a_day():
    import datetime as dt
    t = G.trust_statements(entry(trust_signals=[dict(GOOD, date=dt.datetime(2026, 1, 2, 10, 0))]))[0]
    assert t.date == "2026-01-02"
    assert G.trust_statements(entry(trust_signals=[dict(GOOD, date="２０２６-01-02")])) == []    # full-width digits are not a date


def test_cli_shows_publisher_statements_and_points_to_tgos_status(user, capsys, tmp_path):
    root = steam(tmp_path)
    manifest(root, 1172470, "Apex Legends")
    manifest(root, 2807960, "Battlefield 6")
    rc, out, _ = run(capsys, "--home", str(tmp_path))
    assert rc == 0 and "Publisher on attestation: says Linux lacks it (Apex Legends anti-cheat team" in out
    assert "Publisher on Secure Boot, TPM 2.0: requires it on Windows (Electronic Arts, 2025-08-04)" in out
    assert G.SEE_STATUS in out and "https://www.ea.com/" not in out                       # the words and the source only with --details
    assert "the list's reading (tgos games --details gives their words and the source)." in out
    rc, out, _ = run(capsys, "--home", str(tmp_path), "--details")
    assert "the list's reading. " in out and "--details gives" not in out
    assert "Source: https://www.ea.com/games/battlefield/battlefield-6/news/secure-boot-information" in out
    assert "'Secure Boot is a requirement to play Battlefield 6 on PC'" in out
    rc, out, _ = run(capsys, "--home", str(tmp_path), "--json", "--all")
    d = json.loads(out)
    apex = next(m for m in d["listed"] if m["id"] == "apex-legends")
    assert [t["kind"] for t in apex["trust"]] == ["said_missing_on_linux"] and apex["trust"][0]["date"] == "2024-10-31"
    assert sum(bool(a["trust"]) for a in d["all"]) == sum(bool(e.get("trust_signals")) for e in real_entries()) == 15
    other = tmp_path / "other"
    manifest(steam(other), 1245620, "ELDEN RING")
    rc, out, _ = run(capsys, "--home", str(other))
    assert rc == 0 and "Publisher on" not in out and G.SEE_STATUS not in out


def _status_with(**statuses):
    """The lab capture of a Protected Gaming Mode boot (VIRTUAL), with some checks set to other results."""
    st = json.loads((REPO / "tests/fixtures/status-dash-fc45-protected-attested.json").read_text())
    for c in st["checks"]:
        if c["id"] in statuses:
            c["status"] = statuses[c["id"]]
    return st


def test_dashboard_shows_each_statement_next_to_this_pcs_checks(tmp_path):
    root = steam(tmp_path)
    manifest(root, 1172470, "Apex Legends")
    gv = dashboard(G.read_library(tmp_path), status=_status_with()).games
    val = next(g for g in gv.items if g.id == "valorant")
    missing, windows = val.trust
    assert (missing.kind, missing.this_pc_checks, windows.kind, windows.this_pc_checks) == \
        ("said_missing_on_linux", ["MB-1", "MB-2"], "required_on_windows", ["SB-1", "TPM-1"])
    assert "SB-1 UEFI Secure Boot enabled: PASS" in windows.this_pc and "TPM-1 TPM 2.0 present" in windows.this_pc
    assert "no current attestation by the verifier configured for TGOS" in missing.this_pc and "not one of the publisher's" not in missing.this_pc
    # the lab's VM: a virtual TPM is never green (KI-42), and the text says why
    assert windows.this_pc_status == "warn" and "virtual machine" in windows.this_pc
    assert "the platform readiness above" in next(g for g in gv.items if g.id == "fortnite").trust[0].meaning
    from tgos.dashboard.model import Inputs as _In
    stale = build_model(_In(status=_status_with(), status_source="helper", games=G.load_game_list(str(REAL_LIST))[0], games_path="g",
                            library=G.read_library(tmp_path), now=1796300000.0, local_boot_id="another-boot"))
    assert stale.source.stale and "may be out of date" in next(g for g in stale.games.items if g.id == "valorant").trust[1].this_pc
    failing = dashboard(G.read_library(tmp_path), status=_status_with(**{"SB-1": "fail"})).games
    assert next(g for g in failing.items if g.id == "valorant").trust[1].this_pc_status == "fail"
    none = dashboard(G.read_library(tmp_path)).games
    t = next(g for g in none.items if g.id == "apex-legends").trust[0]
    assert t.this_pc_status == "unknown" and t.this_pc.startswith("Not measured on this PC yet")
    listed = {e["id"]: e for e in real_entries()}
    for g in gv.items:
        assert [x.kind for x in g.trust] == [x.kind for x in G.trust_statements(listed[g.id])]
        for x in g.trust:
            assert not any(w in (x.this_pc + x.meaning).lower() for w in FORBIDDEN_WORDS), g.id


def test_this_pc_is_green_only_on_a_physical_pc_measured_by_the_root_helper():
    from tgos.dashboard import model as M
    row = lambda cid, st: M.CheckRow(cid, cid + " title", st, M.STATUS_LABEL[st], st, "measured", "measured", "", "local", "", "", "", "", False)  # noqa: E731
    by = {c: row(c, "pass") for c in ("SB-1", "TPM-1", "MB-1", "MB-2")}
    att = M.AttestationView(False, False, "unknown", "", "not-checked", "")
    real = M.PlatformView(False, "none", "")
    sb_tpm = ["secure_boot", "tpm"]
    assert M.trust_on_this_pc(sb_tpm, by, att, real, False)[1] == "pass"
    assert M.trust_on_this_pc(sb_tpm, by, att, real, True)[1] == "warn"                    # a status file, not this machine
    assert M.trust_on_this_pc(sb_tpm, by, att, M.PlatformView(True, "kvm", ""), False)[1] == "warn"
    unknown_vm = M.trust_on_this_pc(sb_tpm, by, att, M.PlatformView(None, "", ""), False)      # review finding 2: VIRT-1 missing
    assert unknown_vm[1] == "warn" and "not known (VIRT-1)" in unknown_vm[0]
    stale = M.trust_on_this_pc(sb_tpm, by, att, real, False, stale=True)                     # review finding 3
    assert stale[1] == "warn" and "may be out of date" in stale[0]
    assert M.trust_on_this_pc(["secure_boot"], dict(by, **{"SB-1": row("SB-1", "unknown")}), att, real, False)[1] == "unknown"
    assert M.trust_on_this_pc(["secure_boot"], dict(by, **{"SB-1": row("SB-1", "n/a")}), att, real, False)[1] == "unknown"
    assert M.trust_on_this_pc(["tpm"], {"SB-1": by["SB-1"]}, att, real, False)[1] == "unknown"   # TPM-1 not in the data
    # review finding 4: the measured-boot checks alone are this PC's own word; attestation needs a current result that says met
    alone = M.trust_on_this_pc(["attestation"], by, att, real, False)
    assert alone[1] == "unknown" and "nobody outside this PC has checked them" in alone[0]
    met = M.AttestationView(True, True, "pass", "MET - physical TPM", "valid", "", verifier_name="lab-verifier", current=True)
    text, st, _ = M.trust_on_this_pc(["attestation"], by, met, real, False)
    assert st == "pass" and "The verifier configured for TGOS (lab-verifier), not one of the publisher's, checked this boot: MET - physical TPM" in text
    not_met = M.AttestationView(True, True, "fail", "NOT MET - failing SB-2", "valid", "", verifier_name="lab-verifier", current=True)
    assert M.trust_on_this_pc(["attestation"], by, not_met, real, False)[1] == "fail"
    virtual = M.AttestationView(True, True, "warn", "MET ON VIRTUAL TPM", "valid", "", verifier_name="lab-verifier", current=True)
    assert M.trust_on_this_pc(["attestation"], by, virtual, real, False)[1] == "warn"


def test_the_dashboard_renders_the_publisher_and_this_pc_rows():
    text = (REPO / "src/tgos/dashboard/app.py").read_text(encoding="utf-8")
    assert 'f"Publisher on {' in text and 'f"This PC, for {' in text and "t.this_pc_status" in text


# --- titles that run only on Valve's SteamOS (D-150), and looking one game up (--find) ---------------------------------------------------------
STEAMOS = {"seen": "x", "by": "y", "date": "2025-07-02", "source": "https://example.org/"}


def test_a_steamos_only_title_is_pending_and_says_so_plainly():
    a = G.advice(entry(status="pending_publisher_authorization", ac=("ace",), steamos_only=STEAMOS), "protected")
    assert (a.kind, a.headline) == ("pending", G.STEAMOS_ONLY)
    assert "only on Valve's SteamOS" in a.text and "such as TGOS" in a.text and "Play it on Windows" in a.text
    # the field speaks only for a pending title, and only when it is what the list's schema says
    for e in (entry(status="pending_publisher_authorization"), entry(status="pending_publisher_authorization", steamos_only="yes")):
        assert G.advice(e).headline == "No Linux path yet"
    for status, kind in (("platform_requirements_satisfied", "open"), ("blocked_proprietary_os_dependency", "windows"), ("not_tested", "unknown")):
        a = G.advice(entry(status=status, steamos_only=STEAMOS))
        assert a.kind == kind and a.headline != G.STEAMOS_ONLY, status


def test_no_advice_tells_a_player_to_pretend_to_be_steamos():
    """CONTRIBUTING.md, rule 1: nothing that tells an anti-cheat something false about the PC. That such settings exist is said as a reason (D-150); no text
    of the list, the advice or the matrix spells one out. The sources' addresses are left out: they are other people's pages."""
    trick = re.compile(r"steam(os|deck)\s*=\s*1|%command%|dw-?proton", re.I)
    for e in real_entries():
        for text in (G.advice(e).text, str(e.get("blocker") or ""), str((e.get("steamos_only") or {}).get("seen") or "")):
            assert not trick.search(text), e["id"]
    matrix = (REPO / "docs/game-compatibility-matrix.md").read_text(encoding="utf-8")
    assert "Wuthering Waves" in matrix and not trick.search(re.sub(r"https?://[^\s>)]+", "", matrix))


def test_the_dashboard_names_the_steamos_only_titles():
    data = {"schema": "tgos-games/1", "profiles": {"proton-runtime": {"title": "t", "checks": []}}, "games": [
        entry("only", status="pending_publisher_authorization", steamos_only=STEAMOS), entry("not-yet", status="pending_publisher_authorization")]}
    only, not_yet = build_model(Inputs(status=None, games=data, games_path="g", now=1796300000.0)).games.items
    assert only.publisher_status_label.endswith("on Linux it runs only on Valve's SteamOS") and only.advice_headline == "SteamOS only"
    data["games"] = [entry("open", steamos_only=STEAMOS)]          # the validator refuses this list; the dashboard still must not say so of an open title
    assert "SteamOS" not in build_model(Inputs(status=None, games=data, games_path="g", now=1796300000.0)).games.items[0].publisher_status_label
    assert not_yet.publisher_status_label.endswith("Linux not enabled by the publisher") and only.publisher_status_kind == not_yet.publisher_status_kind


@pytest.mark.parametrize("text, ids", [
    ("tokon", {"marvel-tokon"}), ("TŌKON", {"marvel-tokon"}), ("pubg battle", {"pubg-battlegrounds"}), ("7 days", {"7-days-to-die"}),
    ("krafton", {"pubg-battlegrounds"}), ("riot vanguard", {"valorant", "league-of-legends", "teamfight-tactics"}), ("no such game", set()),
    ("nte", {"neverness-to-everness"}), ("ironshield", {"dark-and-darker"}), ("counterstrike", {"counter-strike-2", "counter-strike-2-faceit"}),
    ("faceit", {"counter-strike-2-faceit"}), ("ironmace", {"dark-and-darker"}), ("gta v", {"gta-online", "gta-v-legacy"}), ("CS:GO", {"counter-strike-2"}),
    ("overwatch 2", {"overwatch"}), ("ea fc", {f"ea-sports-fc-{x}" for x in ("24", "25", "26", "27", "27-lite")}), ("", set()), ("...", set()), ("\x1b[2J", set())])
def test_find_looks_in_titles_publishers_and_anti_cheats(text, ids):
    assert {e["id"] for e in G.find_entries(real_entries(), text)} == ids


def test_cli_find_says_what_an_unknown_game_means(user, capsys):
    rc, out, _ = run(capsys, "--find", "mecha")
    assert rc == 0 and out.startswith("[SteamOS only] Mecha BREAK, anti-cheat: Anti-Cheat Expert\n") and G.NOT_A_PROMISE in out and "Why:" not in out
    rc, out, _ = run(capsys, "--find", "battlefield 6", "--details")
    assert rc == 0 and "Why: EA Javelin Anticheat" in out and "'Secure Boot is a requirement to play Battlefield 6 on PC'" in out
    rc, out, _ = run(capsys, "--find", "no\x1b[31m game")
    assert rc == 1 and "Try the full title" in out and "https://www.protondb.com" in out and "\x1b" not in out
    rc, out, _ = run(capsys, "--find", "fortnite", "--json")
    d = json.loads(out)
    assert rc == 0 and d["format"] == G.FOUND_FORMAT and [g["id"] for g in d["found"]] == ["fortnite"] and d["found"][0]["advice"]["kind"] == "verified"


def write_list(tmp_path, *games):
    p = tmp_path / "list.yaml"
    p.write_text(yaml.safe_dump({"schema": "tgos-games/1", "games": list(games)}, allow_unicode=True), encoding="utf-8")
    return str(p)


def test_find_folds_accents_sorts_by_title_and_reads_only_lists():
    games = [entry("b", title="Zorn"), entry("a", title="Ōkami", aliases=["zorro"]), entry("c", title="zoo", aliases="zorn", ac=("ace",))]
    assert [e["id"] for e in G.find_entries(games, "okami")] == ["a"] and G.find_entries(games, "kami") == []         # an accent does not start a word
    assert [e["id"] for e in G.find_entries(games, "zo")] == ["c", "b", "a"]
    assert [e["id"] for e in G.find_entries(games, "zorn")] == ["b"]


def test_a_hostile_list_cannot_steer_the_terminal_through_find(user, capsys, tmp_path):
    esc = "\x1b]0;x\x07\u202e"
    bad = entry("evil", title=f"Evil{esc} game", status="pending_publisher_authorization", ac=(f"ac{esc}",), publisher=f"P{esc}", blocker=f"why{esc} not",
                last_reviewed=f"now{esc}")
    path = write_list(tmp_path, bad, {"title": f"no id{esc}"})
    for flags in ((), ("--details",), ("--json",)):
        rc, out, err = run(capsys, "--find", "evil", "--games", path, *flags)
        assert rc == 0 and "Evil" in out and not re.search(r"[\x00-\x09\x0b-\x1f\x7f-\x9f\u202a-\u202e]", out + err), (flags, out)
    assert "Why: why" in run(capsys, "--find", "evil", "--games", path, "--details")[1]


def test_find_names_the_entries_it_could_not_read(user, capsys, tmp_path):
    path = write_list(tmp_path, entry("a", title="Alpha"), {"title": "Beta"})
    rc, out, _ = run(capsys, "--find", "beta", "--games", path)
    assert rc == 1 and "Couldn't read: game entry #2 has no id or title; left out" in out
    assert json.loads(run(capsys, "--find", "beta", "--games", path, "--json")[1])["problems"] == ["game entry #2 has no id or title; left out"]


def test_json_output_survives_a_yaml_date_where_a_number_belongs(user, capsys, tmp_path):
    path = write_list(tmp_path, entry("a", title="Alpha", steam_appid=dt.date(2026, 12, 22)), entry("b", title="Beta", steam_appid=7))
    d = json.loads(run(capsys, "--find", "alpha", "--games", path, "--json")[1])
    assert d["found"][0]["steam_appid"] is None
    assert json.loads(run(capsys, "--find", "beta", "--games", path, "--json")[1])["found"][0]["steam_appid"] == 7


def test_an_installed_steamos_only_game_is_marked_among_the_pending_ones(user, capsys, tmp_path):
    root = steam(tmp_path)
    manifest(root, 3513350, "Wuthering Waves")
    manifest(root, 252490, "Rust")
    out = run(capsys, "--home", str(tmp_path))[1]
    assert "Wuthering Waves, anti-cheat: Anti-Cheat Expert  [SteamOS only]\n" in out and "Rust, anti-cheat: Easy Anti-Cheat\n" in out


def test_the_windows_precheck_says_that_steamos_only_games_stay_on_windows():
    pc = precheck()
    heading = next(h for kinds, h in pc.GAME_GROUPS if kinds == ("pending",))
    assert "or only for Valve's SteamOS" in heading and heading.startswith("Keep Windows for these too")
