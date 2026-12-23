#!/usr/bin/env python3
"""Plant one fault at a time in a copy of tools/update-keys.py and see whether tests/test_update_keys.py notices it (E-700).

  planted_faults.py SCRATCH-FOLDER          # about a minute; needs pytest and cryptography

These faults are in the checks that came after two reviews."""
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
    ('check does not notice other keys than the project\'s', 'if public != stick.public:\n        raise Stop("the project', 'if False:\n        raise Stop("the project'),
    ('finish takes two working sticks', 'and "safe" in (s.kind, first.kind)', 'and True'),
    ('finish takes two copies on one disk', 'usb_disk(d) != usb_disk(first.folder) and', 'True and'),
    ('finish does not look whether the secret is gone', 'if p.returncode or left.returncode or OLD_SECRET in left.stdout.split():', 'if p.returncode:'),
    ('finish does not look at the developer builds', '            check_rule(rule_in(registry, json.loads(registry.read("manifests", registry.digest("latest")))), first.public)', '            pass'),
    ('a crash may be written to a program', 'ctypes.CDLL(None).prctl(4, 0, 0, 0, 0)', 'pass'),
    ('a crash may be written to a file', 'resource.setrlimit(resource.RLIMIT_CORE, (0, 0))', 'pass'),
    ('the stick does not note what it signed', '    write(log, (json', '    0 and write(log, (json'),
    ('finish before 0.1.10 is what PCs get', 'number(version) < (0, 1, 10)', 'number(version) < (0, 1, 9)'),
    ('no network ends in a traceback', 'except (OSError, ValueError) as e: ', 'except ZeroDivisionError as e: '),
    ('a make that was stopped leaves its public halves', '        if made:\n            out.unlink', '        if False:\n            out.unlink'),
]


def tried(fault):
    what, old, new = fault
    d = S / f"fault-{FAULTS.index(fault)}"
    shutil.copytree(REPO, d, ignore=shutil.ignore_patterns(".git", "evidence", "__pycache__"), symlinks=True)
    text = (d / "tools/update-keys.py").read_text()
    assert text.count(old) == 1, (what, text.count(old))
    (d / "tools/update-keys.py").write_text(text.replace(old, new))
    p = subprocess.run([sys.executable, "-m", "pytest", "-q", "-x", "-p", "no:cacheprovider", "tests/test_update_keys.py"], cwd=d, env=os.environ | {"PYTHONPATH": "src"}, capture_output=True, text=True)
    shutil.rmtree(d)
    return p.returncode == 1, next((x.split(" ")[1].split("::")[1] for x in p.stdout.splitlines() if x.startswith("FAILED")), "")


with concurrent.futures.ThreadPoolExecutor(6) as pool:
    got = list(pool.map(tried, FAULTS))
for (what, *_), (noticed, test) in zip(FAULTS, got):
    print(f"{'noticed    ' if noticed else 'NOT NOTICED'}  {what}  ({test})")
print(f"{sum(n for n, _ in got)} of {len(FAULTS)} faults were noticed")
