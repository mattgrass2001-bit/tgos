#!/usr/bin/env python3
"""Change one line of src/tgos/launchers.py, games.py or dashboard/sources.py at a time, in copies of the repository, and see whether
tests/test_launchers.py notices. usage: python3 mutate.py [processes [names, a regular expression]]. Writes nothing into the repository."""
import os
import re
import shutil
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

REPO = Path(__file__).resolve().parents[3]
L, G, S = "src/tgos/launchers.py", "src/tgos/games.py", "src/tgos/dashboard/sources.py"
MUTANTS = [
    ("the launchers' time limit is 60 s", L, "READ_SECONDS = 1.5 ", "READ_SECONDS = 60 "),
    ("Steam's games are not kept when a launcher is slow", S, 'if t.is_alive() and steam:', "if False:"),
    ("a changed database is copied once only", L, "for attempt in range(5):", "for attempt in range(1):"),
    ("the -journal is not copied", L, 'for end in ("-journal", "-wal")]', 'for end in ("-wal",)]'),
    ("the -wal is not copied", L, 'for end in ("-journal", "-wal")]', 'for end in ("-journal",)]'),
    ("no limit for one text of a database", L, "con.setlimit(sqlite3.SQLITE_LIMIT_LENGTH, MAX_DB_VALUE)", "pass"),
    ("PyYAML makes numbers and dates", L, 'base = getattr(yaml, "CBaseLoader", yaml.BaseLoader)', 'base = getattr(yaml, "CSafeLoader", yaml.SafeLoader)'),
    ("true and null in YAML are text", L, "YAML_WORDS.get(value, value)", "value"),
    ("nesting is not limited in YAML", L, "if depth > MAX_YAML_DEPTH:", "if False:"),
    ("Bottles' umu prefixes are not read", L, 'r.add_prefix(base / "umu" / where)', "pass"),
    ("a moved bottle is not followed", L, 'bottle.get("Custom_Path") is True', "False"),
    ("a removed Bottles program counts", L, 'not p.get("removed")', "True"),
    ("Heroic's is_installed is not read", L, 'or g.get("is_installed") is False', ""),
    ("a Heroic game whose program is gone counts", L, 'exists(exe or None) and there(folder or None)', "True"),
    ("the prefix of a Heroic game's program is not read", L, "heroic_prefix(r, base, app) or r.add_prefix(prefix_of(exe))", "heroic_prefix(r, base, app)"),
    ("Heroic's third-party games are not read", L, "if isinstance(data, list):", "if False:"),
    ("what Lutris imported counts without its launcher", L, "if games is None or not any(same(o, app) for o in games):", "if True:"),
    ("what Lutris imported is always whole", L, "replace(app, fully_installed=False) if sure else app", "app"),
    ("Lutris's runners are not looked at", L, 'runner not in ("wine", "linux", "flatpak")', "False"),
    ("itch's own folders are not read", L, 'where = row["custom"] or (', "where = ("),
    ("a GOG add-on counts as the game", L, 'and text(info.get("rootGameId")) in ("", text(info.get("gameId")))', ""),
    ("a program without tasks counts as a GOG game", L, 'and info.get("playTasks")', ""),
    ("GOG Galaxy's folder is not read", L, 'r.folders(root / "drive_c/Program Files (x86)/GOG Galaxy/Games")', "[]"),
    ("values that Windows expands are not read", L, r'(?:str\(\d\):)?', ""),
    ("a game whose folder is gone counts in Ubisoft's list", L, "            if is_dir(folder):\n                ubisoft", "            if True:\n                ubisoft"),
    ("a program whose folder is gone counts in Windows's list", L, "(folder is not None and not is_dir(folder))", "False"),
    ("launchers count as games", L, "return G.name_key(name) in LAUNCHER_NAMES", "return False"),
    ("a shortcut that streams counts", L, "and not STREAMED.search", "and not re.compile('$^').search"),
    ("prefixes of Steam's own games are read", L, "if appid is None or appid >= FIRST_SHORTCUT_ID:", "if True:"),
    ("the newer Epic list in a prefix is not read", L, 'for person in r.folders(root / "drive_c/users"):', "for person in ():"),
    ("a removed Epic installation counts", G, 'if record.get("deleted"):', "if False:"),
    ("an update in progress counts as not installed", G, 'or bool(game.get("version"))', ""),
    ("Epic's own parts count as games", G, "or key in EPIC_NOT_GAMES", ""),
    ("Epic's titles are not read", G, "titles = epic_titles(folder, tick) if state else {}", "titles = {}"),
    ("Epic's namespaces are not used", G, 'if not found and o.launcher == "epic" and o.namespace:', "if False:"),
    ("a one-word title counts everywhere", G, "if enough or o.store_title]", "if True]"),
    ("itch's titles count", G, 'if o.launcher == "itch":', "if False:"),
    ("a doubtful name is called unknown", G, "unsure = not found and", "unsure = False and"),
    ("a whole copy does not replace a broken one", G, "if (app.fully_installed, not app.quiet) >", "if False and (app.fully_installed, not app.quiet) >"),
    ("an unreadable list contradicts Lutris", L, "key not in self.partly and ", ""),
    ("a list without titles contradicts Lutris", L, " and app.launcher not in unnamed", ""),
    ("any title in Epic's list makes it doubtful", L, """
                       and not (o.launcher == "epic" and o.store_title)}""", "}"),
    ("a name that no file can have ends a folder's list", L, "except (FileNotFoundError, NotADirectoryError, ValueError):", "except (FileNotFoundError, NotADirectoryError):"),
    ("such a name ends the way to a Windows path", L, "        except (OSError, ValueError):\n            exact = None", "        except OSError:\n            exact = None"),
    ("a path that leads nowhere is followed to its end", L, "return path.joinpath(*parts[i:])", "exact = path / part"),
    ("two halves of a character stay halves", L, 'return value.encode("utf-16-le", "surrogatepass").decode("utf-16-le", "replace")', "return value"),
    ("a view counts as a table", L, "type = 'table' AND ", ""),
    ("no limit for the text of all rows", L, "if size > MAX_ROWS_TEXT:", "if False:"),
    ("one launcher's error ends all", L, "except Exception as exc: ", "except ZeroDivisionError as exc: "),
    ("no look at the clock between a prefix's entries", L, "for kind, key, values in entries:\n        r.tick()", "for kind, key, values in entries:"),
    ("no look at the clock in Epic's titles", G, "while todo:\n            tick()", "while todo:"),
    ("no look at the clock between Epic's files", G, "for name in names[:MAX_OTHER]:\n        tick()", "for name in names[:MAX_OTHER]:"),
    ("Steam's empty list is shown when a launcher is slow", S, 'if "steam" in box and box["steam"].folders else None', 'if "steam" in box else None'),
    ("Steam's games are lost when a launcher's list fails", S, "if steam else (\n", "if False else (\n"),
    ("the other spelling of the home directory is shown", G, "both = [h] + [b + h[len(a):]", "both = [h] + [h"),
    ("an account's name is shown", G, 'clean(_PERSONAL.sub(r"\\1<name>", _tilde(text, home)))', "clean(_tilde(text, home))"),
    ("'Rust+' is Rust", G, '.replace("+", " plus ")', ""),
    ("no game is on the list, although one may be", G, "if not rep.listed and not rep.unsure:", "if not rep.listed:"),
    ("a Steam game is listed twice", G, "if not (o.launcher == \"steam\" and o.id in from_steam)", ""),
    ("text that is not Unicode is not replaced", G, '.encode("utf-8", "replace").decode("utf-8")', ""),
    ("Epic's note is missing for another way", G, 'if o.through not in ("", "epic-linux") and', "if False and"),
]


def try_one(m) -> tuple[str, bool]:
    name, file, old, new = m
    with tempfile.TemporaryDirectory(prefix="tgos-mutant-") as tmp:
        for d in ("src", "tests", "data", "bench", "tools"):
            shutil.copytree(REPO / d, Path(tmp) / d, ignore=shutil.ignore_patterns("__pycache__"))
        p = Path(tmp) / file
        s = p.read_text()
        if s.count(old) != 1:
            return f"{name}: the line is there {s.count(old)} times", False
        p.write_text(s.replace(old, new))
        r = subprocess.run([sys.executable, "-m", "pytest", "-q", "-x", "-p", "no:cacheprovider", f"--basetemp={tmp}/t", "tests/test_launchers.py"], cwd=tmp,
                           env={**os.environ, "PYTHONPATH": f"{tmp}/src", "PYTHONDONTWRITEBYTECODE": "1"}, capture_output=True, text=True, timeout=300)
        failed = [x.split("::")[1].split(" ")[0] for x in r.stdout.splitlines() if x.startswith("FAILED")]
        return f"{name}: {'noticed by ' + failed[0] if failed else 'NOT NOTICED'}", bool(failed)


with ThreadPoolExecutor(int(sys.argv[1]) if len(sys.argv) > 1 else 4) as pool:
    only = re.compile(sys.argv[2] if len(sys.argv) > 2 else "")
    if not try_one(("nothing", L, "READ_SECONDS = 1.5 ", "READ_SECONDS = 1.5 "))[0].endswith("NOT NOTICED"):
        sys.exit("The tests fail without a change too: nothing can be said about the changes.")
    results = list(pool.map(try_one, [m for m in MUTANTS if only.search(m[0])]))
print("\n".join(text for text, _ in results))
print(f"{sum(ok for _, ok in results)} of {len(results)} changes were noticed.")
