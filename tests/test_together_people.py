"""Several people at one PC, and an administrator who is none any more: whose yes counts for what TGOS lets root do (cases 03 and 17 of evidence/together/README.md).

polkit reads it from the .policy files. That a yes stays with the person and the program it was given for is polkitd's work and was seen with the real one, by hand (evidence/together/README.md): a container has none. What
the click changes is in tests/test_together_updates.py (only the version of the question, or a new question).
"""
from __future__ import annotations

import xml.etree.ElementTree as ET
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
MEASURE = "org.tgos.dashboard.trigger"                  # measure or attest the PC, without a word of the caller's in it (D-073)
WHO = ("allow_any", "allow_inactive", "allow_active")   # over the network, at a desktop in the background, at the screen


def test_only_an_administrators_own_answer_changes_the_pc_whoever_opened_the_window():
    """For every action that TGOS brings: the question asks for an administrator's password, never for the password of whoever sits there (`auth_self`), so a window that was opened with rights that are gone does not
    help. An answer is kept, if at all, only for the person at the screen. Each action is for one program. The normal use is the one yes: the person at the screen measures the PC without a password, and nobody else does."""
    found = {}
    for file in [*(REPO / "image/files").rglob("*.policy"), *(REPO / "packaging").rglob("*.policy")]:
        for action in ET.parse(file).getroot().iter("action"):
            notes = {n.get("key"): n.text for n in action.iter("annotate")}
            assert notes.pop("org.freedesktop.policykit.exec.path") and set(notes) <= {"org.freedesktop.policykit.exec.argv1"}, action.get("id")
            found[action.get("id")] = tuple(action.findtext(f"defaults/{who}") for who in WHO)
    assert found.pop(MEASURE) == ("no", "no", "yes")
    assert {"org.tgos.mode.switch", "org.tgos.updates.back", "org.tgos.dashboard.run-tgos"} <= set(found)
    for name, (far, behind, here) in found.items():
        assert {far, behind} <= {"auth_admin", "no"} and here in ("auth_admin", "auth_admin_keep", "no"), name
