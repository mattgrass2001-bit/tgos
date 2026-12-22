#!/usr/bin/env python3
"""faults.py REPO PYTHON [N...]: one fault at a time in the new code of E-314 and E-315, in a copy; each must make a test fail. (Most are the
second reviewer's.) With numbers, only those faults, from 0."""
import concurrent.futures
import os
import shutil
import subprocess
import sys
import tempfile

K, F = "image/files/usr/libexec/tgos/tgos-keep-version", "image/files/usr/libexec/tgos/tgos-failed-updates"
J, U = "image/files/usr/share/ublue-os/just/60-custom.just", "src/tgos/dashboard/updates.py"
S, B = "image/files/usr/lib/systemd/system/tgos-keep-version.service", "image/build/build.sh"
TESTS = [f"tests/test_{n}.py" for n in ("keep_version", "failed_updates", "unfinalized_trigger", "dashboard_updates", "update_source")]
FAULTS = [
    (K, 'if d["stateroot"] == here]', 'if True]'),
    (K, 'except subprocess.CalledProcessError:              # no such key', 'except KeyError:              # no such key'),
    (K, 'timeout: int = 20', 'timeout: int = 2000'),
    (K, 'BOOT_MARGIN = 64 << 20', 'BOOT_MARGIN = 0'),
    (K, 'for n in ("vmlinuz", "initramfs.img")', 'for n in ("vmlinuz",)'),
    (K, 'if any(len(have) == len(files) and all(', 'if any(all('),
    (K, 'if at is None or at["staged"]:', 'if at is None:'),
    (K, 'if d["booted"] or deployments()[0]["id"] == d["id"] or not pin(d, False)', 'if deployments()[0]["id"] == d["id"] or not pin(d, False)'),
    (K, 'if d["booted"] or deployments()[0]["id"] == d["id"] or not pin(d, False)', 'if d["booted"] or not pin(d, False)'),
    (K, 'in (0, written(d))]', 'is not None]'),
    (K, 'in (0, written(d))]', 'in (written(d),)]'),
    (K, 'if k in pins}', 'if True}'),
    (K, '    if noted_ != was:', '    if False:'),
    (K, 'disk_short(DISK // 2)', 'disk_short(DISK)'),
    (K, '                del noted_[d["id"]]\n', '                pass\n'),
    (K, 'no = {"", digest[new["id"]], *skip}', 'no = {digest[new["id"]], *skip}'),
    (K, 'no = {"", digest[new["id"]], *skip}', 'no = {"", *skip}'),
    (K, 'no = {"", digest[new["id"]], *skip}', 'no = {"", digest[new["id"]]}'),
    (K, 'if d["booted"] or (d["pinned"] and d not in mine)]', 'if d["booted"] or d["pinned"]]'),
    (K, 'if d["booted"] or (d["pinned"] and d not in mine)]', 'if d["booted"]]'),
    (K, 'keep = next(iter(mine), None)', 'keep = None'),
    (K, 'if digest[running["id"]] in skip else', 'if False else'),
    (K, 'good(d) and not newer(d, running) and', 'good(d) and'),
    (K, '(d in after or newer(running, d))', '(d in after)'),
    (K, '(d in after or newer(running, d))', 'True'),
    (K, 'note({d["id"]: 0 for d in (*mine, keep)})', 'note({d["id"]: written(d) for d in (*mine, keep)})'),
    (K, 'if d is not keep and pin(d, False) and not why', 'if d is not keep and pin(d, False)'),
    (K, 'if d is not keep and pin(d, False) and not why', 'if False'),
    (K, 'if d["pinned"] and d["id"] in ours})', 'if d["id"] in ours})'),
    (K, 'and new["finalization-locked"])', 'and False)'),
    (K, 'RESERVE = 0.03', 'RESERVE = 0.02'),
    (K, 'except (OSError, subprocess.SubprocessError, ValueError, KeyError, TypeError) as exc:\n        said',
     'except (OSError, subprocess.SubprocessError, ValueError, KeyError) as exc:\n        said'),
    (K, 'if doc["format"] == FORMAT else {}', 'if True else {}'),
    (F, 'm[1] in (digest(d)[7:], d.get("checksum"))', 'm[1] in (digest(d)[7:],)'),
    (F, 'm[1] in (digest(d)[7:], d.get("checksum"))', 'm[1] in (d.get("checksum"),)'),
    (F, 'and not d.get("booted") and not d.get("staged")), None)', 'and not d.get("booted")), None)'),
    (F, 'and not d.get("booted") and not d.get("staged")), None)', 'and not d.get("staged")), None)'),
    (F, '    for _ in range(2):\n        try:\n            deps', '    for _ in range(1):\n        try:\n            deps'),
    (F, 'if me is None or next_start(deps) is me:', 'if me is None:'),
    (F, 'if loaded(deps) is not None:                    # set-default would drop it', 'if False:                    # set-default would drop it'),
    (F, '"set-default", str(i)], 120)\n            now', '"set-default", str(i)], 5)\n            now'),
    (F, 'except (OSError, subprocess.SubprocessError, ValueError, KeyError) as exc:\n            log(4, f"the running',
     'except (OSError, subprocess.SubprocessError) as exc:\n            log(4, f"the running'),
    (F, '    if grub:\n        put_first()', '    if True:\n        put_first()'),
    (F, '    if grub:\n        put_first()', '    if False:\n        put_first()'),
    (F, 'if EXPECTED.search(grub) else failed_one(deps)', 'or failed_one(deps)'),
    (F, 'if EXPECTED.search(grub) else failed_one(deps)', 'if grub else failed_one(deps)'),
    (F, 'and d is not wanted and d.get("staged") is not True]', 'and d is not wanted]'),
    (F, 'and d is not wanted and d.get("staged") is not True]', 'and d.get("booted")]'),
    (F, 'another = wanted if digest(wanted) and not twins else None', 'another = wanted if not twins else None'),
    (F, 'another = wanted if digest(wanted) and not twins else None', 'another = wanted if digest(wanted) else None'),
    (F, 'if said and next_starts_counted(wanted)', 'if next_starts_counted(wanted)'),
    (F, 'kind, left = "start_count_ended", another', 'kind, left = "start_count_ended", wanted'),
    (F, 'kind, left = "not_started", another', 'kind, left = "not_started", wanted'),
    (F, '    if ended and other is None:\n', '    if other is None and grub:\n'),
    (F, 'if booted is not rest[0] and digest(rest[0]) != digest(booted):', 'if booted is not rest[0]:'),
    (F, 'next((d for d in others if digest(d) not in skipped), others[0] if others else None)', '(others[0] if others else None)'),
    (F, 'others[0] if others else None)      # one', 'None)      # one'),
    (F, 'if other is None and booted is not rest[0]:', 'if other is None and False:'),
    (F, 'digest(first) != digest(deps[i]) or loaded(deps) is not None:', 'digest(first) != digest(deps[i]):'),
    (F, 'third = next((d for d in rest if digest(d) not in skipped and', 'third = next((d for d in rest if'),
    (F, '"last": staged or bad}', '"last": bad}'),
    (F, 'if p["restart"] or p["drop"] else ""', 'if p["restart"] else ""'),
    (F, '    if twin(doc["deployments"]):\n', '    if False:\n'),
    (F, '"instead": twin(deps)', '"instead": ""'),
    (F, 'None)) in {e["digest"] for e in entries}:', 'None)) in {}:'),
    (J, '.[([.[] | .booted] | index(true)):]', '.[0:]'),
    (J, 'if any($o[]; .pinned == true) then empty', 'if false then empty'),
    (J, 'map(select(IN($o[])))', 'map(.)'),
    (U, 'if v.back_missing else ""', 'if False else ""'),
    (U, 'if back.get("instead") else ""', 'if False else ""'),
    (U, 'do it again with \\"(ostree:2)\\"', 'do it again with \\"(ostree:1)\\"'),
    (S, 'TimeoutStopSec=90', 'TimeoutStopSec=9'),
    (S, 'PrivateMounts=yes\n', ''),
    (S, 'RequiresMountsFor=/sysroot /boot /var/lib/tgos', 'RequiresMountsFor=/sysroot /boot'),
    (B, 'tgos-count-next-starts.service tgos-keep-version.service', 'tgos-count-next-starts.service'),
]


def one(n):
    path, old, new = FAULTS[n]
    with tempfile.TemporaryDirectory() as tmp:
        copy = os.path.join(tmp, "repo")
        shutil.copytree(sys.argv[1], copy, symlinks=True, ignore=shutil.ignore_patterns("node_modules", "__pycache__"))
        with open(os.path.join(copy, path)) as f:
            text = f.read()
        if old not in text:
            return "NOT APPLIED"
        with open(os.path.join(copy, path), "w") as f:
            f.write(text.replace(old, new, 1))
        r = subprocess.run([sys.argv[2], "-m", "pytest", "-q", "-x", "-p", "no:cacheprovider", *TESTS], cwd=copy, capture_output=True, text=True,
                           env=dict(os.environ, PYTHONPATH="src", PYTHONDONTWRITEBYTECODE="1"))
        last = next((ln for ln in r.stdout.splitlines() if ln.startswith("FAILED")), "").split(" - ")[0]
        return f"found by {last.removeprefix('FAILED ')}" if r.returncode == 1 else f"SURVIVED (exit {r.returncode})"


with concurrent.futures.ThreadPoolExecutor(4) as pool:
    which = [int(n) for n in sys.argv[3:]] or range(len(FAULTS))
    results = list(pool.map(one, which))
for (path, old, new), said in zip((FAULTS[n] for n in which), results):
    show = lambda t: " ".join(t.split())[:100]  # noqa: E731
    print(f"{path.rsplit('/', 1)[1]}: {show(old)}  ->  {show(new) or '(removed)'}\n    {said}")
print(f"{sum(r.startswith('found') for r in results)} of {len(results)} faults found")
