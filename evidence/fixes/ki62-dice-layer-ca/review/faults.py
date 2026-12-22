"""Planted-fault runner for the KI-62 review. Each fault is a list of (old, new) replacements applied to a fresh copy of
src/tgos/tpm/ekcert.py in the review worktree; every `old` must occur exactly once. Runs the given test files and
prints which tests fail. Restores the file after each fault."""
import shutil
import subprocess
import sys
from pathlib import Path

WT = Path("/tmp/ki62-review/tgos")
SRC = WT / "src/tgos/tpm/ekcert.py"
ORIG = Path("/tmp/ki62-review/ekcert_new.py").read_text()

DCP_KEY = "fa8abeaee58b8f96f174f9950443ad4f045439323286a8b830dab718fb916cd3"

FAULTS = {
    "F1 arc prefix without trailing dot": [('DICE_EXTENSION_ARC = "2.23.133.5.4."', 'DICE_EXTENSION_ARC = "2.23.133.5.4"')],
    "F2 Open DICE OID dropped": [(" or oid == OID_OPEN_DICE))", "))")],
    "F3 anyEKU counts as the EK purpose": [
        ("if parent_dice and (parent_eku is None or OID_TCG_KP_EK_CERTIFICATE.dotted_string not in parent_eku):",
         "if parent_dice and (parent_eku is None or (OID_TCG_KP_EK_CERTIFICATE.dotted_string not in parent_eku "
         "and OID_ANY_EXTENDED_KEY_USAGE not in parent_eku)):")],
    "F4 lenient intermediate's dice field skipped in the walk": [
        ("parent_dice = parent.dice if isinstance(parent, LenientIntermediate) else _strict_dice(parent)",
         "parent_dice = () if isinstance(parent, LenientIntermediate) else _strict_dice(parent)")],
    "F4b parse_lenient_intermediate leaves dice empty": [
        ("eku=None if eku is None else tuple(eku), dice=_dice_extensions(exts))",
         "eku=None if eku is None else tuple(eku))")],
    "F5 every anchor exempt": [("        if _intel_firmware_anchor(final_anchor):", "        if True:")],
    "F6 only on-die keys exempt": [
        ("return bool(key) and (key in INTEL_ON_DIE_ANCHOR_KEYS or key in INTEL_DICE_ANCHOR_KEYS)",
         "return bool(key) and key in INTEL_ON_DIE_ANCHOR_KEYS")],
    "F7 only the first intermediate checked": [
        ("        if parent_dice and (parent_eku is None",
         "        if current is leaf and parent_dice and (parent_eku is None")],
    "F8 problem turned into a warning": [
        ("            res.problems.append(f\"{'; '.join(dice_layers)} is a DICE layer CA",
         "            res.warnings.append(f\"{'; '.join(dice_layers)} is a DICE layer CA")],
    "F9 the leaf's DICE extensions counted too (false refusal)": [
        ("    final_anchor, odca_only, dice_layers = None, [], []",
         "    final_anchor, odca_only, dice_layers = None, [], []\n"
         "    if _strict_dice(leaf):\n        dice_layers.append('leaf')")],
    "F10 exemption by anchor label (any 'intel/' anchor)": [
        ("        if _intel_firmware_anchor(final_anchor):",
         "        if _intel_firmware_anchor(final_anchor) or final_anchor.label.lower().startswith('intel'):")],
    "F11 DCP DICE Global Root key added to the exemption": [
        ('    "54b4e194a99ed4540171abe71e101c4797b99afbbba7dfd2ce1eb05f71f85dd1": "Intel DICE SubCA CAID:343_1",',
         '    "54b4e194a99ed4540171abe71e101c4797b99afbbba7dfd2ce1eb05f71f85dd1": "Intel DICE SubCA CAID:343_1",\n'
         f'    "{DCP_KEY}": "DCP",')],
    "F11b DCP root exempt in the walk only (helper untouched)": [
        ("        if _intel_firmware_anchor(final_anchor):",
         f"        if _intel_firmware_anchor(final_anchor) or _anchor_key_hash(final_anchor) == '{DCP_KEY}':")],
    "F12 only critical DICE extensions count": [
        ("return tuple(sorted(oid for oid in exts if oid.startswith(DICE_EXTENSION_ARC) or oid == OID_OPEN_DICE))",
         "return tuple(sorted(oid for oid, (c, _) in exts.items() if c and (oid.startswith(DICE_EXTENSION_ARC) "
         "or oid == OID_OPEN_DICE)))")],
    "F13 Open DICE matched by prefix": [(" or oid == OID_OPEN_DICE))", " or oid.startswith(OID_OPEN_DICE)))")],
    "F14 no warning under Intel's anchors": [
        ("            res.warnings.append(f\"{'; '.join(dice_layers)}: a DICE layer CA whose",
         "            (lambda *a: None)(f\"{'; '.join(dice_layers)}: a DICE layer CA whose")],
    "F15 only the last DICE CA remembered (list overwritten)": [
        ("            dice_layers.append(f\"{parent_name} (DICE extension",
         "            dice_layers[:] = [];dice_layers.append(f\"{parent_name} (DICE extension")],
    "F16 only stored intermediates judged": [
        ("        if parent_dice and (parent_eku is None",
         "        if (isinstance(parent, LenientIntermediate) or parent in store.intermediates) and parent_dice "
         "and (parent_eku is None")],
    "F17 only TPM-supplied intermediates judged": [
        ("        if parent_dice and (parent_eku is None",
         "        if not (isinstance(parent, LenientIntermediate) or parent in store.intermediates) and parent_dice "
         "and (parent_eku is None")],
    "F18 EKU must be exactly [EK] (false refusal of [EK, other])": [
        ("if parent_dice and (parent_eku is None or OID_TCG_KP_EK_CERTIFICATE.dotted_string not in parent_eku):",
         "if parent_dice and (parent_eku is None or list(parent_eku) != [OID_TCG_KP_EK_CERTIFICATE.dotted_string]):")],
    "F19 arc widened to 2.23.133.5.": [('DICE_EXTENSION_ARC = "2.23.133.5.4."', 'DICE_EXTENSION_ARC = "2.23.133.5."')],
    "F20 exemption decided by the anchor of the store's first Intel key, not the chain's": [
        ("        if _intel_firmware_anchor(final_anchor):",
         "        if any(_intel_firmware_anchor(a) for a in store.anchors):")],
    "F21 only no-EKU DICE CAs judged": [
        ("if parent_dice and (parent_eku is None or OID_TCG_KP_EK_CERTIFICATE.dotted_string not in parent_eku):",
         "if parent_dice and parent_eku is None:")],
    "F22 DICE judged only for strict CAs that have an EKU": [
        ("parent_dice = parent.dice if isinstance(parent, LenientIntermediate) else _strict_dice(parent)",
         "parent_dice = parent.dice if isinstance(parent, LenientIntermediate) else (_strict_dice(parent) if "
         "_strict_eku(parent) is not None else ())")],
}


def run(tests):
    shutil.rmtree(WT / "src/tgos/tpm/__pycache__", ignore_errors=True)
    p = subprocess.run([sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", *tests],
                       cwd=WT, capture_output=True, text=True,
                       env={"PYTHONDONTWRITEBYTECODE": "1", "PYTHONPATH": "src:tests", "PATH": "/usr/bin:/bin"})
    failed = [l.split(" - ")[0].replace("FAILED ", "") for l in p.stdout.splitlines() if l.startswith("FAILED")]
    errors = [l for l in p.stdout.splitlines() if l.startswith("ERROR")]
    summary = p.stdout.strip().splitlines()[-1] if p.stdout.strip() else p.stderr[-300:]
    return failed, errors, summary


def main():
    tests = sys.argv[1:] or ["tests/test_audit_ekcert.py"]
    only = None
    try:
        for name, reps in FAULTS.items():
            if only and not name.startswith(only):
                continue
            text = ORIG
            for old, new in reps:
                assert text.count(old) == 1, (name, old, text.count(old))
                text = text.replace(old, new)
            SRC.write_text(text)
            failed, errors, summary = run(tests)
            print(f"## {name}: {'CAUGHT' if failed or errors else 'SURVIVED'} ({summary})")
            for f in failed[:6]:
                print("     ", f)
            if len(failed) > 6:
                print(f"      ... {len(failed) - 6} more")
            for e in errors[:3]:
                print("     ", e)
    finally:
        SRC.write_text(ORIG)
        shutil.rmtree(WT / "src/tgos/tpm/__pycache__", ignore_errors=True)


if __name__ == "__main__":
    main()
