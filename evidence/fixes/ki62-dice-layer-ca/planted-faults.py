"""Planted faults for the KI-62 change after the review fixes (E-210). Each fault is a list of (old, new) replacements
applied to a fresh copy of src/tgos/tpm/ekcert.py in a scratch worktree; every `old` must occur exactly once. Adapted
from the independent reviewer's runner (review/faults.py) to the fixed code, plus faults for RK-1 and RK-6.
Usage: python3 faults.py <worktree> <pristine ekcert.py> [test files]"""
import shutil
import subprocess
import sys
from pathlib import Path

WT = Path(sys.argv[1])
SRC = WT / "src/tgos/tpm/ekcert.py"
ORIG = Path(sys.argv[2]).read_text()
DCP_KEY = "fa8abeaee58b8f96f174f9950443ad4f045439323286a8b830dab718fb916cd3"
EVID = "    evidence = list(dice_exts) + [p for p in eku or () if p.startswith(DICE_EXTENSION_ARC)]"
EKOK = "    if not evidence or (eku is not None and OID_TCG_KP_EK_CERTIFICATE.dotted_string in eku):"
EXEMPT = "        if _intel_firmware_anchor(final_anchor):"
WHY = "        why = _dice_layer(parent.dice if isinstance(parent, LenientIntermediate) else _strict_dice(parent), parent_eku)"

FAULTS = {
    "F1 arc prefix without trailing dot": [('DICE_EXTENSION_ARC = "2.23.133.5.4."', 'DICE_EXTENSION_ARC = "2.23.133.5.4"')],
    "F2 Open DICE OID dropped": [(" or oid == OID_OPEN_DICE)", ")")],
    "F3 anyEKU counts as the EK purpose": [(EKOK, EKOK.replace(" in eku):", " in eku or OID_ANY_EXTENDED_KEY_USAGE in eku):"))],
    "F4 lenient intermediate's dice field skipped in the walk": [(WHY, WHY.replace("parent.dice if", "() if"))],
    "F4b parse_lenient_intermediate leaves dice empty": [(", dice=_dice_extensions(exts))", ")")],
    "F5 every anchor exempt": [(EXEMPT, "        if True:")],
    "F6 only on-die keys exempt": [("(key in INTEL_ON_DIE_ANCHOR_KEYS or key in INTEL_DICE_ANCHOR_KEYS)", "key in INTEL_ON_DIE_ANCHOR_KEYS")],
    "F7 only the first intermediate checked": [("        if why:\n", "        if why and current is leaf:\n")],
    "F8 problem turned into a warning": [('            res.problems.append(f"{which}: its key', '            res.warnings.append(f"{which}: its key')],
    "F9 the leaf's DICE extensions counted too": [("    final_anchor, odca_only, dice_layers = None, [], []",
        "    final_anchor, odca_only, dice_layers = None, [], []\n    if _strict_dice(leaf):\n        dice_layers.append('leaf')")],
    "F10 exemption by anchor label": [(EXEMPT, "        if _intel_firmware_anchor(final_anchor) or final_anchor.label.lower().startswith('intel'):")],
    "F11 DCP root key added to the table": [('    "54b4e194a99ed4540171abe71e101c4797b99afbbba7dfd2ce1eb05f71f85dd1": "Intel DICE SubCA CAID:343_1",',
        '    "54b4e194a99ed4540171abe71e101c4797b99afbbba7dfd2ce1eb05f71f85dd1": "Intel DICE SubCA CAID:343_1",\n'
        f'    "{DCP_KEY}": "DCP",')],
    "F11b DCP root exempt in the walk only": [(EXEMPT, f"        if _intel_firmware_anchor(final_anchor) or _anchor_key_hash(final_anchor) == '{DCP_KEY}':")],
    "F12 only critical DICE extensions count": [("    return tuple(oid for oid in exts if oid.startswith(DICE_EXTENSION_ARC) or oid == OID_OPEN_DICE)",
        "    return tuple(oid for oid, (c, _) in exts.items() if c and (oid.startswith(DICE_EXTENSION_ARC) or oid == OID_OPEN_DICE))")],
    "F13 Open DICE matched by prefix": [(" or oid == OID_OPEN_DICE)", " or oid.startswith(OID_OPEN_DICE))")],
    "F14 no warning under Intel's anchors": [('            res.warnings.append(f"{which}; accepted', '            (lambda *a: None)(f"{which}; accepted')],
    "F15 only the last DICE CA remembered": [('            dice_layers.append(f"{parent_name} ({why})")',
        '            dice_layers[:] = []; dice_layers.append(f"{parent_name} ({why})")')],
    "F16 only stored intermediates judged": [("        if why:\n", "        if why and (isinstance(parent, LenientIntermediate) or parent in store.intermediates):\n")],
    "F17 only TPM-supplied intermediates judged": [("        if why:\n", "        if why and not (isinstance(parent, LenientIntermediate) or parent in store.intermediates):\n")],
    "F18 EKU must be exactly [EK]": [(EKOK, "    if not evidence or (eku is not None and list(eku) == [OID_TCG_KP_EK_CERTIFICATE.dotted_string]):")],
    "F19 arc widened to 2.23.133.5.": [('DICE_EXTENSION_ARC = "2.23.133.5.4."', 'DICE_EXTENSION_ARC = "2.23.133.5."')],
    "F20 exemption if the store holds any Intel anchor": [(EXEMPT, "        if any(_intel_firmware_anchor(a) for a in store.anchors):")],
    "F21 only no-EKU DICE CAs judged": [(EKOK, "    if not evidence or eku is not None:")],
    "F22 DICE judged only for strict CAs that have an EKU": [(WHY, WHY.replace("else _strict_dice(parent)", "else (_strict_dice(parent) if _strict_eku(parent) is not None else ())"))],
    "F23 (RK-1) EKU purposes not counted as DICE evidence": [(EVID, "    evidence = list(dice_exts)")],
    "F24 (RK-1) any EKU purpose counts as DICE evidence": [(EVID, "    evidence = list(dice_exts) + list(eku or ())")],
    "F25 (RK-6) one CA of several named; singular wording": [('        which = (f"{dice_layers[0]} is a DICE layer CA" if len(dice_layers) == 1',
        '        which = (f"{dice_layers[0]} is a DICE layer CA" if True')],
    "F26 no EKU and an EKU without the EK purpose told apart wrongly": [("'no extended key usage' if eku is None else", "'no extended key usage' if True else")],
    "F27 warning names no anchor": [("accepted because the chain ends at Intel's {final_anchor.label}, below which", "accepted under one of Intel's anchors, below which")],
}


def run(tests):
    shutil.rmtree(WT / "src/tgos/tpm/__pycache__", ignore_errors=True)
    p = subprocess.run([sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", *tests], cwd=WT,
                       capture_output=True, text=True,
                       env={"PYTHONDONTWRITEBYTECODE": "1", "PYTHONPATH": "src:tests", "PATH": "/usr/bin:/bin"})
    failed = [l.split(" - ")[0].replace("FAILED ", "") for l in p.stdout.splitlines() if l.startswith("FAILED")]
    errors = [l for l in p.stdout.splitlines() if l.startswith("ERROR")]
    summary = p.stdout.strip().splitlines()[-1] if p.stdout.strip() else p.stderr[-300:]
    return failed, errors, summary


def main():
    tests = sys.argv[3:] or ["tests/test_audit_ekcert.py"]
    caught = 0
    try:
        for name, reps in FAULTS.items():
            text = ORIG
            for old, new in reps:
                assert text.count(old) == 1, (name, old, text.count(old))
                text = text.replace(old, new)
            SRC.write_text(text)
            failed, errors, summary = run(tests)
            caught += bool(failed or errors)
            print(f"## {name}: {'CAUGHT' if failed or errors else 'SURVIVED'} ({summary})")
            for f in failed[:4]:
                print("     ", f)
            if len(failed) > 4:
                print(f"      ... {len(failed) - 4} more")
            for e in errors[:3]:
                print("     ", e)
    finally:
        SRC.write_text(ORIG)
        shutil.rmtree(WT / "src/tgos/tpm/__pycache__", ignore_errors=True)
    print(f"# {caught} of {len(FAULTS)} faults caught")


if __name__ == "__main__":
    main()
