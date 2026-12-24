"""tools/launcher-news.py: do today's Steam, Epic's launcher and Heroic still write their logs in the form that TGOS reads (E-813, E-802)?"""
import hashlib
import http.client
import importlib.util
import io
import json
import os
import shutil
import subprocess
import zipfile
import zlib
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("launcher_news", REPO / "tools/launcher-news.py")
ln = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ln)

# As they stand in Steam's library of 2026-12-24 (client version 1792618285), beside others like them.
SENTENCES = ("Game %s going away; no longer tracking PID %d", 'AppID %s adding PID %d as a tracked process "%s"', "AppID %s adding PID %d as a tracked process", "AppID %s no longer tracking PID %d, exit code %d",
             "Remove %d from running list\n", "Remove %d from running list(pid)\n", "AppID %s PID %u was launched outside Steam, using container PID %u as root\n", "gameprocess_log")
UNIT = "app-steam-app%s-%d.scope"
WORDS = "".join(x for marks in ln.WORDS.values() for x in marks)


def package(tmp_path, change=lambda x: x, unit=UNIT) -> Path:
    p = tmp_path / "bins.zip"
    with zipfile.ZipFile(p, "w") as z:
        z.writestr("ubuntu12_32/steamclient.so", b"\x7fELF" + b"\0" * 9 + "\0".join(change(x) for x in SENTENCES).encode() + b"\0rest\0")
        z.writestr("ubuntu12_32/steam-launch-wrapper", b"\x7fELF\0unix:path=%s\0" + unit.encode() + b"\0")
        z.writestr("linux64/steamclient.so.txt", b"")
    return p


def test_steam_as_it_is(tmp_path):
    assert ln.steam(package(tmp_path)) == []


@pytest.mark.parametrize("old,new,part", [
    ("as a tracked process \"", "as a process \"", "adding PID"), ("AppID %s adding", "App %s: adding", "adding PID"), ("AppID %s adding PID %d", "AppID %s (%d) adding PID %d", "adding PID"), ("a tracked process\0", "a tracked process, from /proc/%d", "further processes"),
    (", exit code %d", ", result %d", "exit code"), ("exit code %d", "exit code 0x%s", "exit code"), ("Remove %d from running list\n", "%d has ended\n", "from running list"),
    ("Remove %d from", "Remove app %d from", "from running list"), ("was launched outside Steam", "was started elsewhere", "launched outside"), ("gameprocess_log", "games_log", "gameprocess_log"),
])
def test_a_changed_sentence_of_steams_is_found(tmp_path, old, new, part):
    said = ln.steam(package(tmp_path, lambda x: (x + "\0").replace(old, new).rstrip("\0")))
    assert said and all(part in x or "further processes" in x for x in said) and any(part in x for x in said), said


def test_another_name_for_the_units_is_found(tmp_path):
    assert ln.steam(package(tmp_path, unit="app-steam-%s-%d.scope")) == ["Steam: the unit of a game has another name than app-steam-app<number>-<number>.scope"]


def test_the_words_of_epics_launcher(tmp_path):
    f = tmp_path / "EpicGamesLauncher"
    f.write_bytes(b"\x7fELF" + WORDS.encode())
    assert ln.epic(f) == []
    f.write_bytes(b"\x7fELF" + WORDS.replace("Spawning game process", "Launching the game").replace("IommuDisabled", "Iommu").encode())
    assert ln.epic(f) == ["Epic's launcher: the start of a game: missing in the program: 'Spawning game process'", "Epic's launcher: the names of what Easy Anti-Cheat needs: missing in the program: 'IommuDisabled'"]


@pytest.mark.skipif(not (shutil.which("mksquashfs") and shutil.which("unsquashfs")), reason="squashfs-tools are not installed")
def test_the_program_comes_out_of_the_appimage(tmp_path):
    root = tmp_path / "in/usr/bin"
    root.mkdir(parents=True)
    (root / "EpicGamesLauncher").write_bytes(WORDS.encode() * 50)
    (root / "xdg-open").write_text("#!/bin/sh")
    subprocess.run(["mksquashfs", str(tmp_path / "in"), str(tmp_path / "fs"), "-quiet", "-no-progress", "-processors", "1"], check=True, stdout=subprocess.DEVNULL)
    (tmp_path / "x.AppImage").write_bytes(b"\x7fELF" + b"hsqs" * 9 + b"\0" * 4096 + (tmp_path / "fs").read_bytes())           # the word stands in the small program in front of it too
    assert ln.program(tmp_path / "x.AppImage", tmp_path).name == "EpicGamesLauncher"
    assert ln.main(["--epic", str(tmp_path / "x.AppImage"), "--steam", str(package(tmp_path)), "--heroic", str(heroics(tmp_path))]) == 0


# As it stands in Heroic 2.22.4 of Flathub.
HEROIC = """
    relativeFilePath = path.join("games", `${appName}_${runner}`, type2);
  return path.join(stateHome, "Heroic", "logs");
        logDebug(`Logging to file(s) ${this.logFilePath}`, LogPrefix.Backend);
    await this.writeString("============= End of log =============");
        `Wine version ${gameSettings.wineVersion.name} is not valid, trying another one.`,
  await logWriter.logInfo(["Launching", `"${gameInfo.title}" (${gameInfo.runner})`]);
  await logWriter.logInfo(["Native?", native]);
    await logWriter.logInfo(["Managed by a third-party app:", gameInfo.thirdPartyManagedApp, "\n\n"]);
    await logWriter.logInfo(["Installed in:", installPath, "\n\n"]);
    `Stored at: ${path.join(gamesConfigPath, gameInfo.app_name + ".json")}`,
    const prefix = gameSettings.winePrefix;
    await logWriter.logWarning("IMPORTANT: Logs are disabled", { forceLog: true });
      if (appName) await writer2.logInfo("Game Output:");
      logWriter.logError(["Launch aborted:", launchPrepFailReason]);
      `An exception occurred when launching the game:`
    `Running script before ${gameInfo.title} (${gameSettings.beforeLaunchScriptPath})\n`
    `Running script after ${gameInfo.title} (${gameSettings.afterLaunchScriptPath})\n`
      "Aborting not possible. Could not find a matching abort controller for", id
      logInfo(["Abort command", `"${safeCommand}"`], runner.logPrefix);
  logInfo(["Trying to kill", pattern], LogPrefix.Backend);
"""


def heroics(tmp_path, old="", new="") -> Path:
    (tmp_path / "app.asar").write_text(HEROIC.replace(old, new) if old else HEROIC)
    return tmp_path / "app.asar"


def test_heroic_as_it_is(tmp_path):
    assert ln.heroic(heroics(tmp_path)) == []


@pytest.mark.parametrize("old,new,said", [
    ("============= End of log =============", "== The end ==", "Heroic: the end of a game: missing in the program: '============= End of log ============='"),
    ("Launching", "Starting", "Heroic: the start of a game: missing in the program: 'Launching'"), ("Stored at:", "Kept at:", "Heroic: the start of a game: missing in the program: 'Stored at:'"),
    ("Abort command", "Command given up", "Heroic: its Stop button: missing in the program: 'Abort command'"), ("Launch aborted", "Not launched", "Heroic: a start that failed: missing in the program: 'Launch aborted:'"),
    ('"Heroic", "logs"', '"Heroic", "log"', "Heroic: the folder of its logs has another name"), ("${appName}_${runner}", "${runner}/${appName}/x", "Heroic: the folder of a game's log has another name"),
    ('"games", `', '"titles", `', "Heroic: the folder of a game's log has another name"),
])
def test_a_changed_word_of_heroics_is_found(tmp_path, old, new, said):
    assert ln.heroic(heroics(tmp_path, old, new)) == [said]


def test_the_folders_are_found_in_a_program_that_was_packed_tighter(tmp_path):
    assert ln.heroic(heroics(tmp_path, '"games", `${appName}_${runner}`', "'games',`${a}_${b$1}`")) == []


def flathub(program: bytes, size: int = 9) -> dict[str, bytes]:
    """What Flathub answers: the app's version, a list for each folder, and the file. SIZE: of the version's own notes, which come first."""
    things, rest = {}, zlib.compressobj(wbits=-15)
    top = hashlib.sha256(b"the file").hexdigest()
    things[f"{top[:2]}/{top[2:]}.filez"] = (26).to_bytes(4, "big") + bytes(4) + b"r" * 26 + rest.compress(program) + rest.flush()

    def add(data: bytes, kind: str) -> str:
        name = hashlib.sha256(data).hexdigest()
        things[f"{name[:2]}/{name[2:]}.{kind}"] = data
        return name
    for name in ("app.asar", "resources", "heroic", "bin", "files"):
        top = add(b"other.unpacked\0" + b"o" * 32 + b"\x2f" + name.encode() + b"\0" + bytes.fromhex(top) + b"p" * 32 + b"\x2f\x30", "dirtree")
    head = b"n" * size
    whole = len(head) + 64 + 6
    ends = 1 if whole < 256 else 2 if whole + 6 < 65536 else 4
    things["ref"] = add(head + bytes.fromhex(top) + b"m" * 32 + b"\1" * 6 * ends, "commit").encode() + b"\n"
    return things


class Flathub:
    def __init__(self, things):
        self.things = things

    def __call__(self, url, timeout):
        assert url.startswith("https://dl.flathub.org/repo/")
        url = url.removeprefix("https://dl.flathub.org/repo/")

        class Answer(io.BytesIO):
            def geturl(self):
                return url
        return Answer(self.things["ref" if url == "refs/heads/app/com.heroicgameslauncher.hgl/x86_64/stable" else url.removeprefix("objects/")])


@pytest.mark.parametrize("size", [9, 4000, 70000])
def test_heroics_program_comes_from_flathub(tmp_path, monkeypatch, size):
    things = flathub(HEROIC.encode(), size)
    monkeypatch.setattr(ln.urllib.request, "urlopen", Flathub(things))
    assert ln.heroics_program(tmp_path / "x") == things["ref"].decode()[:12] and (tmp_path / "x").read_text() == HEROIC and not ln.heroic(tmp_path / "x")
    monkeypatch.setattr(ln.urllib.request, "urlopen", Flathub(flathub(HEROIC.encode() + b'"},"version":"2.22.4","versionNames":{"beta":"x"}')))
    assert ln.heroics_program(tmp_path / "x") == "2.22.4"


@pytest.mark.parametrize("change", ["ref", "commit", "dirtree", "filez", "cut", "big"])
def test_what_flathub_garbles_is_no_news(tmp_path, monkeypatch, capsys, change):
    things = flathub(HEROIC.encode())
    if change == "ref":
        things["ref"] = b"<html>"
    elif change in ("cut", "big"):
        name = next(x for x in things if x.endswith(".filez"))
        things[name] = things[name][:-40] if change == "cut" else things[name]
        monkeypatch.setattr(ln, "MOST", ln.MOST if change == "cut" else 1000)
    else:
        for x in things:
            if x.endswith(change):
                things[x] = things[x][:8] + b"\xff" * 60 + things[x][68:]
    monkeypatch.setattr(ln.urllib.request, "urlopen", Flathub(things))
    assert ln.main(["--steam", str(package(tmp_path)), "--epic", "/nowhere"]) == 2
    assert "Heroic: could not be looked at: " in capsys.readouterr().err


def test_steams_package_is_the_one_that_its_list_names(tmp_path, monkeypatch):
    data = package(tmp_path).read_bytes()
    lists = {"steam_client_ubuntu12": f'"ubuntu12"\n{{\n"version" "17"\n"bins_all" {{ "file" "x" "sha2" "y" }}\n"bins_ubuntu12"\n{{\n"file" "bins.zip.1"\n"sha2" "{hashlib.sha256(data).hexdigest()}"\n}}\n}}'.encode(), "bins.zip.1": data}

    class Answer(io.BytesIO):
        def geturl(self):
            return "https://x/"
    monkeypatch.setattr(ln.urllib.request, "urlopen", lambda url, timeout: Answer(lists[url.rsplit("/", 1)[1]]))
    assert ln.steams_package(tmp_path / "out") == "17" and ln.steam(tmp_path / "out") == []
    lists["bins.zip.1"] = data + b"x"
    with pytest.raises(ValueError):
        ln.steams_package(tmp_path / "out")


def test_what_could_not_be_looked_at_is_no_news(tmp_path, monkeypatch, capsys):
    def none(*_a, **_k):
        raise OSError("no network")
    monkeypatch.setattr(ln.urllib.request, "urlopen", none)
    assert ln.main([]) == 2 and "Steam: could not be looked at: OSError" in capsys.readouterr().err
    assert ln.main(["--steam", str(package(tmp_path, lambda x: x.replace("Remove", "Drop")))]) == 1
    assert "Steam, version from a file: its log has changed:\n- Steam: no sentence with \"from running list\"" in capsys.readouterr().out
    (tmp_path / "bins.zip").write_bytes(b"nothing")
    assert ln.main(["--steam", str(tmp_path / "bins.zip")]) == 2


@pytest.mark.parametrize("exc", [http.client.IncompleteRead(b"x"), http.client.BadStatusLine("x"), ConnectionResetError()])
def test_a_download_that_breaks_off_is_no_news(tmp_path, monkeypatch, capsys, exc):
    class Answer(io.BytesIO):
        def read(self, *_a):
            raise exc
    monkeypatch.setattr(ln.urllib.request, "urlopen", lambda url, timeout: Answer())
    assert ln.main(["--steam", str(package(tmp_path))]) == 2
    got = capsys.readouterr()
    assert got.out == "Steam, version from a file: TGOS reads its log.\n" and "the Epic Games Launcher: could not be looked at: " in got.err


@pytest.mark.parametrize("news, there, right, asked", [
    (0, "", 0, []), (0, "7", 0, ["-X PATCH repos/o/r/issues/7 -f state=closed"]), (1, "", 0, ["-X POST repos/o/r/issues -f title=A launcher writes its log in a new way -f body=```text\nSteam, version 1: its log has changed:"]),
    (1, "7", 0, ["-X PATCH repos/o/r/issues/7 -f body=```text\nSteam, version 1: its log has changed:"]), (2, "7", 1, None), ("broken", "7", 1, None), ("breaks after Steam", "", 1, None)],
    ids=["nothing", "it is read again", "a new one", "still", "not found out", "the program is broken", "it breaks after Steam"])
def test_the_one_issue(tmp_path, news, there, right, asked):
    (tmp_path / "launcher-news-issue.sh").write_text((REPO / "tools/launcher-news-issue.sh").read_text())
    good, changed = "print('Steam, version 1: TGOS reads its log.')\n", "print('Steam, version 1: its log has changed:')\n"
    (tmp_path / "launcher-news.py").write_text("def broken(:" if news == "broken" else f"{good}raise RuntimeError" if news == "breaks after Steam" else f"{changed if news == 1 else good}raise SystemExit({news})")
    listed = [{"number": 5, "title": "Another issue"}] + [{"number": int(n), "title": "A launcher writes its log in a new way"} for n in [there] if n]
    (tmp_path / "listed").write_text(json.dumps(listed))
    (tmp_path / "gh").write_text(f"""#!/bin/bash
echo "$*" >>"{tmp_path}/asked"
[[ "$2" != *state=open* ]] || jq -r "$4" "{tmp_path}/listed"
""")
    (tmp_path / "gh").chmod(0o755)
    p = subprocess.run(["bash", tmp_path / "launcher-news-issue.sh"], env=os.environ | {"PATH": f"{tmp_path}:{os.environ['PATH']}", "GITHUB_REPOSITORY": "o/r"}, capture_output=True, text=True, timeout=30)
    assert p.returncode == right, p
    calls = [x for x in ((tmp_path / "asked").read_text() if (tmp_path / "asked").exists() else "").split("api ") if x][1:]
    assert len(calls) == len(asked or []) and all(c.startswith(a) for c, a in zip(calls, asked or []))


def test_the_workflow():
    text = (REPO / ".github/workflows/launcher-news.yml").read_text()
    assert "schedule:" in text and "ref: dev" in text and "bash tools/launcher-news-issue.sh" in text and "contents: read" in text and "contents: write" not in text and "squashfs-tools" in text
