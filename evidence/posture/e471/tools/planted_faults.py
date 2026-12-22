"""Planted faults for E-471 (D-216, KI-210, posture word version 2): each fault changes what the initrd's script writes about
the kernel, memory encryption and the devices of identity groups, or how the verifier reads and judges it, or how K-13
takes the measured line. Each must make the tests fail. A fault is one or more edits; each text to change must occur once
in its file. Run from the repository's root: python3 evidence/posture/e471/tools/planted_faults.py . [word ...]"""
import subprocess
import sys
from pathlib import Path

ROOT = Path(sys.argv[1])
S = "image/files/usr/lib/dracut/modules.d/99tgos-pin/tgos-measure-deployment.sh"
P, C = "src/tgos/policy/posture.py", "src/tgos/policy/checks.py"


def one(rel, old, new):
    return [(rel, old, new)]


FAULTS = [
    # --- what the initrd writes ---
    ("the script says a card is registered without one", one(S, '[ -d "$real/drm" ] && drm=1', "drm=1")),
    ("the script names no driver as amdgpu", one(S, "            driver=-\n", "            driver=amdgpu\n")),
    ("the script writes an upstream bridge as a root bus", one(S, "                        case \"$v\" in 0x[0-9a-f][0-9a-f][0-9a-f][0-9a-f]) bridge=${v:2:4} ;; esac",
                                                               "                        bridge=root")),
    ("the script writes Intel's IOMMU as AMD's", one(S, "dmar[0-9]*) iommu=dmar ;;", "dmar[0-9]*) iommu=ivhd ;;")),
    ("the script writes a removable device as fixed", one(S, "removable) rem=r ;;", "removable) rem=f ;;")),
    ("the script names more devices than the word holds", one(S, 'if [ "$devices" -gt "$MAX_IDENTITY" ]; then', "if false; then")),
    ("an identity group without a device is not unread", one(S, "            identity='?'                       # more devices", "            :                       # more devices")),
    ("the sme flag is not read", one(S, "*[[:blank:]]sme[[:blank:]]*|*[[:blank:]]sev[[:blank:]]*) mem=1 ;;", "*[[:blank:]]sev[[:blank:]]*) mem=1 ;;")),
    ("a flag that only starts with sev counts", one(S, "*[[:blank:]]sme[[:blank:]]*|*[[:blank:]]sev[[:blank:]]*) mem=1 ;;",
                                                    "*[[:blank:]]sme[[:blank:]]*|*[[:blank:]]sev*) mem=1 ;;")),
    ("a missing flags line is written as no encryption", one(S, "    local kernel='?' mem='?' identity=''", "    local kernel='?' mem=0 identity=''")),
    ("any kernel release length is written", one(S, '[ "${#v}" -le "$MAX_KERNEL" ] && kernel=$v', "kernel=$v")),
    ("the list of security modules may be 200 characters again", one(S, "MAX_LSM=96", "MAX_LSM=200")),
    ("a group type's count is not capped", one(S, '            [ "$n" -le "$MAX_COUNT" ] || over=1\n', "")),
    ("a count of devices without a group is not capped", one(S, '                [ "${ungrouped[$c]}" -le "$MAX_COUNT" ] || over=1\n', "")),
    ("unread group types leave the identity devices named", one(S, "    if [ \"$groups\" = '?' ]; then\n        identity='?'",
                                                               "    if false; then\n        identity='?'")),
    ("the script still writes version 1", [(S, 'echo "tgos-posture:v2;lockdown=', 'echo "tgos-posture:v1;lockdown='),
                                           (S, '    "tgos-posture:v2;"*) ;;', '    "tgos-posture:v1;"*) ;;')]),
    # --- how the verifier reads it ---
    ("no registered card is needed", one(P, "        if all(d.driver in GPU_DRIVERS and d.drm for d in g):",
                                         "        if all(d.driver in GPU_DRIVERS for d in g):")),
    ("another driver is unread, not a failure", one(P, '              and all(d.driver in GPU_DRIVERS + ("-",) for d in g)]      # another driver',
                                                    '              ]      # another driver')),
    ("a GPU behind an ATI bridge (a discrete card) is accepted", one(P, 'd.bridge not in ("1002", "?")', 'd.bridge != "?"')),
    ("an unread bridge is accepted", one(P, 'd.bridge not in ("1002", "?")', 'd.bridge != "1002"')),
    ("the IOMMU unit is not read", one(P, '            and d.iommu == "ivhd" and d.removable != "r")', '            and d.removable != "r")')),
    ("removable is not read", one(P, '            and d.iommu == "ivhd" and d.removable != "r")', '            and d.iommu == "ivhd")')),
    ("the other display class is no GPU", one(P, 'GPU_CLASSES = ("0300", "0380")', 'GPU_CLASSES = ("0300",)')),
    ("the vendor is not read", one(P, '    return (d.vendor == "1002" and d.klass in GPU_CLASSES', '    return (d.klass in GPU_CLASSES')),
    ("Linux 7.3 forces the identity domain too", one(P, "    return not force_isolation or (m is not None and (int(m.group(1)), int(m.group(2))) >= (7, 4))",
                                                     "    return not force_isolation or (m is not None and (int(m.group(1)), int(m.group(2))) >= (7, 3))")),
    ("an unread release counts as 7.4", one(P, "    return not force_isolation or (m is not None and (int(m.group(1)), int(m.group(2))) >= (7, 4))",
                                            "    return not force_isolation or m is None or (int(m.group(1)), int(m.group(2))) >= (7, 4)")),
    ("force_isolation is not read", one(P, "    return not force_isolation or (m is not None and (int(m.group(1)), int(m.group(2))) >= (7, 4))",
                                        "    return m is not None and (int(m.group(1)), int(m.group(2))) >= (7, 4)")),
    ("an unread release fails instead of unread", one(P, "    if not forced and p.kernel is not None:", "    if not forced:")),
    ("the CPU's encryption flags are not read", one(P, '    if mem_encrypt_requested or p.mem_encrypt == "1":', "    if mem_encrypt_requested:")),
    ("the line's mem_encrypt= is not read", one(P, '    if mem_encrypt_requested or p.mem_encrypt == "1":', '    if p.mem_encrypt == "1":')),
    ("unread encryption flags are not unread", one(P, '    if p.mem_encrypt == "?":', "    if False:")),
    ("too many devices to name pass silently", one(P, "        f.unread.append(\"which identity group holds an AMD APU's GPU (the word names at most two devices)\")", "        pass")),
    ("too many devices to name leave every group unknown (RV471-1)", one(P, "        return 1\n    if not shaped:", "        return n\n    if not shaped:")),
    ("too many devices to name are unknown before 7.4 too", one(P, "    if not forced and p.kernel is not None:\n        if shaped:",
                                                               "    if not forced and p.kernel is not None and p.identity is not None:\n        if shaped:")),
    ("memory encryption is decided after the rest (RV471-4)", [(P, "    if mem_encrypt_requested or p.mem_encrypt == \"1\":\n        f.facts", "    if False:\n        f.facts"),
                                                               (P, "    if p.mem_encrypt == \"?\":", "    if mem_encrypt_requested or p.mem_encrypt == \"1\":\n        return 0\n    if p.mem_encrypt == \"?\":")]),
    ("a driver still probing passes silently", one(P, "    if pending:\n        f.unread.append(", "    if False:\n        f.unread.append(")),
    ("a group with another function beside the GPU is exempted", one(P, "    shaped = [g for g in p.identity or [] if all(apu_gpu_shape(d) for d in g)\n",
                                                                     "    shaped = [g for g in p.identity or [] if any(apu_gpu_shape(d) for d in g)\n")),
    ("the exempted groups stay failures", one(P, '            loose["identity"] -= taken', "            pass")),
    ("the identity devices need not fit the count of groups", one(P, "    return p if len(p.identity) == wanted and", "    return p if True and")),
    ("unread devices are read without an identity group", one(P, "        return p if wanted else None", "        return p")),
    ("named devices are read when the group types were unread", one(P, '        return p if identity == "?" else None', "        return p")),
    ("a v1 word gets the exemption", one(P, "    if p.version < 2 or not n:", "    if not n:")),
    ("the script never waits for the card (RV471-2)", one(S, 'while [ "$waited" -lt "$GPU_WAIT" ] && gpu_pending; do', "while false; do")),
    ("the script waits without a limit", one(S, 'while [ "$waited" -lt "$GPU_WAIT" ] && gpu_pending; do', "while gpu_pending; do")),
    ("the script waits for a device another driver took", one(S, '                case "${drv##*/}" in amdgpu|radeon) ;; *) continue ;; esac', "                :")),
    ("the script waits for any vendor's display device", one(S, "                0x1002:0x0300??|0x1002:0x0380??) ;;", "                *:0x0300??|*:0x0380??) ;;")),
    ("the script waits where the card is there", one(S, '            [ -e "$dev" ] && ! [ -d "$dev/drm" ] || continue', '            [ -e "$dev" ] || continue')),
    # --- K-13 ---
    ("K-13 takes force_isolation as absent", one(C, "force_isolation=kcmd.amd_force_isolation(cmd),", "force_isolation=False,")),
    ("K-13 does not take the line's mem_encrypt=", one(C, "mem_encrypt_requested=kcmd.mem_encrypt_requested(cmd))", "mem_encrypt_requested=False)")),
    ("K-13 does not show the exemption", one(C, "    if f.exempt:\n        seen +=", "    if False:\n        seen +=")),
    ("K-13 names Linux 7.4 for an exemption without force_isolation", one(C, '"Linux 7.4 and later, whatever amd_iommu=force_isolation says" if kcmd.amd_force_isolation(cmd) else',
                                                                         '"Linux 7.4 and later, whatever amd_iommu=force_isolation says" if True else')),
    ("K-13 does not show the identity devices", one(C, "    if p.version >= 2:\n        identity = (", "    if False:\n        identity = (")),
]
TESTS = ["tests/test_posture.py", "tests/test_pin_initrd_scripts.py"]
ONLY = sys.argv[2:]                     # optional: run only the faults whose names hold one of these words
caught = 0
FAULTS = [f for f in FAULTS if not ONLY or any(w in f[0] for w in ONLY)]
for name, edits in FAULTS:
    originals = {}
    try:
        for rel, old, new in edits:
            path = ROOT / rel
            text = originals.setdefault(path, path.read_text()) if path not in originals else path.read_text()
            assert text.count(old) == 1, f"{name}: the text to change must occur once in {rel}"
            path.write_text(text.replace(old, new, 1))
        r = subprocess.run([sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", "-x", *TESTS],
                           cwd=ROOT, env={"PYTHONPATH": "src", "PYTHONDONTWRITEBYTECODE": "1", "PATH": "/usr/bin:/bin"},
                           capture_output=True, text=True)
    finally:
        for path, text in originals.items():
            path.write_text(text)
    ok = r.returncode != 0
    caught += ok
    first = [line for line in r.stdout.splitlines() if line.startswith(("FAILED", "ERROR"))][:1]
    print(f"{'CAUGHT' if ok else 'MISSED'}: {name}  {first[0][:140] if first else ''}", flush=True)
print(f"{caught}/{len(FAULTS)} planted faults caught")
