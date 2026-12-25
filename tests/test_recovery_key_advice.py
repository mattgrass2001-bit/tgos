"""RL-01, RL-02, RL-26: what the pages say about Windows' recovery key, the backup and the way back to Windows."""

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
GUIDE = (ROOT / "docs/install-and-recovery.md").read_text(encoding="utf-8")
README = (ROOT / "README.md").read_text(encoding="utf-8")
HELP = (ROOT / "docs/when-something-goes-wrong.md").read_text(encoding="utf-8")


def section(text: str, heading: str) -> str:
    start = text.index(f"\n{heading}\n")
    end = text.find("\n## ", start + 1)
    after = text.find("\n### ", start + 1)
    ends = [e for e in (end, after) if e > 0]
    return " ".join(text[start:min(ends) if ends else len(text)].split())


def test_the_guide_says_where_the_recovery_key_is_and_to_change_nothing_without_it():
    said = section(GUIDE, "### 1.1 Windows' recovery key")
    for needle in ("change nothing in the firmware setup", "aka.ms/myrecoverykey", "aka.ms/aadrecoverykey", "manage-bde -protectors -get C:",
                   "manage-bde -status C:", "If the drive is encrypted and you cannot find it", "put the setting that you changed back"):
        assert needle in said, needle


def test_readme_help_page_and_windows_check_point_to_it():
    assert "(docs/install-and-recovery.md#11-windows-recovery-key)" in README
    assert "(install-and-recovery.md#11-windows-recovery-key)" in HELP
    assert "section 1.1 of the install guide" in (ROOT / "tools/check-windows-pc.py").read_text(encoding="utf-8")


def test_no_page_has_the_backup_on_the_installers_stick():
    assert "not to the stick that becomes the installer" in " ".join(README.split())
    assert "another disk than the installer's stick" in " ".join(GUIDE.split()).replace("> ", "")
    assert "not to the stick that you started from" in " ".join(HELP.split())


def test_the_guide_says_how_windows_comes_back_and_readme_says_to_make_the_stick_first():
    said = section(GUIDE, "### 7.7 Getting Windows back after TGOS got its disk")
    for needle in ("This erases TGOS and every file on its disk", "Media Creation Tool", "I don't have a product key", "Delete nothing on another disk", "if TGOS's disk is not in the list, delete nothing"):
        assert needle in said, needle
    assert "first make a Windows installation stick" in " ".join(README.split())
    # Microsoft's page says "Disk 0": the warning about the number stands in the step that deletes, and the link after the steps.
    flat = " ".join(said.split())
    assert "go by the size, not by the number" in flat
    assert flat.index("go by the size, not by the number") < flat.index("support.microsoft.com")
    assert 'read "TGOS\'s disk", whatever its number' in flat
    # Two disks of one size cannot be told apart in the list, above all when the stick does not see TGOS's disk.
    assert "If two disks are about the same size, or you cannot tell which is which, delete nothing" in flat


def test_every_encrypted_drive_has_its_key_and_the_right_windows_and_disk_are_picked():
    assert "Every encrypted drive has a key of its own" in section(GUIDE, "### 1.1 Windows' recovery key")
    assert "Another encrypted drive, such as `D:`, has a key of its own" in " ".join(README.split())
    back = section(GUIDE, "### 7.6 Windows no longer starts after a disk was erased")
    for needle in ("If more than one does, take the one with your newest files", "If `assign letter=S` gives an error"):
        assert needle in back, needle
    flat = " ".join(GUIDE.split())
    for needle in ("check first that the top line is the disk of your photo", 'crypto_LUKS` in the photo and "Encrypted (LUKS)" here',
                   "mark the other one instead and compare again", "If Windows has a second drive, such as `D:`, write down its recovery key too"):
        assert needle in flat.replace("> ", ""), needle


def test_the_help_page_says_that_a_drive_from_windows_asks_for_its_recovery_key():
    said = section(HELP, "## A drive from Windows asks for a password")
    assert "48-digit BitLocker recovery key, with the dashes" in said and "#11-windows-recovery-key" in said
