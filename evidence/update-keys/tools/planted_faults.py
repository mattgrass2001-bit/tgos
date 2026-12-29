#!/usr/bin/env python3
"""Plant one fault at a time in a copy of tools/update-keys.py, or of GitHub's scripts for the signatures, and see whether the unit tests for the update keys notice it (E-700, E-703, E-705, E-706).

  planted_faults.py SCRATCH-FOLDER [TEXT]   # about a quarter of an hour; needs pytest and cryptography. TEXT: only the faults whose name has it

These faults are in the checks that came after the reviews, in the way with one stick, and in what became new when `make` stopped to need the first keys (D-363)."""
import concurrent.futures, os, pathlib, shutil, subprocess, sys
REPO, S = pathlib.Path(__file__).resolve().parents[3], pathlib.Path(sys.argv[1]).resolve()
FAULTS = [
    ('12 typed characters of a digest are enough to be taken', '{64}", told)', '{12,64}", told)'),
    ('only 12 characters of the typed digest are compared', 'digests[name] != "sha256:" + told.removeprefix("sha256:")', 'not digests[name].startswith("sha256:" + told.removeprefix("sha256:")[:12])'),
    ('a version may be signed that its own PCs refuse', '    if a.version in alone:\n        raise Stop', '    if False:\n        raise Stop'),
    ('any disk is a stick', 'if "/usb" in str(node) else None', 'if True else None'),
    ('a partition is a disk of its own', 'node = node.parent if (node / "partition").exists() else node', 'pass'),
    ('two partitions of one stick are two sticks', 'if usb_disk(d) and usb_disk(d) not in taken]', 'if usb_disk(d)]'),
    ('make writes over the public halves of an earlier one', '    if out.exists():\n        raise Stop', '    if False:\n        raise Stop'),
    ('a file name with // or .. in a layer is not recognised', 'path = posixpath.normpath("/" + m.name).lstrip("/")', 'path = m.name.removeprefix("./")'),
    ('data behind the end of a layer is not seen', '                    if chunk.strip(b"\\0"):', '                    if False:'),
    ('check does not notice other keys than the project\'s', '    if public != stick.public:  ', '    if False:  '),
    ('a crash may be written to a program', 'ctypes.CDLL(None).prctl(4, 0, 0, 0, 0)', 'pass'),
    ('a crash may be written to a file', 'resource.setrlimit(resource.RLIMIT_CORE, (0, 0))', 'pass'),
    ('the stick does not note what it signed', '    write(log, (json', '    0 and write(log, (json'),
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
    ('a stop does not name the uploaded file', 'already"] if a.one_stick and made else [])', 'already"] if False else [])'),
    ('a full disk leaves a part of the safe file', '    finally:\n        new.unlink(missing_ok=True)', '    finally:\n        pass'),
    ('copy does not read the new stick again', '        ask_passphrase(plugged_again(new, f"NEW {kind} stick ({top.name})"))\n', ''),
    ('copy forgets which file belongs to the keys', 'source.public, phrase, source.about.get("safe_file"), in_use', 'source.public, phrase, None, in_use'),
    ('a working stick from the safe copy gets the spare', 'new = write_stick(top, kind, keys,', 'new = write_stick(top, source.kind, keys,'),
    ('a working stick from the safe copy has the passphrase of that copy', 'phrase = give_passphrase("working", "working stick") if kind != source.kind else source.passphrase', 'phrase = source.passphrase'),
    ('copy says to delete the keys on the only other stick', ' [source] if disk else [], [disk] if disk else [])\n', ' [source] if disk else [], [disk] if disk else [], " If you have only one: delete the folder.")\n'),
    ('copy waits for the source to be taken out', 'if is_stick(d / FOLDER, stick.id)), None)', 'if is_stick(d / FOLDER, stick.id) or (d / FOLDER).exists()), None)'),
    ('a copy that stops does not say which folder is unfinished', 'on the NEW stick ({top.name}). {TRASH} " if new else "")', 'on the NEW stick ({top.name}). {TRASH} " if False else "")'),
    ('a stick with keys is taken for a new one', '        elif (there := found[int(got) - 1] / FOLDER).exists():', '        elif (there := found[int(got) - 1] / FOLDER) and False:'),
    ('a changed file is noted as the right one', '    stick.name, stick.about["safe_file"] = "safe copy", digest or ""', '    stick.name, stick.about["safe_file"] = "safe copy", hashlib.sha256(data).hexdigest()'),
    ('check takes a file that was here before', '    since = file_time()\n    say(f"\\nNow the safe copy', '    since = 0\n    say(f"\\nNow the safe copy'),
    ('check calls the file good that it did not see', '    while answer("Press Enter when it is downloaded, or type skip: ") != "skip":', '    seen(stick)\n    while answer("Press Enter when it is downloaded, or type skip: ") != "skip":'),
    ('check of the file does not open it', '            tried(file)\n            return seen(stick)', '            return seen(stick)'),
    ('sign does not ask for a safe copy that nobody has seen', '        day, old = "", True', '        day, old = "", False'),
    ('sign does not ask for a safe copy after a long time', '< 60 * 86400', '< 60000 * 86400'),
    ('sign believes a day in the future', 'not -2 * 86400 <', 'not -10**12 <'),
    ('the question and the passphrase share a line', 'input(f"{question}\\n{mark}")', 'input(question)'),
    ('in a narrow window only one line is taken away', '{-(-len(line) // (shutil.get_terminal_size().columns or 80))}', '{1}'),
    ('Ctrl and C leaves the passphrase on the screen', '        print("\\r\\033[J", end="", flush=True)\n        raise', '        raise'),
    ('Ctrl and C leaves half a folder on a stick', '    except BaseException as e:                                      # Ctrl and C too', '    except OSError as e:  # '),
    ('a changed project keeps the last copy from being doubled', '        ask("\\nA copy of these keys does no harm. Make it?", "yes")', '        raise'),
    ('a list of another form ends in a traceback', 'except (OSError, ValueError, KeyError, TypeError) as e:\n        return say(f"NOT', 'except OSError as e:\n        return say(f"NOT'),
    ('two runs give the file one name', '{SAFE_FILE}-{digest[:6] or \'…\'}.zip', '{SAFE_FILE}.zip'),
    ('a stick that keeps the keys is called empty', '            shutil.rmtree(folder)\n', '            shutil.rmtree(folder, ignore_errors=True)\n'),
    ('nobody says which paper of a stopped copy is torn up', 'if kind != source.kind else "") +\n            f\'The copy', 'if False else "") +\n            f\'The copy'),
    ('a stopped copy between two good ones has a paper torn up', 'with {STARTED}. \' if kind != source.kind else "")', 'with {STARTED}. \' if True else "")'),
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
    ('the papers of a make that stopped early are not named', 'f"Tear up every paper with {STARTED} on it, only those, and start again.', 'f"'),
    ('Ctrl and \\ ends it without tidying up', 'signal.SIGINT, signal.SIGQUIT, ', 'signal.SIGINT, '),
    ('a folder that cannot be written is found out too late', '    write(unready, b"")  ', '    0 and write(unready, b"")  '),
    ('a new stick signs other images under a signed version', '            if there != digests.get(name):', '            if False:'),
    ('only dev is asked for earlier signatures', 'for ref in (f"v{a.version}", "dev", "main"):', 'for ref in ("dev",):'),
    ('a broken answer counts as no signatures', '        if e.code == 404:\n            return {}\n', '        return {}\n'),
    ('a second make replaces the key that the project has', '    before = first_time()\n', '    before = on_github()\n'),
    ('a second make goes on when GitHub gives no answer', '        if getattr(e, "code", None) != 404:', '        if False:'),
    ('a second make does not ask before it replaces the key on GitHub', '    elif DEV_SECRET in have:', '    elif False:'),
    ('the public halves are there before GitHub has the key', '        to_github(secret)\n        os.replace(unready, out) ', '        os.replace(unready, out)\n        to_github(secret) # '),
    ('Enter is enough for the way by hand', '            elif DEV_SECRET in now and now[DEV_SECRET] != (before or {}).get(DEV_SECRET):', '            elif True:'),
    ('an earlier key counts for the way by hand', ' and now[DEV_SECRET] != (before or {}).get(DEV_SECRET):', ':'),
    ('an earlier key counts when gh could not tell before', 'if now is None or before is None and DEV_SECRET in now:', 'if now is None:'),
    ('Enter is enough when gh cannot tell', 'updated just now? Type yes if it does: ") == "yes":', 'updated just now? Type yes if it does: ") != "no":'),
    ('a second make does not ask when gh cannot tell', '    if (have := on_github()) is None:', '    if (have := on_github()) is None and False:'),
    ('a closed window ends it without tidying up', '    end_like_ctrl_c()\n', ''),
    ('a second signal ends the tidying up', '    for s in SIGNALS:\n        signal.signal(s, signal.SIG_IGN)', '    pass'),
    ('a window that is gone ends in a traceback', '    with contextlib.suppress(OSError):                              # the window may be gone', '    if True:'),
    ('a stick that is left out is not named', '            if usb_disk(d) is None:', '            if False:'),
    ('a changed key file may take all memory', '    resource.setrlimit(resource.RLIMIT_AS,', '    0 and resource.setrlimit(resource.RLIMIT_AS,'),
    ('make goes on although GitHub has lost its first key', '        there = OLD_SECRET in have\n', '        there = True\n'),
    ('make goes on although nobody sees the first key in the list', 'Type yes or no: ") == "yes"', 'Type yes or no: ") != ""'),
    ('nobody says that the page for secrets can delete the first key', '    elif before and now.get(OLD_SECRET) != before[OLD_SECRET]:', '    elif False:'),
    ('a first key that was replaced during make is not noticed', 'now.get(OLD_SECRET) != before[OLD_SECRET]:', 'OLD_SECRET not in now:'),
    ('the developer key goes to GitHub in the place of the first key', 'OLD_SECRET, DEV_SECRET = "TGOS_SIGNING_KEY", "TGOS_DEV_SIGNING_KEY"', 'OLD_SECRET, DEV_SECRET = "TGOS_SIGNING_KEY", "TGOS_SIGNING_KEY"'),
    ('make does not say that the first key has to stay', '        f"The secret {OLD_SECRET} stays on GitHub. Never delete or replace it, and never delete the repository:', '        f"GitHub:'),
    ("a version with the first keys is signed with the stick's", '        raise Stop(f"{version} still ships the first keys', '        0 and Stop(f"{version} still ships the first keys'),
    ('the file does not say that GitHub has to sign along', '"github_signs_for": along', '"github_signs_for": []'),
    ('PCs that no key reaches are left behind without a word', '(told := sorted(a.leave_behind or [], key=number)) not in (behind, alone)', '(told := sorted(a.leave_behind or [], key=number)) not in (behind, alone, [])'),
    ('--leave-behind takes versions that are reached', '(told := sorted(a.leave_behind or [], key=number)) not in (behind, alone)', '(told := sorted(a.leave_behind or [], key=number)) not in (behind, alone, told)'),
    ('a lost first key cannot be left behind', ') not in (behind, alone):', ') != behind:'),
    ("GitHub's key is asked for PCs that are left behind", '[v for v in alone if v not in told]', 'alone'),
    ('make calls a stick with worthless keys one to destroy', 'in_use and any(', 'any('),
    ('copy calls a stick with keys that PCs trust worthless', 'source.about.get("safe_file"), in_use=True)', 'source.about.get("safe_file"))'),
    ('a command that it shows breaks at a space in the name of the stick', "shlex.quote(str(stick.folder / 'update-keys.py'))", "str(stick.folder / 'update-keys.py')"),
    ('the command for a second stick breaks at a space', "'copy --keys ' + shlex.quote(str(stick.folder))", "'copy --keys ' + str(stick.folder)"),
    ('sign has the stick taken out before the check that needs it', ' if old else f"\\n{TAKE_OUT}")', ' if old else "") + f"\\n{TAKE_OUT}"'),
    ('a program without keys next to it sounds like broken keys', '    if not given and not (here / "keys.json").exists():', '    if False:'),
    ('a passphrase that is typed at another question stays on the screen', '    wipe(question.rsplit("\\n", 1)[-1] + text)\n', ''),
    ('a passphrase is an answer to another question', 'if len(as_written(text)) < 16:', 'if True:'),
    ('what is typed while it waits is shown', 'before[3] & ~termios.ECHO', 'before[3]'),
    ('what is typed while it waits is the next answer', 'termios.TCSAFLUSH', 'termios.TCSANOW'),
    ('a stick that can only be read is taken', '.f_flag & os.ST_RDONLY:', '.f_flag & 0:'),
    ('a stick that takes no folder ends in an error without a word', '    except OSError as e:                                            # full', '    except ZeroDivisionError as e:                                  # full'),
    ('the file of another run counts as checked', 'if file.public != stick.public:', 'if False:'),
    ('it does not say from which run the keys on a stick are', 'is there already{made_on(there)}. This', 'is there already. This'),
    ('nobody asks for a look when GitHub gives no last answer', '        say(f"\\nOne last look', '        0 and say(f"\\nOne last look'),
    ('a stopped make does not say that the file can be in Downloads, too', 'if it is in your cloud drive or in {downloads()} already', 'if it is in your cloud drive already'),
]
SCRIPTS = [                                                       # the same for GitHub's scripts: (what, file, old, new)
    ('a version gets its number before it was judged', 'sign-in-container.sh', '  judge "$1" "build-$RUN" ||', '  true ||'),
    ('the first image is published before the second is judged', 'sign-in-container.sh', 'ready tgos "$D_tgos" && ready tgos-nvidia "$D_nvidia" && publish tgos "$D_tgos" && publish', 'ready tgos "$D_tgos" && publish tgos "$D_tgos" && ready tgos-nvidia "$D_nvidia" && publish'),
    ("GitHub's signature is left out", 'sign-in-container.sh', '  if (( KEY )); then skopeo copy', '  if false; then skopeo copy'),
    ("GitHub's signature is made for the name of the upload", 'sign-in-container.sh', '--sign-identity "$ref:$VER"', '--sign-identity "$ref:build-$RUN"'),
    ('nobody looks whether the upload is the tested image', 'sign-in-container.sh', '"docker://$ref:build-$RUN")" == "$2" ]] ||', '"docker://$ref:build-$RUN")" ]] ||'),
    ('a version that is signed by the secret alone is not judged', 'sign-in-container.sh', '  (( HAND )) || judge "$1" "$VER"', '  true'),
    ('a key that did not sign is not tried', 'sign-in-container.sh', 'if accepts "$OTHER" "$1:$2" 2>/keys/err; then', 'if false; then'),
    ('the first key stays in the environment of every program', 'sign-in-container.sh', 'unset SIGNING_KEY\n', ''),
    ('the two keys stay in the environment of every program', 'dev-in-container.sh', 'unset DEV_SIGNING_KEY SIGNING_KEY\n', ''),
    ('a version that was left behind on purpose keeps stable from moving', 'stable-in-container.sh', '      if left "$now"; then', '      if false; then'),
    ('stable cuts PCs off that nobody has named', 'stable-in-container.sh', '(sign --leave-behind)" >&2; return 1; }', '(sign --leave-behind)" >&2; }'),
    ('stable cannot go back past a change of keys', 'stable-in-container.sh', '{ [[ -n "$now" ]] && ! newest "$now" "$VERSION"; } ||', ''),
    ('one named version stands for all with the same keys', 'stable-in-container.sh', '"left" if set(g) <= left', '"left" if set(g) & left'),
    ('stable is not told whom a version leaves behind', 'stable.sh', '-e LEFT="$LEFT"', '-e LEFT="[]"'),
    ('signatures on the branches are not found', 'common.sh', 'for branch in dev main; do', 'for branch in dev; do'),
    ('GitHub signs along although nobody asked for it', 'sign.sh', '    unset SIGNING_KEY\n', '    :\n'),
    ('a version that needs the first key goes on without it', 'sign.sh', '  elif [[ -z "${SIGNING_KEY:-}" ]]; then', '  elif false; then'),
    ('the newest developer build cuts PCs off as long as it is their only way', 'dev-in-container.sh', '    [[ "$ONLY_WAY" == 0 ]] || { echo "$other', '    true || { echo "$other'),
    ('a first key that somebody has replaced stops the developer builds for everybody', 'dev-in-container.sh', '    [[ "$ONLY_WAY" == 0 ]] || { echo "$other', '    false || { echo "$other'),
    ('a first key that is no key stops the developer builds for everybody', 'dev-in-container.sh', '"${#WITH[@]}" == 2 && "$ONLY_WAY" == 0 ]]', '1 == 2 ]]'),
    ('a developer key that is no key is only a warning', 'dev-in-container.sh', '[[ "$key" == SIGNING_KEY && ', '[[ '),
    ('latest moves before the keys were tried', 'dev-in-container.sh', '"docker://$ref@$digest" "docker://$ref:$COMMIT" ||', '"docker://$ref@$digest" "docker://$ref:latest" ||'),
    ('a missing first key does not stop the developer builds in time', 'dev.sh', '  [[ "$ONLY_WAY" == 0 ]] || { echo "$GONE', '  true || { echo "$GONE'),
    ('a version that is not out yet counts as a way', 'dev.sh', ' and n(v) < n(sys.argv[3])', ''),
    ('a version with the first keys counts as a way', 'dev.sh', 'json.dumps(e["keys"]) != sys.argv[2] and n(v)', 'v != "0.1.10" and n(v)'),
]


def tried(number, fault):
    what, file, old, new = fault
    d = S / f"fault-{number}"
    shutil.copytree(REPO, d, ignore=shutil.ignore_patterns(".git", "evidence", "__pycache__"), symlinks=True)
    (d / file).write_text((d / file).read_text().replace(old, new))
    tests = ["tests/test_update_keys.py"] if file == PROGRAM else ["tests/test_update_keys.py", "tests/test_update_source.py", "-k", "not the_rule_about_the_first_key"]
    p = subprocess.run(["timeout", "150", sys.executable, "-m", "pytest", "-q", "-x", "-p", "no:cacheprovider", f"--basetemp={d}/tmp", *tests], cwd=d, env=os.environ | {"PYTHONPATH": "src"}, capture_output=True, text=True)
    shutil.rmtree(d)
    return p.returncode in (1, 124), "the tests do not end" if p.returncode == 124 else next((x.split(" ")[1].split("::")[1] for x in p.stdout.splitlines() if x.startswith("FAILED")), "")


PROGRAM = "tools/update-keys.py"
ALL = [(what, PROGRAM, old, new) for what, old, new in FAULTS] + [(what, ".github/scripts/" + file, old, new) for what, file, old, new in SCRIPTS]
if wrong := [(what, n) for what, file, old, _ in ALL if (n := (REPO / file).read_text().count(old)) != 1]:
    sys.exit(f"these faults do not fit the program any more: {wrong}")
ALL = [f for f in ALL if len(sys.argv) < 3 or sys.argv[2] in f[0]]
with concurrent.futures.ThreadPoolExecutor(6) as pool:
    if any(noticed for noticed, _ in pool.map(tried, range(6), [("nothing", file, "from __future__", "from __future__") for file in (PROGRAM, ".github/scripts/attach.py")] * 3)):
        sys.exit("the tests fail on the program as it is, so this says nothing")
    got = list(pool.map(tried, range(len(ALL)), ALL))
for (what, *_), (noticed, test) in zip(ALL, got):
    print(f"{'noticed    ' if noticed else 'NOT NOTICED'}  {what}  ({test})")
print(f"{sum(n for n, _ in got)} of {len(ALL)} faults were noticed")
