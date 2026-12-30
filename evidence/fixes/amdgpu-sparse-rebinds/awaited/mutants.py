"""Do the tests of tools/awaited-repairs.py notice a wrong tool? Break it in one way at a time, run tests/test_awaited_repairs.py, name the tests that fail, and put the tool back.

    python3 evidence/fixes/amdgpu-sparse-rebinds/awaited/mutants.py [NUMBER ...]      from the repository's root; mutants.txt is what it printed on 2026-12-30

It writes into tools/awaited-repairs.py while it runs, and writes the file back at the end, also after an error. After a kill, `git diff tools/awaited-repairs.py` shows what is left.
Each change is a piece of text of the tool and what stands there instead. A change whose text the tool no longer has stops the run: then the tool has changed, and the list must follow.
"""
import os
import re
import subprocess
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[4]
TOOL = REPO / "tools/awaited-repairs.py"
MUTANTS = [
    ("1 follows links on the way to a file", [("os.stat(part, dir_fd=fd, follow_symlinks=False)", "os.stat(part, dir_fd=fd, follow_symlinks=True)"),
                                              ("os.O_RDONLY | os.O_CLOEXEC | os.O_NOFOLLOW | (", "os.O_RDONLY | os.O_CLOEXEC | (")]),
    ("2 takes a link in a folder for what it leads to", [("kind = entry.stat(follow_symlinks=False).st_mode", "kind = entry.stat(follow_symlinks=True).st_mode")]),
    ("3 searches each piece alone (no overlap)", [('kept = (kept + piece)[-(len(mark) - 1):] if len(mark) > 1 else b""', 'kept = b""')]),
    ("4 keeps one byte too few of the last piece", [("kept = (kept + piece)[-(len(mark) - 1):] if len(mark) > 1", "kept = (kept + piece)[-(len(mark) - 2):] if len(mark) > 1")]),
    ("5 says NOT THERE or LOOK AGAIN where one part is there", [("    elif there or on:", "    elif False:")]),
    ("6 says ARRIVED where one part is there", [("    if not missing:\n", "    if there:\n")]),
    ("7 never looks at `looked`", [("    elif kernel[1] > repair.looked:\n", "    elif False:\n")]),
    ("8 compares the series as text (7.10 before 7.4)", [("    elif kernel[1] > repair.looked:\n", "    elif series > looked:\n")]),
    ("9 no limit on what a file unpacks to", [("            if total > LIMIT:\n", "            if False:\n")]),
    ("10 no limit on a file's size", [("        if size > LIMIT:\n", "        if False:\n")]),
    ("11 no limit on the memory of xz", [("lzma.LZMADecompressor(lzma.FORMAT_XZ, memlimit=XZ_MEMORY)", "lzma.LZMADecompressor(lzma.FORMAT_XZ)")]),
    ("12 stops reading at the first find", [("        found = found or mark in kept + piece\n", "        found = found or mark in kept + piece\n        if found:\n            break\n")]),
    ("13 reads a drirc file that declares an entity", [("    parser.EntityDeclHandler = parser.ExternalEntityRefHandler = refuse\n", "")]),
    ("14 takes the first of two kernel folders", [("    if len(folders) > 1:\n", "    if False:\n")]),
    ("15 exit status 1 where it could not be found out", [('    return 2 if "COULD NOT BE FOUND OUT" in given else int(', "    return int(")]),
    ("16 exit status 0 for ARRIVED, PARTLY and LOOK AGAIN", [('else int(any(answer != "NOT THERE" for answer in given))', "else 0")]),
    ("17 a missing library counts as a library without the mark", [("    fd = below(root, path)\n    try:\n        size, digest",
                                                                    "    try:\n        fd = below(root, path)\n    except Missing:\n        return False, shown(path)\n    try:\n        size, digest")]),
    ("18 counts an entry for another driver", [('devices.append(attributes.get("driver", "radv") != "radv")', "devices.append(False)")]),
    ("19 counts an option that is set to false as on", [('on += sum(value.lstrip(" \\f\\n\\r\\t\\v") == "true" for value, _ in entries)', "on += len(entries)")]),
    ("20 drops what stands before the fault of a drirc file", [('        return found, f"is not XML that can be read', '        return [], f"is not XML that can be read')]),
    ("21 takes an xz file of zeros for an empty module", [("    if begun or not streams:\n", "    if begun:\n")]),
    ("22 prints names of the base as they are", [('return "".join(c if c.isprintable() else "?" for c in text[:300])', "return text")]),
    ("23 reads the module in the first form it finds", [("    if len(there) > 1:\n", "    if False:\n")]),
    ("24 no limit on the drirc files", [("                if (size := os.fstat(fd).st_size) > left:\n", "                if (size := os.fstat(fd).st_size) > left and False:\n")]),
    ("25 a limit for each drirc file and none for all", [("                left -= size\n", "")]),
    # what a second review found, with the tests that came of it
    ("26 reads the kernel's own module and passes over a second one elsewhere", [("    if not there:\n        try:\n", "    there = [path for path in there if path in expected]\n    if not there:\n        try:\n")]),
    ("27 reads a module that is only in another folder", [("    if there[0] not in expected:\n", "    if False:\n")]),
    ("28 no limit on the entries below a kernel folder", [("        if entries_seen > WALK:\n", "        if False:\n")]),
    ("29 no limit on how deep the folders below a kernel folder go", [('        if folders and folder.count("/") - top.count("/") >= DEEP:\n', "        if False:\n")]),
    ("30 no limit on the entries of one folder", [("                if n >= MANY:\n", "                if False:\n")]),
    ("31 a read error while the SHA-256 is taken is not caught", [("                digest.update(piece)\n        except OSError as e:\n", "                digest.update(piece)\n        except ZeroDivisionError as e:\n")]),
    ("32 a read error in a drirc file is not caught", [('                entries, fault = drirc(b"".join(pieces(fd)), option)\n            except OSError as e:\n',
                                                        '                entries, fault = drirc(b"".join(pieces(fd)), option)\n            except ZeroDivisionError as e:\n')]),
    ("33 a fault of the tool itself ends it as Python does, with 1", [("        return answers(argv)\n    except Exception as e:\n", "        return answers(argv)\n    except KeyboardInterrupt as e:\n")]),
    ("34 exit status 1 after a fault of the tool itself", [("            pass\n        return 2\n", "            pass\n        return 1\n")]),
    ("35 a drirc entry alone is no sign (NOT THERE, nothing to do)", [("    elif there or on:", "    elif there:")]),
    ("36 says that no drirc file turns the option on, also when one was not read", [('\n                      if all_read else f"Whether', '\n                      if True else f"Whether')]),
    ("37 passes over an option outside an entry", [('            else:\n                who = "every program (the option stands outside an entry)"\n', "            else:\n                return\n")]),
    ("38 counts an option in a <shader>", [("and not others and not shaders:", "and not others:")]),
    ("39 does not know by what a newer Mesa names a program (blake3, versions)", [('"application_versions", "engine_name_match", "engine_versions", "blake3", "sha1")', '"engine_name_match", "sha1")')]),
    ("40 searches the open elements for each option, as the first form did", [
        ("    def start(name, attributes):\n        nonlocal others, shaders\n", "    opened = []\n\n    def start(name, attributes):\n        nonlocal others, shaders\n        opened.append(name)\n"),
        ("and not others and not shaders:\n", 'and not others and not shaders and [n for n in reversed(opened) if n == "device"] is not None:\n')]),
    ("41 prints every line about drirc files, however many", [("    if len(lines) > NAMED:\n", "    if False:\n")]),
    ("42 takes the kernel's series out of a longer number or a name with letters", [('(?![^.+_~-])", folders[0])', '", folders[0])')]),
    ("43 prints the target of a link as it is", [("(to {shown(os.readlink(part, dir_fd=fd))})", "(to {os.readlink(part, dir_fd=fd)})")]),
    ("44 says nothing when the list is empty", [("        if not AWAITED:\n", "        if False:\n")]),
    ("45 passes over a link or a pipe among the drirc files", [('    all_read = not any(n.endswith(".conf") for n in (*links, *others))\n', "")]),
    ("46 PARTLY says nothing about a kernel of a series that nobody has read", [("                 if kernel[1] > repair.looked and any(", "                 if False and any(")]),
    ("47 PARTLY names the newer series also where the kernel's part was found", [('and any(part.kind == "module" and not found[part] for part in repair.parts) else "")', 'else "")')]),
    # what a last reading found
    ("48 says NOT THERE, nothing to do, although a drirc file was not read", [("    elif not all_read:", "    elif False:")]),
    ("49 a drirc file in an encoding that Python does not read ends the tool", [("    except (LookupError, ValueError) as e:", "    except ZeroDivisionError as e:")]),
    ("50 takes white space before a value for part of the value", [('value.lstrip(" \\f\\n\\r\\t\\v") == "true"', 'value == "true"')]),
    ("51 a closed <device> of another driver still counts as open", [("            others -= devices.pop()\n", "            devices.pop()\n")]),
    ("52 a closed <shader> still counts as open", [('        elif name == "shader":\n            shaders -= 1\n', '        elif name == "shader":\n            pass\n')]),
    ("53 a closed entry stays the current one", [('        elif name in ("application", "engine"):\n            entries.pop()\n', '        elif name in ("application", "engine"):\n            pass\n')]),
]


def main(numbers: list[str]) -> int:
    good, not_caught = TOOL.read_text(), 0
    try:
        for name, changes in MUTANTS:
            if numbers and name.split()[0] not in numbers:
                continue
            text = good
            for old, new in changes:
                if text.count(old) != 1:
                    raise SystemExit(f"mutant {name}: the tool has this text {text.count(old)} times, not once: {old!r}")
                text = text.replace(old, new)
            TOOL.write_text(text)
            r = subprocess.run([sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", "--tb=no", "tests/test_awaited_repairs.py"], cwd=REPO, capture_output=True, text=True,
                               env=os.environ | {"PYTHONPATH": "src"})
            tests: dict[str, list[str]] = {}
            for test, case in re.findall(r"^FAILED tests/test_awaited_repairs\.py::(\w+)(?:\[(.*?)\])?(?: - .*)?$", r.stdout, re.M):
                tests.setdefault(test, []).append(case)
            failed = sum(map(len, tests.values()))
            not_caught += not failed
            print(f"MUTANT {name}: {failed} failed" + ("" if failed else "  <-- NOT NOTICED"), flush=True)
            for test, cases in tests.items():
                print(f"    {test}" + (f" [{len(cases)}: {'; '.join(cases[:4])}{'; ...' if len(cases) > 4 else ''}]" if cases != [""] else ""))
    finally:
        TOOL.write_text(good)
    r = subprocess.run([sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", "--tb=no", "tests/test_awaited_repairs.py"], cwd=REPO, capture_output=True, text=True, env=os.environ | {"PYTHONPATH": "src"})
    print(f"the tool as it is: {r.stdout.strip().splitlines()[-1]}")
    return int(bool(not_caught or r.returncode))


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
