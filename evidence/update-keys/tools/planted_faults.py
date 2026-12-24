#!/usr/bin/env python3
"""Plant one fault at a time in a copy of tools/update-keys.py and see whether tests/test_update_keys.py notices it (E-700, E-703, E-705).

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
    ('any disk is a stick', 'if "/usb" in str(node) else None', 'if True else None'),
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
    ('a make that was stopped leaves its public halves', '        for file in (out, unready):\n', '        for file in (unready,):\n'),
    ('a make that was stopped leaves the file that is not finished', '        for file in (out, unready):\n', '        for file in (out,):\n'),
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
    ('the safe file holds a program', '    return files\n\n\nORDER', '    return files | ({"update-keys.py": b"x"} if as_file else {})\n\n\nORDER'),
    ('a stop does not name the uploaded file', 'if it is in your cloud drive already"] if a.one_stick and made else [])', 'if it is in your cloud drive already"] if False else [])'),
    ('a full disk leaves a part of the safe file', '    finally:\n        new.unlink(missing_ok=True)', '    finally:\n        pass'),
    ('finish runs with keys that are on no stick', '        raise Stop("this runs from the working stick', '        0 and Stop("this runs from the working stick'),
    ('copy does not read the new stick again', '        ask_passphrase(plugged_again(new, f"NEW {kind} stick ({top.name})"))\n', ''),
    ('copy forgets which file belongs to the keys', 'source.public, phrase, source.about.get("safe_file"))', 'source.public, phrase, None)'),
    ('a working stick from the safe copy gets the spare', 'new = write_stick(top, kind, keys,', 'new = write_stick(top, source.kind, keys,'),
    ('a working stick from the safe copy has the passphrase of that copy', 'phrase = give_passphrase("working", "working stick") if kind != source.kind else source.passphrase', 'phrase = source.passphrase'),
    ('copy says to delete the keys on the only other stick', ' [source] if disk else [], [disk] if disk else [])\n', ' [source] if disk else [], [disk] if disk else [], " If you have only one: delete the folder.")\n'),
    ('copy waits for the source to be taken out', 'if is_stick(d / FOLDER, stick.id)), None)', 'if is_stick(d / FOLDER, stick.id) or (d / FOLDER).exists()), None)'),
    ('a copy that stops does not say which folder is unfinished', 'on the NEW stick ({top.name}). {TRASH} " if new else "")', 'on the NEW stick ({top.name}). {TRASH} " if False else "")'),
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
    ('a stick that keeps the keys is called empty', '            shutil.rmtree(folder)\n', '            shutil.rmtree(folder, ignore_errors=True)\n'),
    ('nobody says which paper of a stopped copy is torn up', 'if kind != source.kind else "") +\n            f\'The copy', 'if False else "") +\n            f\'The copy'),
    ('a stopped copy between two good ones has a paper torn up', 'of today. \' if kind != source.kind else "")', 'of today. \' if True else "")'),
    ('nobody says that the paper of the copy that is left is needed', ' is good, and so is its paper "{source.kind}": keep both', ''),
    ('a healthy stick that was pulled out is destroyed', '    if gone:\n        return (', '    if gone and not keys:\n        return ('),
    ('an empty folder counts as one with keys', '    if keys:\n', '    if True:\n'),
    ('the stick itself is asked whether a key is on it', 'any(name not in ORDER for name in begun)', '(folder.exists() and any(f.name not in ORDER for f in folder.iterdir()))'),
    ('a stick that was pulled out is not seen as gone', '        gone = usb_disk(folder.parent) is None', '        gone = False'),
    ('what was deleted only in the memory of the PC counts', '            if usb_disk(top) is None: ', '            if False: '),
    ('the deletion is not written to the stick', '            on_disk(top)\n', ''),
    ('the stick is read for the first time after everything is over', '        return Stick(folder)\n', '        return Stick(folder)\n    except Stop:\n        raise\n'),
    ('Ctrl and C stops the tidying up of a stick', '        no_more_signals()\n        why =', '        why ='),
    ('a file counts as begun only when it is there', '            begun.append(name)\n            write(folder / name, data)', '            write(folder / name, data)\n            begun.append(name)'),
    ('the keys are written first', 'key=lambda f: ORDER.get(f[0], 1))', 'key=lambda f: -ORDER.get(f[0], 1))'),
    ('a new name is not written to the disk', '    on_disk(file.parent)\n', ''),
    ('an error while the disk is written is not seen', '        if ctypes.CDLL(None, use_errno=True).syncfs(f):', '        if ctypes.CDLL(None, use_errno=True).syncfs(f) and False:'),
    ('a stick that comes back without the keys is waited for without a word', '            elif not told and (came :=', '            elif False and (came :='),
    ('that is said again and again', '                told = True\n', ''),
    ('another stick that is in is taken for the one that came back', 'others = {None, *map(usb_disk, there)}', 'others = {None}'),
    ('after half an hour a stick that is in is said to be out', ' did not come back with what was written on it within', ' did not come back within'),
    ('nobody says which of two sticks is the good one', ' if disk else ""))\n', ' if False else ""))\n'),
    ('an error of the disk after the last step throws a finished make away', '        with contextlib.suppress(OSError):                          # everything is done', '        if True:                          # everything is done'),
    ('the papers of a make that stopped early are not named', '"Tear up every paper that you wrote in this run, only those, and start again.', '"'),
    ('Ctrl and \\ ends it without tidying up', 'signal.SIGINT, signal.SIGQUIT, ', 'signal.SIGINT, '),
    ('a folder that cannot be written is found out too late', '    write(unready, b"")  ', '    0 and write(unready, b"")  '),
    ('a new stick signs other images under a signed version', '            if there != digests.get(name):', '            if False:'),
    ('only dev is asked for earlier signatures', 'for ref in (f"v{a.version}", "dev", "main"):', 'for ref in ("dev",):'),
    ('a broken answer counts as no signatures', '        if e.code == 404:\n            return {}\n', '        return {}\n'),
    ('a second make replaces the key that the project has', '    first_time()\n', ''),
    ('a second make goes on when GitHub gives no answer', '        if e.code != 404:', '        if False:'),
    ('a second make does not ask before it replaces the key on GitHub', '    elif when:', '    elif False:'),
    ('the public halves are there before GitHub has the key', '        to_github(secret)\n        os.replace(unready, out) ', '        os.replace(unready, out)\n        to_github(secret) # '),
    ('Enter is enough for the way by hand', '            if now and before is not None and now != before:', '            if True:'),
    ('an earlier key counts for the way by hand', '            if now and before is not None and now != before:', '            if now and before is not None:'),
    ('an earlier key counts when gh could not tell before', '            if now and before is not None and now != before:', '            if now and now != before:'),
    ('Enter is enough when gh cannot tell', 'updated just now? Type yes if it does: ").strip().lower() == "yes":', 'updated just now? Type yes if it does: ").strip().lower() != "no":'),
    ('a second make does not ask when gh cannot tell', '    if (when := on_github()) is None:', '    if (when := on_github()) is None and False:'),
    ('a closed window ends it without tidying up', '    end_like_ctrl_c()\n', ''),
    ('a second signal ends the tidying up', '    for s in SIGNALS:\n        signal.signal(s, signal.SIG_IGN)', '    pass'),
    ('a window that is gone ends in a traceback', '    with contextlib.suppress(OSError):                              # the window may be gone', '    if True:'),
    ('a stick that is left out is not named', '            if usb_disk(d) is None:', '            if False:'),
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
