"""The guide to the update keys (docs/update-keys.md) and the record of its tests (evidence/update-keys/README.md). UNIT.

Not in tests/test_update_keys.py, because the way back from a version with new keys takes that file into the tree of an older version, which has neither document."""
from __future__ import annotations

import re
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[1]


def test_the_guide_names_every_way_on():
    guide = (REPO / "docs/update-keys.md").read_text()
    make, table = guide.split("## Once: make the keys")[1].split("\n## ")[0], guide.split("## When something goes wrong")[1].split("\n## ")[0]
    assert "no version and no developer build" in make and "TGOS_DEV_SIGNING_KEY` is missing on GitHub, or signs nothing" in table and "do not run `make`" in table and "paper \"working\" is lost" in table
    again = make.split("Make keys again only")[1]
    assert again.index("Start `make`") < again.index("delete the folder") < again.index('said "Done"') < again.index("tear up its papers")                 # the first copies may be the last ones that PCs take
    crossing = next(line for line in guide.splitlines() if "ujust tgos-updates dev" in line and "tgos-dev:gCOMMIT" in line)
    assert "0.1.7" in crossing


@pytest.mark.parametrize("record, last", [("github-scripts.txt", r"RESULT: PASS \((\d+) facts\)"), ("planted-faults.txt", r"(\d+) of \1 faults were noticed")])
def test_the_record_has_the_counts_of_its_outputs(record, last):
    count = re.findall(last, (REPO / "evidence/update-keys/out" / record).read_text())[-1]
    for text in ((REPO / "evidence/update-keys/README.md").read_text(), next(line for line in (REPO / "DEVELOPMENT.md").read_text().splitlines() if line.startswith("| E-706 |"))):
        assert f"{count} of {count}" in text
