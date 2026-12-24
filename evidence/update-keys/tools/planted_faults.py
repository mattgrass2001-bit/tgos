#!/usr/bin/env python3
"""Plant one fault at a time in a copy of tools/update-keys.py and see whether tests/test_update_keys.py notices it (E-700, E-703).

  planted_faults.py SCRATCH-FOLDER          # a few minutes; needs pytest and cryptography

These faults are in the checks that came after two reviews, and in the way with one stick."""
import concurrent.futures, os, pathlib, shutil, subprocess, sys
REPO, S = pathlib.Path(__file__).resolve().parents[3], pathlib.Path(sys.argv[1])
FAULTS = [
    ('12 typed characters of a digest are enough to be taken', '{64}", told)', '{12,64}", told)'),
    ('only 12 characters of the typed digest are compared', 'digests[name] != "sha256:" + told.removeprefix("sha256:")', 'not digests[name].startswith("sha256:" + told.removeprefix("sha256:")[:12])'),
    ('the first keys are taken after the change of keys', 'if number(v) <= number(version)):\n        return stick.public', 'if number(v) < (0,)):\n        return stick.public'),
    ('a repair of 0.1.10 must have the new keys', 'if any(e["keys"] != as_recorded(first) for v, e in tested.items() if number(v) <= number(version)):', 'if True:'),
    ('a version may be signed that its own PCs refuse', '    if a.version in behind:\n        raise Stop', '    if False:\n        raise Stop'),
    ('any disk is a stick', 'if "/usb" in str(node) and', 'if'),
    ('a partition is a disk of its own', 'node = node.parent if (node / "partition").exists() else node', 'pass'),
    ('two partitions of one stick are two sticks', 'if usb_disk(d) and usb_disk(d) not in taken]', 'if usb_disk(d)]'),
    ('make writes over the public halves of an earlier one', '    if out.exists():\n        raise Stop', '    if False:\n        raise Stop'),
    ('a file name with // or .. in a layer is not recognised', 'path = posixpath.normpath("/" + m.name).lstrip("/")', 'path = m.name.removeprefix("./")'),
    ('data behind the end of a layer is not seen', '                    if chunk.strip(b"\\0"):', '                    if False:'),
    ('check does not notice other keys than the project\'s', '    if public != stick.public:  ', '    if False:  '),
    ('finish takes two working sticks', 'and "safe" in (s.kind, first.kind)', 'and True'),
    ('finish takes two copies on one disk', 'not in (None, usb_disk(first.folder))', 'is not None'),
    ('finish does not look whether the secret is gone', 'if p.returncode or left.returncode or OLD_SECRET in left.stdout.split():', 'if p.returncode:'),
    ('finish does not look at the developer builds', '            check_rule(rule_in(registry, json.loads(registry.read("manifests", registry.digest("latest")))), first.public)', '            pass'),
    ('a crash may be written to a program', 'ctypes.CDLL(None).prctl(4, 0, 0, 0, 0)', 'pass'),
    ('a crash may be written to a file', 'resource.setrlimit(resource.RLIMIT_CORE, (0, 0))', 'pass'),
    ('the stick does not note what it signed', '    write(log, (json', '    0 and write(log, (json'),
    ('finish before 0.1.10 is what PCs get', 'number(version) < (0, 1, 10)', 'number(version) < (0, 1, 9)'),
    ('no network ends in a traceback', 'except (OSError, ValueError) as e: ', 'except ZeroDivisionError as e: '),
    ('a make that was stopped leaves its public halves', '            out.unlink(missing_ok=True)\n            places', '            places'),
    ('the PC keeps its own copy of the safe file', '        finally:\n            file.unlink(missing_ok=True)\n', '        finally:\n            pass\n'),
    ('a file that never left the PC counts as downloaded', 'and f.stat().st_ctime_ns > since and', 'and'),
    ('a file on a stick counts as downloaded', '> since and not usb_disk(f)]', '> since]'),
    ('a link counts as downloaded', ' and not f.is_symlink() and f.stat().st_ctime_ns', ' and f.stat().st_ctime_ns'),
    ('any safe file is taken for the one of this run', '        if digest and hashlib.sha256(data).hexdigest() != digest:', '        if False:'),
    ('the safe file that came back is not opened', '                ask_passphrase(back)\n', ''),
    ('the second paper is not tried', '("first paper", "second paper")', '("first paper",)'),
    ('with one stick the working stick is not read again', '        stick = made[-1] = plugged_again(made[-1])\n        used.append(usb_disk(stick.folder))\n        ask_passphrase(stick)\n', '        stick = made[-1]\n        if not one_stick:\n            stick = made[-1] = plugged_again(made[-1])\n            used.append(usb_disk(stick.folder))\n            ask_passphrase(stick)\n'),
    ('a safe file of any size is read', 'if path.stat().st_size > 1 << 16:', 'if False:'),
    ('a safe file with other things in it is taken', 'if sorted(i.filename for i in z.infolist()) != sorted(f"{FOLDER}/{n}" for n in IN_SAFE_FILE) or', 'if'),
    ('a damaged part of the safe file is not seen before the passphrase', 'if z.testzip():', 'if False:'),
    ('a list of keys that this program does not write is taken', 'if self.kind not in ("safe", "working") or not isinstance(self.public, dict) or not set(SAFE) <= set(self.public):', 'if False:'),
    ('the safe file holds a program', '    return files\n\n\ndef write_stick', '    return files | ({"update-keys.py": b"x"} if as_file else {})\n\n\ndef write_stick'),
    ('a stop does not name the uploaded file', 'if it is in your cloud drive already"] if a.one_stick else [])', 'if it is in your cloud drive already"] if False else [])'),
    ('a full disk leaves a part of the safe file', '    finally:\n        new.unlink(missing_ok=True)', '    finally:\n        pass'),
    ('finish runs with keys that are on no stick', '        raise Stop("this runs from the working stick', '        0 and Stop("this runs from the working stick'),
    ('copy does not read the new stick again', '        ask_passphrase(plugged_again(new, f"NEW {kind} stick ({top.name})"))\n', ''),
    ('copy forgets which file belongs to the keys', 'write_stick(top, kind, keys, source.public, phrase, source.about.get("safe_file"))', 'write_stick(top, kind, keys, source.public, phrase, None)'),
    ('a working stick from the safe copy gets the spare', 'new = write_stick(top, kind, keys,', 'new = write_stick(top, source.kind, keys,'),
    ('a working stick from the safe copy has the passphrase of that copy', 'phrase = give_passphrase("working", "working stick") if kind != source.kind else source.passphrase', 'phrase = source.passphrase'),
    ('copy says to delete the keys on the only other stick', ' [source] if disk else [], [disk] if disk else []), None', ' [source] if disk else [], [disk] if disk else [], " If you have only one: delete the folder."), None'),
    ('copy waits for the source to be taken out', 'if is_stick(d / FOLDER, stick.id)), None)', 'if is_stick(d / FOLDER, stick.id) or (d / FOLDER).exists()), None)'),
    ('a copy that stops does not say which folder is unfinished', '        if new:\n            say(', '        if False:\n            say('),
    ('a stick with keys is taken for a new one', '        elif (there := found[int(got) - 1] / FOLDER).exists():', '        elif (there := found[int(got) - 1] / FOLDER) and False:'),
    ('a changed file is noted as the right one', '    stick.name, stick.about["safe_file"] = "safe copy", digest or ""', '    stick.name, stick.about["safe_file"] = "safe copy", hashlib.sha256(data).hexdigest()'),
    ('check takes a file that was here before', '    since = file_time()\n    say(f"\\nNow the safe copy', '    since = 0\n    say(f"\\nNow the safe copy'),
    ('finish takes a file that was here before', '.get("safe_file"), file_time()', '.get("safe_file"), 0'),
    ('check calls the file good that it did not see', '    while input("Press Enter when it is downloaded, or type skip: ").strip().lower() != "skip":', '    seen(stick)\n    while input("Press Enter when it is downloaded, or type skip: ").strip().lower() != "skip":'),
    ('check of the file does not open it', '            tried(file)\n            return seen(stick)', '            return seen(stick)'),
    ('finish takes a file with other keys', '        if second and second.public == first.public:', '        if second:'),
    ('sign does not ask for a safe copy that nobody has seen', '        day, old = "", True', '        day, old = "", False'),
    ('sign does not ask for a safe copy after a long time', '< 60 * 86400', '< 60000 * 86400'),
    ('sign believes a day in the future', 'not -2 * 86400 <', 'not -10**12 <'),
    ('finish takes a folder on a disk of the PC', 'not in (None, usb_disk(first.folder))', '!= usb_disk(first.folder)'),
    ('the question and the passphrase share a line', 'input(f"{question}\\n{mark}")', 'input(question)'),
    ('in a narrow window only one line is taken away', 'lines = -(-len(mark + text) // (shutil.get_terminal_size().columns or 80))', 'lines = 1'),
    ('Ctrl and C leaves the passphrase on the screen', '        print("\\r\\033[J", end="", flush=True)\n        raise', '        raise'),
    ('Ctrl and C leaves half a folder on a stick', '    except BaseException as e:                                      # Ctrl and C too', '    except OSError as e:  # '),
    ('a changed project keeps the last copy from being doubled', '        ask("\\nA copy of these keys does no harm. Make it?", "yes")', '        raise'),
    ('a list of another form ends in a traceback', 'except (OSError, ValueError, KeyError, TypeError) as e:\n        return say(f"NOT', 'except OSError as e:\n        return say(f"NOT'),
    ('two runs give the file one name', '{SAFE_FILE}-{digest[:6] or \'…\'}.zip', '{SAFE_FILE}.zip'),
    ('a changed key file may take all memory', '    resource.setrlimit(resource.RLIMIT_AS,', '    0 and resource.setrlimit(resource.RLIMIT_AS,'),
]


def tried(number, fault):
    what, old, new = fault
    d = S / f"fault-{number}"
    shutil.copytree(REPO, d, ignore=shutil.ignore_patterns(".git", "evidence", "__pycache__"), symlinks=True)
    text = (d / "tools/update-keys.py").read_text()
    (d / "tools/update-keys.py").write_text(text.replace(old, new))
    p = subprocess.run(["timeout", "150", sys.executable, "-m", "pytest", "-q", "-x", "-p", "no:cacheprovider", f"--basetemp={d}/tmp", "tests/test_update_keys.py"], cwd=d, env=os.environ | {"PYTHONPATH": "src"}, capture_output=True, text=True)
    shutil.rmtree(d)
    return p.returncode in (1, 124), "the tests do not end" if p.returncode == 124 else next((x.split(" ")[1].split("::")[1] for x in p.stdout.splitlines() if x.startswith("FAILED")), "")


PROGRAM = (REPO / "tools/update-keys.py").read_text()
if wrong := [(what, PROGRAM.count(old)) for what, old, _ in FAULTS if PROGRAM.count(old) != 1]:
    sys.exit(f"these faults do not fit the program any more: {wrong}")
with concurrent.futures.ThreadPoolExecutor(6) as pool:
    if any(noticed for noticed, _ in pool.map(tried, range(6), [("nothing", "from __future__", "from __future__")] * 6)):
        sys.exit("the tests fail on the program as it is, so this says nothing")
    got = list(pool.map(tried, range(len(FAULTS)), FAULTS))
for (what, *_), (noticed, test) in zip(FAULTS, got):
    print(f"{'noticed    ' if noticed else 'NOT NOTICED'}  {what}  ({test})")
print(f"{sum(n for n, _ in got)} of {len(FAULTS)} faults were noticed")
