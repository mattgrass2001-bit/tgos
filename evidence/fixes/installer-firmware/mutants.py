#!/usr/bin/env python3
"""Planted faults for E-270 (KI-06) and E-272 (KI-118): in tools/installer-firmware-check.py, in lab/image-iso.sh's ISO builds and in image/installer/bib-defs.
Each fault goes into a copy of those files and of tests/test_installer_firmware.py, then the tests run and must fail. A copy without a
fault runs first and must pass; a fault that does not compile (Python) or parse (bash -n) counts as void, not as caught. Usage, from
the repository's root: python3 evidence/fixes/installer-firmware/mutants.py > evidence/fixes/installer-firmware/mutants.txt"""
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

REPO = Path(__file__).resolve().parents[3]
TEST = "tests/test_installer_firmware.py"
TOOL = "tools/installer-firmware-check.py"
SCRIPT = "lab/image-iso.sh"
FEDORA = "image/installer/bib-defs/fedora/imagetypes.yaml"
COPY = (TEST, TOOL, SCRIPT, "image/installer/bib-defs")
MUTANTS = [
    # what counts as firmware
    (TOOL, "Tegra folders count as NVIDIA's discrete chips", r'"nvidia (discrete)", re.compile(r"nvidia/(?:g[kmpvh]1\d\d|gm2\d\d|tu1\d\d|ga1\d\d|ad1\d\d|gb[12]\d\d)/.+[^/]$")',
     r'"nvidia (discrete)", re.compile(r"nvidia/[^/]+/.+[^/]$")'),
    (TOOL, "the USB-C controller's tu10x counts as NVIDIA firmware (review L4)", r"|tu1\d\d|ga1\d\d|", r"|tu1\d\d|tu10x|ga1\d\d|"),
    (TOOL, "links and folders count as firmware files", '        if not m or kind != "f":', "        if not m:"),
    (TOOL, "firmware only under usr/lib, not lib", 'FIRMWARE_ROOT = re.compile(r"^(?:usr/)?lib/firmware/(.+)$")', 'FIRMWARE_ROOT = re.compile(r"^usr/lib/firmware/(.+)$")'),
    (TOOL, "xe is not required", '    ("xe", re.compile(r"xe/[^/]+$")),\n', ""),
    (TOOL, "nvidia-gpu-firmware is not required", 'PACKAGES = ("amd-gpu-firmware", "intel-gpu-firmware", "mt7xxx-firmware", "nvidia-gpu-firmware")',
     'PACKAGES = ("amd-gpu-firmware", "intel-gpu-firmware", "mt7xxx-firmware")'),
    # MediaTek Wi-Fi (E-272, KI-118)
    (TOOL, "mt7xxx-firmware is not required", 'PACKAGES = ("amd-gpu-firmware", "intel-gpu-firmware", "mt7xxx-firmware", "nvidia-gpu-firmware")',
     'PACKAGES = ("amd-gpu-firmware", "intel-gpu-firmware", "nvidia-gpu-firmware")'),
    (TOOL, "MediaTek's Wi-Fi firmware is not required", '    ("mediatek Wi-Fi", re.compile(r"mediatek/(?:mt7925/)?WIFI_RAM_CODE_MT79(?:61|22|25)[^/]*$")),\n', ""),
    (TOOL, "Bluetooth firmware counts as Wi-Fi", 'r"mediatek/(?:mt7925/)?WIFI_RAM_CODE_MT79(?:61|22|25)[^/]*$"', 'r"mediatek/(?:mt7925/)?(?:WIFI|BT)_RAM_CODE_MT79(?:61|22|25)[^/]*$"'),
    (TOOL, "MT7921's firmware (named MT7961) does not count", 'WIFI_RAM_CODE_MT79(?:61|22|25)[^/]*$', 'WIFI_RAM_CODE_MT79(?:21|22|25)[^/]*$'),
    (TOOL, "MT7925's folder is not looked in", 'r"mediatek/(?:mt7925/)?WIFI_RAM_CODE', 'r"mediatek/WIFI_RAM_CODE'),
    (TOOL, "the initrd must have Wi-Fi firmware too", '        if fam in INSTALL_IMG_ONLY and label != "install.img":\n            continue\n', ""),
    (TOOL, "install.img need not have Wi-Fi firmware", '        if fam in INSTALL_IMG_ONLY and label != "install.img":', '        if fam in INSTALL_IMG_ONLY:'),
    (TOOL, "a missing package is reported but not counted", "            ok = p in packages\n            missing += not ok\n", "            ok = p in packages\n"),
    (TOOL, "a missing firmware family is reported but not counted", "        ok = counts[fam] > 0\n        missing += not ok\n", "        ok = counts[fam] > 0\n"),
    (TOOL, "the initrd's result is left out", '    got, n = judge("initrd", initrd_names(initrd.read_bytes()))\n    lines += got\n    missing += n\n',
     '    got, n = judge("initrd", initrd_names(initrd.read_bytes()))\n    lines += got\n'),
    (TOOL, "the drivers' list takes links too", '    files = [n for n, kind in names if kind == "f"]\n    kernels', "    files = [n for n, kind in names]\n    kernels"),
    (TOOL, "a folder counts as a Wi-Fi driver", '    files = [n for n, kind in names if kind == "f"]\n    return sorted(d for d in WIFI_DRIVERS',
     "    files = [n for n, kind in names]\n    return sorted(d for d in WIFI_DRIVERS"),
    (TOOL, "the Wi-Fi drivers are not reported", "    lines.append(f\"      MediaTek Wi-Fi drivers: {' '.join(wifi_drivers(names)) or 'none'}\")\n", ""),
    # reading the initrd
    (TOOL, "only the first archive of the initrd is read", "            pos = len(blob) - len(d.unused_data)", "            pos = len(blob)"),
    (TOOL, "regular files are taken for links", 'KINDS = {0o100000: "f", 0o120000: "l", 0o040000: "d"}', 'KINDS = {0o100000: "l", 0o120000: "f", 0o040000: "d"}'),
    (TOOL, "a cut cpio archive is read as if whole", "        if end > len(data):\n", "        if False:\n"),
    (TOOL, "an unknown format is skipped", '            raise Unreadable(f"the initrd has something that is neither cpio', '            break\n            raise Unreadable(f"the initrd has something that is neither cpio'),
    (TOOL, "an empty initrd passes as read", '    if not archives:\n        raise Unreadable("the initrd is empty")', "    pass"),
    (TOOL, "./ is not taken off the names", '(n[2:] if n.startswith("./") else n.lstrip("/"), kind)', "(n, kind)"),
    # reading install.img and its rpm database
    (TOOL, "a link's name keeps its target", '            path = path.split(" -> ", 1)[0]', "            pass"),
    (TOOL, "a system without usr/ passes", '    if not any(n.startswith("usr/") for n, _ in names):', "    if False:"),
    (TOOL, "a number is read as a package name", '                if tag in tags and typ == 6:', "                if tag in tags:"),
    (TOOL, "a broken rpm database is not an error", "    except (sqlite3.Error, struct.error, ValueError) as e:", "    except ZeroDivisionError as e:"),
    (TOOL, "an empty rpm database passes as read (review L4)", '    if not out:\n        raise Unreadable("the rpm database has no packages")', "    pass"),
    (TOOL, "unsquashfs extracts extended attributes (review L5)", '["unsquashfs", "-no-xattrs", "-d", "R", "-lls", str(img)]', '["unsquashfs", "-d", "R", "-lls", str(img)]'),
    (TOOL, "another error ends the check without an answer (review L3)", "    except Exception as e:", "    except Unreadable as e:"),
    (TOOL, "install.img without an rpm database is checked anyway", '    if (RPMDB, "f") not in names:\n        raise', '    if False:\n        raise'),
    # reading the ISO
    (TOOL, "a part's offset is carried into the next part", "            n -= k\n            off = 0\n", "            n -= k\n"),
    (TOOL, "names are compared with their case", '.decode("latin-1").lower() == part.lower()]', '.decode("latin-1") == part]'),
    (TOOL, "a file in several extents is read as one", "        if len(hits) > 1 or hits[0][2] & 0x80:", "        if False:"),
    (TOOL, "a folder is taken for the file", '    if flags & 2:\n        raise Unreadable(f"/{path} is a folder")', "    pass"),
    (TOOL, "reads past the end are allowed", "        if off < 0 or n < 0 or off + n > self.size:", "        if off < 0 or n < 0:"),
    # the answer
    (TOOL, "a missing thing still exits 0", '        print(f"RESULT: FAIL, {missing} missing: the installer would start without some of its firmware (KI-06, KI-118)")\n        return 1',
     '        print(f"RESULT: FAIL, {missing} missing: the installer would start without some of its firmware (KI-06, KI-118)")\n        return 0'),
    (TOOL, "an unreadable file exits 1", '        print("RESULT: could not be checked")\n        return 2', '        print("RESULT: could not be checked")\n        return 1'),
    (TOOL, "the temporary folder is left", '    with tempfile.TemporaryDirectory(prefix="tgos-fwcheck-", dir=os.environ.get("TMPDIR") or "/var/tmp") as tmp:',
     '    if tmp := tempfile.mkdtemp(prefix="tgos-fwcheck-", dir=os.environ.get("TMPDIR") or "/var/tmp"):'),
    (TOOL, "a wrong option is taken for an ISO", '        elif args and not any(a.startswith("-") for a in args):', "        elif args:"),
    # lab/image-iso.sh
    (SCRIPT, "the disk image gets the definitions too", '  if [[ "$type" == anaconda-iso ]]; then\n    # The installer', '  if true; then\n    # The installer'),
    (SCRIPT, "the ISO builds do not get the definitions", "    defs=(-v \"$BIB_DEFS:/tgos-bib-defs:ro\" -e IMAGE_BUILDER_EXPERIMENTAL=yamldir=/tgos-bib-defs)\n", ""),
    (SCRIPT, "image-builder is not told to print its warnings", "    level=(--log-level info)\n", ""),
    (SCRIPT, "the definitions are given after the image's name", '"${cfgargs[@]}" "${defs[@]}" \\\n    "$BIB" "${level[@]}" build',
     '"${cfgargs[@]}" \\\n    "$BIB" "${level[@]}" "${defs[@]}" build'),
    (SCRIPT, "a build that did not read the definitions goes on", '  if ! grep -qF "$BIB_DEFS_READ" "$logf"; then', '  if false; then'),
    (SCRIPT, "a failed firmware check goes on", '  if ! python3 -I "$REPO/tools/installer-firmware-check.py" "$iso"', '  if false && python3 -I "$REPO/tools/installer-firmware-check.py" "$iso"'),
    (SCRIPT, "a failed ISO keeps its name", '    tail -20 "$EVID/installer-firmware-$name.txt" >&2\n    mv -f "$iso" "$iso.FAILED-firmware-check"\n',
     '    tail -20 "$EVID/installer-firmware-$name.txt" >&2\n'),
    (SCRIPT, "an ISO built without the definitions keeps its name (review L1)",
     '  if ! grep -qF "$BIB_DEFS_READ" "$logf"; then   # the ISO is moved aside in both cases, so that no later step takes it for a good one\n    mv -f "$iso" "$iso.FAILED-firmware-check"\n',
     '  if ! grep -qF "$BIB_DEFS_READ" "$logf"; then\n'),
    (SCRIPT, "a new bootc-image-builder with the old definitions (review M3)", "bootc-image-builder@sha256:851523884a476a8131415c07084bd73d8d7d9ed084e3d3faf210feda59b64332\nIMAGE=",
     "bootc-image-builder@sha256:951523884a476a8131415c07084bd73d8d7d9ed084e3d3faf210feda59b64332\nIMAGE="),
    (SCRIPT, "the ISOs are not checked", '  [[ "$type" != anaconda-iso ]] || check_installer_firmware "$name" "$OUT/$final" "$logf"\n', ""),
    (SCRIPT, "the definitions used are not recorded", '  bib_defs_sums >"$EVID/bib-defs-$name.sha256" || die "cannot list $BIB_DEFS"\n', ""),
    (SCRIPT, "the total of the definitions is of the wrong text", '"$list" "$(sha256sum <<<"$list" | cut', '"$list" "$(sha256sum <<<"x$list" | cut'),
    # image/installer/bib-defs
    (FEDORA, "a fifth package is added", "            - nvidia-gpu-firmware  # TGOS",
     "            - nss-tools-firmware  # TGOS (KI-06): graphics firmware, as in Fedora's own installer platform above\n            - nvidia-gpu-firmware  # TGOS"),
    (FEDORA, "mt7xxx-firmware is not added", "            - mt7xxx-firmware  # TGOS (KI-118): MediaTek Wi-Fi firmware, as in Fedora's own installer platform above\n", ""),
    (FEDORA, "an upstream line is changed without a mark", "            - linux-firmware\n", "            - linux-firmware-whence\n"),
    (FEDORA, "the mark is put on an upstream line", "            - linux-firmware\n", "            - linux-firmware  # TGOS (KI-06): x\n"),
    (FEDORA, "a package goes to Fedora's own installer list instead", "            - amd-gpu-firmware  # TGOS (KI-06): graphics firmware, as in Fedora's own installer platform above\n", ""),
]


def copy(tmp: str) -> Path:
    w = Path(tmp) / "w"
    for f in COPY:
        (w / f).parent.mkdir(parents=True, exist_ok=True)
        (shutil.copytree if (REPO / f).is_dir() else shutil.copy2)(REPO / f, w / f)
    return w


def run(w: Path) -> subprocess.CompletedProcess:
    return subprocess.run([sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", "-x", TEST], cwd=w, capture_output=True,
                          text=True, timeout=600)


def main() -> int:
    with tempfile.TemporaryDirectory(prefix="tgos-mutant-") as tmp:
        r = run(copy(tmp))
        print(f"without a fault: {(r.stdout.strip().splitlines() or ['?'])[-1]}")
        if r.returncode:
            print("the copy without a fault fails: no planted fault can be judged")
            return 1
    caught = void = 0
    for f, name, a, b in MUTANTS:
        with tempfile.TemporaryDirectory(prefix="tgos-mutant-") as tmp:
            w = copy(tmp)
            p = w / f
            s = p.read_text()
            if s.count(a) != 1:
                print(f"NOT APPLIED  {name} ({s.count(a)} matches)")
                continue
            p.write_text(s.replace(a, b))
            check = [sys.executable, "-m", "py_compile", str(p)] if f.endswith(".py") else ["bash", "-n", str(p)] if f.endswith(".sh") else ["true"]
            if subprocess.run(check, capture_output=True).returncode != 0:
                void += 1
                print(f"VOID         {name} (does not compile)")
                continue
            r = run(w)
            if r.returncode:
                caught += 1
                failed = next((ln for ln in r.stdout.splitlines() if ln.startswith(("FAILED", "ERROR"))), "?")
                print(f"caught       {f}: {name}: {failed.split(' - ')[0]}")
            else:
                print(f"NOT CAUGHT   {f}: {name}")
    print(f"{caught} of {len(MUTANTS)} planted faults caught, {void} void")
    return 0 if caught == len(MUTANTS) else 1


if __name__ == "__main__":
    sys.exit(main())
