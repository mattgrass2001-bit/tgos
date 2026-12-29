"""RL-01, RL-02, RL-26: what the pages say about Windows' recovery key, the backup and the way back to Windows. R365: what an attack on that advice found (E-941)."""

import re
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


def flat(text: str) -> str:
    """One line, without the marks of a quoted block."""
    return " ".join(text.replace("\n> ", "\n").split())


def row(start: str) -> str:
    """The one line of a table that begins with `start`."""
    found = [line for line in GUIDE.splitlines() if line.startswith(f"| {start}")]
    assert len(found) == 1, (start, found)
    return found[0]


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


PART_75 = "### 7.5 Removing TGOS and keeping Windows"
PART_76 = "### 7.6 Windows no longer starts after a disk was erased"
PART_77 = "### 7.7 Getting Windows back after TGOS got its disk"
NEW_PASSPHRASE = "(when-something-goes-wrong.md#the-start-asks-for-a-pin-and-i-forgot-it-or-it-wants-the-disks-passphrase-again)"


def test_a_disk_that_opens_by_itself_has_its_way_to_a_new_passphrase():                                       # R365-01
    said = row("The encrypted disk still opens")
    assert "with a PIN or by itself" in said and NEW_PASSPHRASE in said and "the PIN works" not in said
    page = flat(HELP)
    assert "The disk still opens, with your PIN or by itself" in page and "it does not open by itself. Then nobody can open it." in page


def test_restoring_factory_keys_is_the_last_step_and_a_refused_windows_has_a_way():                          # R365-03
    said = row("SB-1, TPM-1 or IO-1")
    assert "only if Secure Boot cannot be turned on without them" in said and "Windows may then not start" in said
    assert "with factory keys" not in said
    assert "with a message about Secure Boot" in section(GUIDE, PART_76)
    assert "with a message about Secure Boot" in section(HELP, '## "Windows no longer starts" after installing TGOS or erasing a disk')


def test_removing_tgos_has_a_way_when_tgos_no_longer_starts():                                               # R365-04
    said = section(GUIDE, PART_75)
    before = said[:said.index("In Disk Management")]
    assert "If TGOS no longer starts" in before and "repair console" in before and "Installing TGOS again next to Windows" in before
    assert "or from step 2 if TGOS's partitions are not deleted yet" in said[said.index("**Already at `grub>`?**"):]


def test_the_key_section_covers_no_key_yet_several_keys_and_a_later_encryption():                             # R365-05, 06, 11
    said = section(GUIDE, "### 1.1 Windows' recovery key")
    for needle in ("above 0 and no number shows", "`manage-bde -off C:`", "begins with the same 8 characters",
                   "check once more before you change the firmware setup again or erase `C:`"):
        assert needle in said, needle


def test_windows_messages_are_named_as_those_of_an_english_windows():                                        # R365-07
    for part in (PART_75, PART_76):
        assert "(in English: " in section(GUIDE, part), part


def test_a_drive_that_outlives_its_windows_is_not_left_read_only():                                          # R365-09
    warning = flat(GUIDE[GUIDE.index("\n## 2. Install from the ISO"):GUIDE.index("Set up the firmware (§1) first.")])
    step1 = flat(README[README.index("1. **Save what you need,**"):README.index("2. **Download TGOS**")])
    for said in (warning, step1):
        assert "Fast Startup" in said and "shut Windows down" in said and "only read" in said, said
    said = section(HELP, '## "A Windows drive is read-only in TGOS"')
    after = said[said.index("Did you erase that Windows"):]
    for needle in ("Copy your important files off first", "`lsblk -o PATH,SIZE,FSTYPE,LABEL`", "never the one with `BitLocker`", "`sudo ntfsfix PATH`", "Never do this to a drive that a Windows still uses",
                   "**[UNTESTED]**"):
        assert needle in flat(after), needle
    assert "Do not force a drive to mount for writing" in said
    assert "#a-windows-drive-is-read-only-in-tgos)" in row("A Windows drive is read-only in TGOS")


def test_windows_edition_and_license_are_noted_before_windows_is_erased():                                   # R365-12
    said = section(GUIDE, PART_77)
    assert said.index("While Windows is still there") < said.index("Activation") < said.index("Media Creation Tool")
    assert "note its edition (Settings, System, Activation)" in flat(README)


def test_section_77_keeps_the_other_disks_safe_and_names_the_installers_box():                                # R365-02, 13, 19
    said = section(GUIDE, PART_77)
    for needle in ("delete the partitions of TGOS's disk", "unplug them first", "Windows can put its start files on one of them",
                   "I agree everything will be deleted", "you choose the disk in step 4"):
        assert needle in said, needle


def test_removing_tgos_says_that_a_firmware_reset_can_bring_grub_back():                                     # R365-15
    said = section(GUIDE, PART_75)
    assert "A BIOS update or reset can bring `grub>` back" in said
    assert "ends for good when that disk is erased, with all that is on it" in said
    after = flat(said[said.index("ends for good when that disk is erased"):])
    assert "**Do not erase it if Windows starts from it**" in after and "with that disk unplugged" in after
    part = flat(section(GUIDE, PART_76))
    assert part.index("erasing its disk stops Windows again") < part.index("**If TGOS or a Fedora-based Linux starts from that partition too,**")


def test_the_repair_console_is_checked_for_every_version_and_named_as_it_names_tgos():                        # R365-17, 18
    said = " ".join(GUIDE.split())
    assert "cat /mnt/sysroot/etc/os-release" not in said
    assert "grep -h ^NAME= /mnt/sysimage/ostree/deploy/*/deploy/*/usr/lib/os-release" in said
    assert 'if no line says `NAME="TGOS"`, these are not TGOS\'s partitions.' in said
    assert 'TGOS is "Bazzite Linux 45" there' in said


def test_a_cleared_chip_or_a_bios_update_names_the_passphrase_first():                                       # R365-21
    said = row("TPM cleared, or firmware updated")
    first = said.split("**")[1]
    assert "passphrase" in first and "by itself" in first
    assert "Nothing in TGOS is sealed" not in said
    page = flat(HELP)
    cause = page[page.index("**It takes your PIN and then asks for the passphrase.**"):page.index("**It asks for the passphrase and not for the PIN.**")]
    for needle in ("a BIOS update", "a cleared security chip", "a removed key too"):
        assert needle in cause, needle


def test_the_commands_of_the_guide_that_delete_or_write_start_files_stay_as_they_are():                      # R365-22
    def blocks(heading):
        start = GUIDE.index(f"\n{heading}\n")
        part = GUIDE[start:GUIDE.index("\n### ", start + 1)]
        return [[line.strip() for line in block.strip().splitlines()] for block in re.findall(r"```bat\n(.*?)```", part, re.S)]

    copy = r"copy /y S:\EFI\Microsoft\Boot\bootmgfw.efi S:\EFI\Boot\bootx64.efi"
    assert blocks(PART_75) == [["mountvol S: /S", r"dir S:\EFI"], [copy, r"rmdir /s /q S:\EFI\fedora"]]           # the copy first, and only fedora goes
    assert blocks(PART_76) == [[r"bcdboot C:\Windows /s S: /f UEFI", copy],
                               ["mountvol S: /S", r"dir S:\EFI", r"copy /y S:\EFI\fedora\shimx64.efi S:\EFI\Boot\bootx64.efi", "mountvol S: /D"]]
    said = flat(GUIDE)
    for forbidden in ("**without a photo, or when a size does not match, delete nothing.**", "Never delete an EFI System Partition or a Recovery partition.",
                      "type neither of the next two lines, only `mountvol S: /D`", "delete nothing yet:", "Do not format, create or delete anything",
                      "**Delete nothing on another disk.**", "if TGOS's disk is not in the list, delete nothing.", "**Without a photo of TGOS's partitions, delete nothing.**",
                      'press "Cancel & Add More Disks": "Delete All" would delete Windows', "and never Delete All: both delete Windows."):
        assert forbidden in said, forbidden


def test_adding_the_kernels_key_warns_of_the_passphrase_first():                                             # R365-28
    for said in (section(GUIDE, '### 7.2 "bad shim signature": the kernel\'s key is missing'), section(HELP, '## "bad shim signature", or a blue screen about MOK')):
        assert said.index("passphrase") < said.index("**Enroll key from disk**"), said
        assert "previous version still starts" in said


def test_a_windows_stick_that_secure_boot_refuses_has_a_way():                                               # R365-29
    said = section(GUIDE, PART_76)
    after = said[said.index("refuses the stick because of Secure Boot"):]
    assert after.index("passphrase") < after.index("only then turn it on again")
