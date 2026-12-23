"""The notes of a release name the kinds of PC that nothing was shown on (docs/build-and-test.md, "Publishing a version").

It holds for the versions after 0.1.10. The kinds of PC are the rows of the equipment matrix in docs/physical-validation.md."""
from __future__ import annotations

import re
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[1]
# Each row of the matrix, with the words that name it. None: it has a record of a real PC, or it is optional.
KINDS = {"Intel desktop, PTT (On-Die CA)": None, "AMD desktop, fTPM": "AMD processor", "Discrete TPM": "separate TPM chip", "NVIDIA dGPU": "NVIDIA card", "Handheld (optional)": None}
RULE = "**Not shown on real hardware:** the NVIDIA edition with an NVIDIA card, PCs with an AMD processor, PCs with a separate TPM chip."


def not_named(notes: str) -> list[str]:
    """The rows without a record that the paragraph "Not shown on real hardware" leaves out."""
    said = re.search(r"^\*\*Not shown on real hardware:\*\*(.*)$", notes, re.M)
    return [row for row, words in KINDS.items() if words and not (said and words in said[1])]


def version(notes: Path) -> tuple[int, ...]:
    return tuple(int(n) for n in re.findall(r"\d+", notes.stem))


def test_the_kinds_are_the_rows_of_the_equipment_matrix():
    matrix = (REPO / "docs/physical-validation.md").read_text().split("## Equipment matrix")[1].split("\n## ")[0]
    assert re.findall(r"^\| ([^|]+?) \|", matrix, re.M)[1:] == list(KINDS), "say in KINDS whether the changed row has a record"


def test_the_rule_s_own_paragraph_names_them_all():
    assert RULE in (REPO / "docs/build-and-test.md").read_text()
    assert not_named(f"What changed.\n\n{RULE} One PC has run it.\n") == []


@pytest.mark.parametrize("notes, left_out", [
    ("- The installer has the firmware for an NVIDIA card (**[UNTESTED]** on a PC with an AMD processor or a separate TPM chip).", 3),    # said of one point, not of the version
    (RULE.replace("PCs with an AMD processor, ", ""), 1),
    ("", 3),
])
def test_notes_that_leave_a_kind_out_are_refused(notes, left_out):
    assert len(not_named(notes)) == left_out


def test_the_notes_after_0_1_10_name_them():
    all_notes = sorted((REPO / "release").glob("notes-*.md"), key=version)
    assert version(all_notes[0]) == (0, 1, 8), all_notes          # the names are read
    assert {n.name: gap for n in all_notes if version(n) > (0, 1, 10) and (gap := not_named(n.read_text()))} == {}
