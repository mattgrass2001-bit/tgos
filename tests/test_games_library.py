"""`tgos games` and the dashboard's "Your games on this PC" (src/tgos/games.py, decision D-045).

The Steam trees below are written by the tests in the layout and format that Steam uses (libraryfolders.vdf in the 2021 format with "path"
entries and in the older one where the value is the path; appmanifest_<id>.acf with AppState). No real Steam library was read (UNIT)."""
from __future__ import annotations

import json
import os
import re
from pathlib import Path

import pytest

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
    with pytest.raises(G.VdfError, match="cannot open"):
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
    assert lib.problems == [f"{gone}: the library is named by Steam but not there (a disk that is not mounted?)"]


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
    assert problems == ["a: steam_appid '12x' is not a number; left out", "b: steam_appid True is not a number; left out"]


@pytest.mark.parametrize("status, profile, kind, words", [
    ("fully_verified", "proton-runtime", "verified", "whole match"),
    ("platform_requirements_satisfied", "proton-runtime", "open", "runs through Proton"),
    ("platform_requirements_satisfied", "native-linux", "open", "Linux version"),
    ("platform_requirements_satisfied", "eac-linux-v2", "open", "Protected Gaming Mode"),
    ("pending_publisher_authorization", "eac-linux-v2", "pending", "Play it on Windows"),
    ("blocked_proprietary_os_dependency", None, "windows", "Play it on Windows"),
    ("not_tested", "proton-runtime", "unknown", "makes no claim"),
    ("something_new", "proton-runtime", "unknown", "makes no claim"),
    (None, None, "unknown", "makes no claim"),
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
    assert not banned.search(G.NOT_A_PROMISE.replace("no promise", ""))


def test_every_status_of_the_real_list_has_a_kind_and_every_anti_cheat_a_name():
    for e in real_entries():
        assert e["status"] in G.KIND_BY_STATUS, e["id"]
        for ac in e["anti_cheat"]:
            assert ac.lower() in G.ANTI_CHEAT_NAMES, (e["id"], ac)


# --- tgos games --------------------------------------------------------------------------------------------------------------------------------
@pytest.fixture
def user(monkeypatch):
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
    assert rc == 1 and "No Steam library was found" in out and "tgos games --all" in out and "Fortnite" not in out
    rc, out, _ = run(capsys, "--home", str(tmp_path), "--all")
    assert rc == 1 and "[Linux path open] Fortnite, anti-cheat: Easy Anti-Cheat, BattlEye" in out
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
    assert faceit.played_through == "Counter-Strike 2" and not apex.played_through
    lib = gv.library
    assert lib.read and lib.steam_found and lib.installed == ["counter-strike-2", "apex-legends", "counter-strike-2-faceit"]
    # FACEIT is a way of playing Counter-Strike 2, not a third installed game (prover finding 4)
    assert lib.games_listed == 2 and lib.not_listed == ["Stardew Valley"]
    assert lib.message == "2 of your 3 installed Steam games are on TGOS's list of games with an anti-cheat."
    # the rest keep the list's order
    rest = [g.id for g in gv.items if not g.on_this_pc]
    assert rest == [e["id"] for e in real_entries() if e["id"] not in ("counter-strike-2", "apex-legends", "counter-strike-2-faceit")]


def test_dashboard_without_a_library_or_without_steam(tmp_path):
    gv = dashboard(None).games
    assert not gv.library.read and not any(g.on_this_pc for g in gv.items) and gv.items[0].id == "fortnite"
    assert all(g.advice_headline for g in gv.items)
    gv = dashboard(G.read_library(tmp_path)).games
    assert gv.library.read and not gv.library.steam_found and "No Steam library was found" in gv.library.message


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


# --- ujust tgos-games ----------------------------------------------------------------------------------------------------------------------------
RECIPE_CASES = [("", 0, "games", 0), ("", 1, "games", 0), ("all", 1, "games --all", 0), ("details", 0, "games --details", 0),
                ("", 2, "games", 2), ("--json; touch pwned", 0, None, 2), ("x$(touch pwned)", 0, None, 2), ("it's `touch pwned`", 0, None, 2)]


@pytest.mark.parametrize("what, rc, argv, recipe", RECIPE_CASES)
def test_the_games_recipe(tmp_path, what, rc, argv, recipe):
    """No password (no pkexec), only the words it knows, a word is never run as code, and "no Steam library" (exit 1) is no failure of the
    recipe. just's quote() is modelled with shlex.quote (both wrap in single quotes); test_the_games_recipe_with_just runs the real just."""
    import shlex
    import stat
    import subprocess
    text = (REPO / "image/files/usr/share/ublue-os/just/60-custom.just").read_text(encoding="utf-8")
    body = text.split('\ntgos-games WHAT="":\n', 1)[1].split("\n\n", 1)[0]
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
    assert r.stdout.strip() == (argv if argv else "usage: ujust tgos-games [all|details]")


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
    assert r.stdout.strip() == (argv if argv else "usage: ujust tgos-games [all|details]")


# --- the independent prover's findings (evidence/games/prover/PROVER.md) ------------------------------------------------------------------------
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
    assert lib.apps == [] and lib.problems == ["~/.local/share/Steam/steamapps/appmanifest_1245620.acf: cannot read: Input/output error"]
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
    monkeypatch.setattr(G, "read_library", lambda home: gate.wait(5) or G.Library())
    t0 = _time.monotonic()
    lib, note = sources.read_library_in_time("/nowhere", seconds=0.2)
    assert lib is None and "took longer than 0.2 s" in note and _time.monotonic() - t0 < 2
    gate.set()

    def boom(home):
        raise ValueError("x" * 10000)
    monkeypatch.setattr(G, "read_library", boom)
    lib, note = sources.read_library_in_time("/nowhere")
    assert lib is None and note.startswith("Your game libraries could not be read: ValueError: xxx") and len(note) < 400


def test_f6_advice_says_only_what_the_list_says():
    by = {e["id"]: e for e in real_entries()}
    fortnite = G.advice(by["fortnite"], "protected").text
    assert "Easy Anti-Cheat Linux v2" in fortnite and "BattlEye" not in fortnite
    finals = G.advice(by["the-finals"], "protected").text
    assert "Denuvo" not in finals
    assert "missing or disagree" in G.advice(entry(status="not_tested")).text
    assert "not Protected Gaming Mode" in G.advice(by["fortnite"], "unmarked").text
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
