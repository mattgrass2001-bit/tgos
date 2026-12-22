"""KI-260, E-472, D-217: GRUB reaches the EFI partition on a PC whose firmware db lacks Microsoft UEFI CA 2023.

bootupd 0.3.2 refuses every `bootupctl update` while Secure Boot is on and db lacks that certificate
(evidence/boot-loaders/e381/bootupd-0.3.2-update-gate.txt), so a GRUB with security fixes never reaches the EFI partition
there (SB-5 warns for good). The firmware checks the shim alone. tgos-boot-loader-update runs in place of `bootupctl update`
and passes --skip-ms-2023-cert-check only when every file of the update except GRUB is on the EFI partition already, byte for
byte, and no shim is there that the update does not bring. These tests run the script with stand-ins for bootupctl, mountpoint
and find, on an EFI partition and an update laid out as TGOS 0.1.8's (evidence/boot-loaders/e472/tgos-0.1.8/efi-payload.txt),
read the unit's drop-in against the base's unit, run build.sh's checks, and read SB-5's words where the measured db lacks the
certificate.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import subprocess
from pathlib import Path

import pytest

from tgos.eventlog import tcg, uefi
from tgos.policy import checks as policy_checks
from tgos.policy import measured
from tgos.policy.checks import WARN, eac_v2_verdict

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "image/files/usr/libexec/tgos/tgos-boot-loader-update"
DROPIN = ROOT / "image/files/usr/lib/systemd/system/bootloader-update.service.d/30-tgos-update.conf"
BUILD = ROOT / "image/build/build.sh"
E472 = ROOT / "evidence/boot-loaders/e472/tgos-0.1.8"
CERTS = ROOT / "tests/fixtures/secureboot-certs"
SKIP = "--skip-ms-2023-cert-check"

# The update as TGOS 0.1.8 carries it (efi-payload.txt): shim.efi and shimx64.efi are hard links of EFI/BOOT/BOOTX64.EFI.
SHIM_FILES = {"EFI/BOOT/BOOTIA32.EFI": "shim ia32", "EFI/BOOT/BOOTX64.EFI": "shim x64", "EFI/BOOT/fbia32.efi": "fallback ia32",
              "EFI/BOOT/fbx64.efi": "fallback x64", "EFI/fedora/BOOTIA32.CSV": "csv ia32", "EFI/fedora/BOOTX64.CSV": "csv x64",
              "EFI/fedora/mmia32.efi": "mokmanager ia32", "EFI/fedora/mmx64.efi": "mokmanager x64"}
SHIM_LINKS = {"EFI/fedora/shim.efi": "EFI/BOOT/BOOTX64.EFI", "EFI/fedora/shimx64.efi": "EFI/BOOT/BOOTX64.EFI",
              "EFI/fedora/shimia32.efi": "EFI/BOOT/BOOTIA32.EFI"}
GRUB_FILES = {"EFI/fedora/grubia32.efi": "grub ia32", "EFI/fedora/grubx64.efi": "grub x64"}
SHIM_VERSION, GRUB_VERSION = "16.1-7", "1:2.12-83.fc45"


def test_the_layout_is_the_one_tgos_018_carries():
    listed = {m[1] for m in re.finditer(r"^\d+ (?:file|link->\S+) usr/lib/efi/(\S+)", (E472 / "efi-payload.txt").read_text(), re.M)}
    ours = {f"shim/{SHIM_VERSION}/{p}" for p in [*SHIM_FILES, *SHIM_LINKS]} | {f"grub2/{GRUB_VERSION}/{p}" for p in GRUB_FILES}
    assert listed == ours


def payload(root: Path, grub: str | None = "", shim: dict | None = None) -> Path:
    """The update as 0.1.8 carries it; `grub` is added to each GRUB program (a new build), None leaves GRUB out."""
    new = root / "usr-lib-efi"
    files = dict(SHIM_FILES, **(shim or {}))
    for rel, text in files.items():
        f = new / "shim" / SHIM_VERSION / rel
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text(text)
    for rel, target in SHIM_LINKS.items():
        os.link(new / "shim" / SHIM_VERSION / target, new / "shim" / SHIM_VERSION / rel)
    for rel, text in ({} if grub is None else GRUB_FILES).items():
        f = new / "grub2" / GRUB_VERSION / rel
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text(text + grub)
    return new


def esp(root: Path, extra: dict | None = None, drop: tuple = ()) -> Path:
    """The EFI partition as bootupd installed it from the same shim and an older GRUB, with its own GRUB config."""
    e = root / "esp"
    files = {**SHIM_FILES, **{r: SHIM_FILES[t] for r, t in SHIM_LINKS.items()}, **GRUB_FILES,
             "EFI/fedora/grub.cfg": "static config", "EFI/fedora/bootuuid.cfg": "uuid", "EFI/fedora/grubenv": "env",
             **(extra or {})}
    for rel, text in files.items():
        if rel in drop:
            continue
        f = e / rel
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text(text)
    return e


def fake_bin(root: Path, mounted: bool = True, flag: bool = True, find_fails: bool = False, fs: str = "msdos",
             rc: int = 0, cmp_fails: bool = False) -> Path:
    b = root / "bin"
    b.mkdir(exist_ok=True)
    help_text = f"Usage: bootupctl update [OPTIONS]\\n      {SKIP}  Whether to skip ...\\n" if flag else \
        "Usage: bootupctl update [OPTIONS]\\n  -h, --help  Print help\\n"
    (b / "bootupctl").write_text(f"""#!/bin/bash
if [[ "$*" == "update --help" ]]; then printf '{help_text}'; exit 0; fi
printf '%s\\n' "$*" >> {root / 'calls'}
exit {rc}
""")
    (b / "mountpoint").write_text(f"#!/bin/bash\nexit {0 if mounted else 1}\n")
    # `stat -f -c %T` names the file system: msdos for FAT, as on an EFI partition
    (b / "stat").write_text(f"#!/bin/bash\n[[ $1 == -f ]] && {{ echo {fs}; exit 0; }}\nexec /usr/bin/stat \"$@\"\n")
    if find_fails:
        (b / "find").write_text("#!/bin/bash\n/usr/bin/find \"$@\"\nexit 1\n")
    if cmp_fails:
        (b / "cmp").write_text("#!/bin/bash\nexit 2\n")
    for f in b.iterdir():
        f.chmod(0o755)
    return b


def installed_state(root: Path, esp_dir: Path, extra: dict | None = None, drop: tuple = (), grub: bool = True) -> Path:
    """bootupd's /boot/bootupd-state.json after it installed 0.1.8's update: each path under EFI/ with the SHA-512 of what it wrote."""
    kids = {}
    for rel in [*SHIM_FILES, *SHIM_LINKS, *(GRUB_FILES if grub else ())]:
        key = rel.removeprefix("EFI/")
        if rel in drop:
            continue
        f = next((g for g in esp_dir.rglob("*") if g.is_file() and str(g.relative_to(esp_dir)).lower() == rel.lower()), None)
        data = f.read_bytes() if f else b"gone"
        kids[key] = {"source": None, "size": len(data), "sha512": "sha512:" + hashlib.sha512(data).hexdigest()}
    kids.update(extra or {})
    s = root / "bootupd-state.json"
    s.write_text(json.dumps({"installed": {"EFI": {"meta": {"timestamp": "2026-12-07T02:11:10Z", "version": "grub2-1:2.12-83.fc45,shim-16.1-7"},
                                                   "filetree": {"children": kids}, "adopted-from": None}},
                             "pending": None, "static-configs": None}))
    return s


def run(root: Path, esp_dir: Path, new: Path, state: Path | None = None, rc: int = 0, **kw) -> tuple[list[str], str]:
    b = fake_bin(root, rc=rc, **kw)
    state = state if state is not None else installed_state(root, esp_dir)
    env = dict(os.environ, PATH=f"{b}:{os.environ['PATH']}")
    p = subprocess.run(["bash", str(SCRIPT), str(esp_dir), str(new), str(state)], env=env, capture_output=True, text=True,
                       timeout=60)
    assert p.returncode == rc, p.stderr
    calls = (root / "calls").read_text().splitlines()
    return calls, p.stdout


def skips(tmp_path, **kw) -> bool:
    calls, out = run(tmp_path, kw.pop("esp_dir"), kw.pop("new"), **kw)
    assert len(calls) == 1 and calls[0] in ("update", f"update {SKIP}"), calls
    assert (SKIP in calls[0]) == ("KI-260" in out), out
    return SKIP in calls[0]


# --- the script -------------------------------------------------------------------------------------------------------
def test_a_new_grub_with_the_same_shim_skips_bootupds_check(tmp_path):
    assert skips(tmp_path, esp_dir=esp(tmp_path), new=payload(tmp_path, grub=" 2.12-84"))


def test_no_change_at_all_skips_it_too(tmp_path):
    assert skips(tmp_path, esp_dir=esp(tmp_path), new=payload(tmp_path))


@pytest.mark.parametrize("rel", ["EFI/BOOT/BOOTX64.EFI", "EFI/BOOT/BOOTIA32.EFI"])
def test_a_new_shim_is_left_to_bootupd(tmp_path, rel):
    assert not skips(tmp_path, esp_dir=esp(tmp_path), new=payload(tmp_path, grub=" 2.12-84", shim={rel: "a new shim"}))


@pytest.mark.parametrize("rel", ["EFI/fedora/shimx64.efi", "EFI/fedora/shim.efi", "EFI/BOOT/BOOTX64.EFI", "EFI/fedora/mmx64.efi",
                                 "EFI/BOOT/fbx64.efi", "EFI/fedora/BOOTX64.CSV"])
def test_a_shim_file_on_the_partition_that_differs_is_left_to_bootupd(tmp_path, rel):
    assert not skips(tmp_path, esp_dir=esp(tmp_path, extra={rel: "something else"}), new=payload(tmp_path))


@pytest.mark.parametrize("rel", ["EFI/BOOT/BOOTIA32.EFI", "EFI/fedora/shimx64.efi", "EFI/fedora/mmia32.efi"])
def test_a_file_of_the_update_missing_from_the_partition_is_left_to_bootupd(tmp_path, rel):
    assert not skips(tmp_path, esp_dir=esp(tmp_path, drop=(rel,)), new=payload(tmp_path))


@pytest.mark.parametrize("rel", ["EFI/fedora/shimx64-old.efi", "EFI/BOOT/BOOTAA64.EFI", "EFI/fedora/Shim-backup.EFI"])
def test_a_shim_on_the_partition_that_the_update_does_not_bring_is_left_to_bootupd(tmp_path, rel):
    assert not skips(tmp_path, esp_dir=esp(tmp_path, extra={rel: "shim x64"}), new=payload(tmp_path))


def test_other_files_and_other_systems_on_the_partition_do_not_matter(tmp_path):
    e = esp(tmp_path, extra={"EFI/Microsoft/Boot/bootmgfw.efi": "windows", "EFI/Microsoft/Boot/BCD": "bcd",
                             "EFI/fedora/fw/fwupd.efi": "fwupd", "EFI/fedora/user.cfg": "password"})
    assert skips(tmp_path, esp_dir=e, new=payload(tmp_path, grub=" 2.12-84"))


def test_upper_and_lower_case_on_the_partition_are_the_same_file(tmp_path):
    e = tmp_path / "esp"
    for rel, text in {**SHIM_FILES, **{r: SHIM_FILES[t] for r, t in SHIM_LINKS.items()}, **GRUB_FILES}.items():
        f = e / rel.lower()
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text(text)
    assert skips(tmp_path, esp_dir=e, new=payload(tmp_path, grub=" 2.12-84"))


def test_two_names_for_one_file_on_a_partition_that_tells_case_apart_are_left_to_bootupd(tmp_path):
    e = esp(tmp_path, extra={"EFI/boot/bootx64.efi": "shim x64"})
    assert not skips(tmp_path, esp_dir=e, new=payload(tmp_path))


def test_without_the_flag_in_bootupctl_bootupd_decides(tmp_path):
    assert not skips(tmp_path, esp_dir=esp(tmp_path), new=payload(tmp_path, grub=" 2.12-84"), flag=False)


def test_without_a_mounted_efi_partition_bootupd_decides(tmp_path):
    assert not skips(tmp_path, esp_dir=esp(tmp_path), new=payload(tmp_path, grub=" 2.12-84"), mounted=False)


def test_a_list_of_the_update_that_find_could_not_make_whole_is_not_used(tmp_path):
    assert not skips(tmp_path, esp_dir=esp(tmp_path), new=payload(tmp_path, grub=" 2.12-84"), find_fails=True)


@pytest.mark.parametrize("rel", ["EFI/BOOT/BOOTX64.EFI", "EFI/BOOT/extra.bin"])
def test_two_versions_of_a_component_are_left_to_bootupd(tmp_path, rel):
    """Which one bootupd writes is not this program's to guess, also when every file of both is on the partition."""
    new = payload(tmp_path, grub=" 2.12-84")
    f = new / "shim" / "16.1-8" / rel
    f.parent.mkdir(parents=True)
    f.write_text("shim x64")
    assert not skips(tmp_path, esp_dir=esp(tmp_path, extra={"EFI/BOOT/extra.bin": "shim x64"}), new=new)


def test_a_file_that_two_components_bring_is_left_to_bootupd(tmp_path):
    """Even with the bytes the partition has: which of the two bootupd writes is not this program's to guess."""
    new = payload(tmp_path, grub=" 2.12-84")
    (new / "grub2" / GRUB_VERSION / "EFI/fedora/mmx64.efi").write_text(SHIM_FILES["EFI/fedora/mmx64.efi"])
    assert not skips(tmp_path, esp_dir=esp(tmp_path), new=new)


@pytest.mark.parametrize("where", ["shim/16.1-7/EFI/BOOT/BOOTX64.EFI", "grub2/1:2.12-83.fc45/EFI/fedora/grubx64.efi"])
def test_a_link_in_the_update_is_left_to_bootupd(tmp_path, where):
    new = payload(tmp_path)
    f = new / where
    f.unlink()
    f.symlink_to(tmp_path / "esp" / where.split("/", 2)[2])
    assert not skips(tmp_path, esp_dir=esp(tmp_path), new=new)


@pytest.mark.parametrize("rel", ["shim/16.1-7/EFI/BOOT/x/BOOTX64.EFI", "shim/16.1-7/BOOTX64.EFI", "shim/16.1-7/EFI/BOOTX64.EFI",
                                 "systemd/258/boot.efi"])
def test_a_file_of_the_update_outside_the_layout_is_left_to_bootupd(tmp_path, rel):
    new = payload(tmp_path)
    f = new / rel
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_text("shim x64")
    assert not skips(tmp_path, esp_dir=esp(tmp_path), new=new)


@pytest.mark.parametrize("name", ["shimx64.efi", "BOOTX64.EFI", "mmx64.efi", "grub.cfg"])
def test_only_grubs_own_programs_may_change(tmp_path, name):
    """A file of the grub2 component that is not a GRUB program, or that bears a shim's name, must be on the partition too."""
    new = payload(tmp_path)
    (new / "grub2" / GRUB_VERSION / "EFI/fedora" / name.replace("shimx64", "grubshimx64")).write_text("new")
    assert not skips(tmp_path, esp_dir=esp(tmp_path), new=new)


def test_without_a_fat_file_system_at_boot_efi_bootupd_decides(tmp_path):
    """bootupd writes to /boot/efi only when FAT is mounted there (src/efi.rs, ESP_MOUNTS); else it may write another partition."""
    assert not skips(tmp_path, esp_dir=esp(tmp_path), new=payload(tmp_path, grub=" 2.12-84"), fs="ext2/ext3")


@pytest.mark.parametrize("rc", [0, 1])
@pytest.mark.parametrize("grub", [" 2.12-84", ""])
def test_bootupctls_exit_status_is_the_services(tmp_path, rc, grub):
    e = esp(tmp_path)
    shim = {} if grub else {"EFI/BOOT/BOOTX64.EFI": "a new shim"}
    calls, _ = run(tmp_path, e, payload(tmp_path, grub=" 2.12-84", shim=shim), rc=rc)
    assert len(calls) == 1 and (SKIP in calls[0]) == bool(grub)


def test_files_that_cannot_be_compared_are_left_to_bootupd(tmp_path):
    assert not skips(tmp_path, esp_dir=esp(tmp_path), new=payload(tmp_path, grub=" 2.12-84"), cmp_fails=True)


# --- bootupd's state (RB472-1, RB472-7) ------------------------------------------------------------------------------------
@pytest.mark.parametrize("key", ["centos/shimx64.efi", "fedora/old.efi", "BOOT/bootx64.efi"])
def test_a_path_the_state_tracks_and_the_update_lacks_is_left_to_bootupd(tmp_path, key):
    """bootupd removes every tracked path that the update does not bring, in any folder (filetree.rs, diff_impl). A path that
    differs in case only is another path to bootupd."""
    e = esp(tmp_path, extra={"EFI/centos/shimx64.efi": "centos shim"})
    s = installed_state(tmp_path, e, extra={key: {"size": 4, "sha512": "sha512:" + "ab" * 64}})
    assert not skips(tmp_path, esp_dir=e, new=payload(tmp_path, grub=" 2.12-84"), state=s)


def test_a_grub_put_there_by_hand_is_left_to_bootupd(tmp_path):
    """With an own key in db the firmware may start a GRUB that the owner signed: bootupd's state does not record those bytes."""
    e = esp(tmp_path)
    s = installed_state(tmp_path, e)
    (e / "EFI/fedora/grubx64.efi").write_text("grub x64 signed with the owner's key")
    assert not skips(tmp_path, esp_dir=e, new=payload(tmp_path, grub=" 2.12-84"), state=s)


def test_a_grub_the_state_does_not_track_is_left_to_bootupd(tmp_path):
    e = esp(tmp_path)
    assert not skips(tmp_path, esp_dir=e, new=payload(tmp_path, grub=" 2.12-84"),
                     state=installed_state(tmp_path, e, drop=("EFI/fedora/grubia32.efi",)))


@pytest.mark.parametrize("state", [None, "", "{}", "[]", '{"installed": {}}', '{"installed": {"EFI": {"filetree": null}}}',
                                   '{"installed": {"EFI": {"filetree": {"children": {}}}}}',
                                   '{"installed": {"EFI": {"filetree": {"children": {"BOOT/BOOTX64.EFI": {"sha512": "sha512:12"}}}}}}',
                                   '{"installed": {"EFI": {"filetree": {"children": {"BOOTX64.EFI": {"sha512": "sha512:' + "ab" * 64 + '"}}}}}}'])
def test_a_state_that_cannot_be_read_is_left_to_bootupd(tmp_path, state):
    s = tmp_path / "bootupd-state.json"
    if state is not None:
        s.write_text(state)
    assert not skips(tmp_path, esp_dir=esp(tmp_path), new=payload(tmp_path, grub=" 2.12-84"), state=s)


# An update without GRUB (another boot loader's, say): then only the state's own rules stand between the update and a skip.
def test_an_update_without_grub_and_with_every_file_there_skips_the_check(tmp_path):
    e = esp(tmp_path)
    assert skips(tmp_path, esp_dir=e, new=payload(tmp_path, grub=None), state=installed_state(tmp_path, e, grub=False))


@pytest.mark.parametrize("state", [None, "{}", '{"installed": {"EFI": {"filetree": {"children": {}}}}}'])
def test_without_grub_a_state_that_cannot_be_read_is_left_to_bootupd(tmp_path, state):
    s = tmp_path / "bootupd-state.json"
    if state is not None:
        s.write_text(state)
    assert not skips(tmp_path, esp_dir=esp(tmp_path), new=payload(tmp_path, grub=None), state=s)


@pytest.mark.parametrize("bad", [{"sha512": "sha512:12"}, {"sha512": "SHA512:" + "AB" * 64}, {"size": 3}, "x"])
def test_without_grub_a_state_with_one_bad_entry_is_left_to_bootupd(tmp_path, bad):
    """The entries before the bad one were read already: a state read only in part is not used."""
    e = esp(tmp_path)
    s = installed_state(tmp_path, e, grub=False)
    d = json.loads(s.read_text())
    d["installed"]["EFI"]["filetree"]["children"]["fedora/zz-last.efi"] = bad
    s.write_text(json.dumps(d))
    assert not skips(tmp_path, esp_dir=e, new=payload(tmp_path, grub=None), state=s)


@pytest.mark.parametrize("sha", ["sha512:12", "SHA512:" + "AB" * 64, "sha512:" + "ab" * 64 + "\n", 7])
def test_without_grub_a_malformed_checksum_of_a_path_the_update_brings_is_left_to_bootupd(tmp_path, sha):
    e = esp(tmp_path)
    s = installed_state(tmp_path, e, grub=False)
    d = json.loads(s.read_text())
    d["installed"]["EFI"]["filetree"]["children"]["BOOT/BOOTX64.EFI"]["sha512"] = sha
    s.write_text(json.dumps(d))
    assert not skips(tmp_path, esp_dir=e, new=payload(tmp_path, grub=None), state=s)


@pytest.mark.parametrize("name", ["grub.cfg", "grubshimx64.efi", "BOOTX64.EFI"])
def test_a_file_of_grubs_component_that_is_no_grub_program_must_stay_the_same(tmp_path, name):
    """Even where bootupd's state tracks it with the bytes the partition has: only GRUB programs may change."""
    e = esp(tmp_path, extra={f"EFI/fedora/{name}": "as installed"})
    s = installed_state(tmp_path, e)
    d = json.loads(s.read_text())
    d["installed"]["EFI"]["filetree"]["children"][f"fedora/{name}"] = {
        "size": 12, "sha512": "sha512:" + hashlib.sha512(b"as installed").hexdigest()}
    s.write_text(json.dumps(d))
    new = payload(tmp_path, grub=" 2.12-84")
    (new / "grub2" / GRUB_VERSION / "EFI/fedora" / name).write_text("changed")
    assert not skips(tmp_path, esp_dir=e, new=new, state=s)
    (new / "grub2" / GRUB_VERSION / "EFI/fedora" / name).write_text("as installed")
    (tmp_path / "calls").unlink()
    assert skips(tmp_path, esp_dir=e, new=new, state=s)


def test_an_empty_update_is_left_to_bootupd(tmp_path):
    new = tmp_path / "usr-lib-efi"
    new.mkdir()
    assert not skips(tmp_path, esp_dir=esp(tmp_path), new=new)


def test_names_with_spaces_and_newlines_are_read_whole(tmp_path):
    """A file whose name only holds a shim's name after a line break is not a shim: the firmware starts no such name."""
    e = esp(tmp_path, extra={"EFI/fedora/a b\nshimx64.efi": "x", "EFI/fedora/grub x64.efi": "y"})
    assert skips(tmp_path, esp_dir=e, new=payload(tmp_path))
    e2 = esp(tmp_path / "2", extra={"EFI/fedora/shim x\n.efi": "x"})
    assert not skips(tmp_path / "2", esp_dir=e2, new=payload(tmp_path / "2"))


# --- the unit -----------------------------------------------------------------------------------------------------------
def exec_start(files: list[Path]) -> list[str]:
    """systemd's rule: an empty ExecStart= drops the commands before it, every other one is added (unit, then drop-ins by name)."""
    out: list[str] = []
    for f in files:
        for line in f.read_text().splitlines():
            if line.startswith("ExecStart="):
                value = line[len("ExecStart="):]
                out = [] if value == "" else [*out, value]
    return out


def test_the_service_runs_tgos_program_and_then_the_bases_migration():
    """With every drop-in of TGOS's (D-179's room check too) and the base's."""
    base, migrate = E472 / "bootloader-update.service", E472 / "migrate-static-grub-config.conf"
    assert exec_start([base]) == ["/usr/bin/bootupctl update"]
    dropins = sorted([*DROPIN.parent.glob("*.conf"), migrate], key=lambda p: p.name)
    assert dropins[-2:] == [DROPIN, migrate]
    assert exec_start([base, *dropins]) == ["/usr/libexec/tgos/tgos-boot-loader-update",
                                            "/usr/bin/bootupctl migrate-static-grub-config"]


def test_the_drop_in_waits_for_the_efi_partition():
    text = DROPIN.read_text()
    assert "\n[Unit]\nWantsMountsFor=/boot/efi\n" in text and "\n[Service]\nExecStart=\nExecStart=/usr/libexec/tgos/tgos-boot-loader-update\n" in text


def test_the_script_is_executable_in_the_checkout():
    """The checkout's own mode, not `git ls-files`: CI runs the tests as root in a container, where git refuses the runner's
    checkout (dubious ownership). build.sh's mode for it is test_failed_updates' test of every file kept executable."""
    assert SCRIPT.stat().st_mode & 0o111 == 0o111


# --- build.sh's checks ----------------------------------------------------------------------------------------------------
def build_checks() -> str:
    text = BUILD.read_text()
    start = text.index("bash -n /usr/libexec/tgos/tgos-boot-loader-update\n")
    end = text.index("\n", text.index("--skip-ms-2023-cert-check' <<<", start)) + 1
    return text[start:end]


def run_build_checks(tmp_path: Path, unit: str | None = None, later: str | None = None, flag: bool = True,
                     earlier: tuple[str, str] | None = None, path: str | None = None) -> subprocess.CompletedProcess:
    sysd = tmp_path / "system"
    (sysd / "bootloader-update.service.d").mkdir(parents=True)
    (sysd / "bootloader-update.service").write_text(unit or (E472 / "bootloader-update.service").read_text())
    for f in (*DROPIN.parent.glob("*.conf"), E472 / "migrate-static-grub-config.conf"):
        (sysd / "bootloader-update.service.d" / f.name).write_text(f.read_text())
    if later is not None:
        (sysd / "bootloader-update.service.d/90-other.conf").write_text(later)
    if earlier is not None:
        (sysd / "bootloader-update.service.d" / earlier[0]).write_text(earlier[1])
    b = fake_bin(tmp_path, flag=flag)
    code = (build_checks().replace("/usr/libexec/tgos/tgos-boot-loader-update", str(SCRIPT))
            .replace("/usr/lib/systemd/system", str(sysd)).replace('"$(/usr/bin/bootupctl update', f'"$({b / "bootupctl"} update'))
    env = dict(os.environ, PATH=path) if path is not None else None
    return subprocess.run(["/bin/bash", "-euo", "pipefail", "-c", code], capture_output=True, text=True, timeout=60, env=env)


def test_build_checks_pass_on_the_bases_unit(tmp_path):
    p = run_build_checks(tmp_path)
    assert p.returncode == 0, p.stderr


@pytest.mark.parametrize("unit", [
    "[Service]\nExecStart=/usr/bin/bootupctl update --verbose\n",
    "[Service]\nExecStart=/usr/bin/bootupctl update\nExecStart=/usr/bin/bootupctl adopt-and-update\n",
    "[Service]\nExecStart=/usr/bin/bootupd-wrapper\n"])
def test_build_checks_refuse_a_changed_base_unit(tmp_path, unit):
    p = run_build_checks(tmp_path, unit=unit)
    assert p.returncode == 1 and "D-217" in p.stderr


def test_build_checks_refuse_a_later_drop_in_that_empties_execstart(tmp_path):
    p = run_build_checks(tmp_path, later="[Service]\nExecStart=\nExecStart=/usr/bin/bootupctl update\n")
    assert p.returncode == 1 and "90-other.conf empties ExecStart=" in p.stderr


@pytest.mark.parametrize("name", ["10-migrate.conf", "29-other.conf", "20-tgos-room.conf"])
def test_build_checks_refuse_a_command_that_tgos_drop_in_would_drop(tmp_path, name):
    """Review RB472-4: the base renames its migration drop-in so that it sorts before TGOS's: the empty ExecStart= drops it."""
    p = run_build_checks(tmp_path, earlier=(name, "[Service]\nExecStart=/usr/bin/bootupctl migrate-static-grub-config\n"))
    assert p.returncode == 1 and f"{name} adds a command before 30-tgos-update.conf" in p.stderr


def test_build_checks_take_an_earlier_drop_in_without_a_command(tmp_path):
    """PR 243's 20-tgos-room.conf adds only an ExecCondition=."""
    p = run_build_checks(tmp_path, earlier=("20-tgos-room.conf", "[Unit]\nWantsMountsFor=/boot/efi\n\n[Service]\n"
                                                                 "ExecCondition=/usr/libexec/tgos/tgos-boot-loader-room\n"))
    assert p.returncode == 0, p.stderr


@pytest.mark.parametrize("missing", ["cmp", "python3", "sha512sum", "mountpoint"])
def test_build_checks_refuse_a_missing_tool(tmp_path, missing):
    tools = tmp_path / "tools"
    tools.mkdir()
    import shutil
    for name in ("bash", "cmp", "cut", "find", "grep", "mountpoint", "python3", "sha512sum", "stat"):
        if name != missing and shutil.which(name):
            (tools / name).symlink_to(shutil.which(name))
    p = run_build_checks(tmp_path, path=str(tools))
    assert p.returncode != 0 and missing in p.stderr


def test_build_checks_refuse_a_bootupctl_without_the_flag(tmp_path):
    p = run_build_checks(tmp_path, flag=False)
    assert p.returncode == 1 and "KI-260" in p.stderr


def test_the_image_build_runs_the_checks():
    text = BUILD.read_text()
    assert text.index("bash -n /usr/libexec/tgos/tgos-boot-loader-update") > text.index("# --- 8. self-checks")


# --- SB-5 where the measured db lacks Microsoft UEFI CA 2023 ---------------------------------------------------------------
from test_pk_test_key import ctx_for, siglist, with_variable  # noqa: E402

VECTOR = ROOT / "tests/vectors/tgos-0.1.8-protected"


def run_log(raw: bytes):
    mb = measured.interpret(tcg.parse(raw))
    return mb, {c.id: c for c in policy_checks.evaluate(mb, None, measured_wk(), ctx_for(mb, VECTOR))}


def measured_wk():
    from tgos.policy.wellknown import WellKnownKeys
    return WellKnownKeys.load()


def der(name: str) -> bytes:
    return (CERTS / f"{name}.der").read_bytes()


def with_db(db: bytes, raw: bytes | None = None) -> bytes:
    return with_variable(raw if raw is not None else (VECTOR / "eventlog.bin").read_bytes(), "db", db)


def test_the_genuine_logs_db_holds_the_certificate_and_sb5_says_nothing_more():
    mb, by_id = run_log((VECTOR / "eventlog.bin").read_bytes())
    assert mb.db_uefi_ca_2023 is True and mb.db_unread == ""
    sb5 = by_id["SB-5"]
    assert sb5.status == WARN and "KI-260" not in sb5.remediation
    assert sb5.evidence["db_holds_microsoft_uefi_ca_2023"] is True


def test_a_db_without_the_certificate_makes_sb5_say_why_bootupctl_refuses():
    mb, by_id = run_log(with_db(siglist(der("windows-2011"), der("uefi-2011"), der("windows-2023"))))
    assert mb.db_uefi_ca_2023 is False and mb.db_unread == ""
    sb5 = by_id["SB-5"]
    assert sb5.status == WARN
    assert sb5.remediation.endswith(policy_checks.SB5_NO_UEFI_CA_2023)
    assert "KI-260" in sb5.remediation and "D-217" in sb5.remediation and "bootloader-update.service" in sb5.remediation
    assert "fwupdmgr" in sb5.remediation and sb5.evidence["db_holds_microsoft_uefi_ca_2023"] is False
    assert "lacks published security fixes" in sb5.detail
    # review RB472-2: SB-5 judges any system; only the version that carries D-217 updates GRUB there, and that is untested
    assert "From the TGOS version that carries D-217 on" in sb5.remediation and "on older versions and on other systems" in sb5.remediation
    assert sb5.remediation.count("[UNTESTED]") == 2


def test_the_certificate_counts_by_its_exact_bytes_also_padded():
    mb, _ = run_log(with_db(siglist(der("uefi-2011"), der("uefi-2023") + b"\0" * 7)))
    assert mb.db_uefi_ca_2023 is True


@pytest.mark.parametrize("db", [
    lambda: siglist(bytes.fromhex(policy_checks.measured.UEFI_CA_2023_SHA256), type_guid=uefi.EFI_CERT_SHA256_GUID),
    lambda: siglist(der("uefi-2023")[:-1] + bytes([der("uefi-2023")[-1] ^ 1])),
    lambda: siglist(der("option-rom-2023"), der("uefi-2011")),
])
def test_a_hash_a_changed_certificate_or_another_2023_certificate_is_not_it(db):
    mb, by_id = run_log(with_db(db()))
    assert mb.db_uefi_ca_2023 is False and "KI-260" in by_id["SB-5"].remediation


def test_a_db_that_cannot_be_read_says_so_and_claims_nothing():
    mb, by_id = run_log(with_db(b"\x01" * 40))
    assert mb.db_uefi_ca_2023 is None and "not a valid signature list" in mb.db_unread
    sb5 = by_id["SB-5"]
    assert "KI-260" not in sb5.remediation
    assert sb5.evidence["db_holds_microsoft_uefi_ca_2023"] is None and sb5.evidence["db_not_read"] == mb.db_unread


def test_a_db_with_too_many_entries_is_not_read(monkeypatch):
    monkeypatch.setattr(measured, "DB_MAX_ENTRIES", 2)
    mb, _ = run_log(with_db(siglist(der("uefi-2011"), der("windows-2011"), der("uefi-2023"))))
    assert mb.db_uefi_ca_2023 is None and "more than the 2 entries" in mb.db_unread


def test_a_huge_db_is_not_read_and_its_entries_are_not_built():
    """A db of 100000 hashes (a bound log can carry one) is refused by the parser's bound (LOG-1), not built."""
    import struct
    entries = b"".join(measured.uefi.guid_bytes("26dc4851-195f-4ae1-9a19-fbf883bbb35e") + i.to_bytes(32, "big") for i in range(100_000))
    db = uefi.guid_bytes(uefi.EFI_CERT_SHA256_GUID) + struct.pack("<III", 28 + len(entries), 0, 48) + entries
    mb, _ = run_log(with_db(db))
    assert mb.db_uefi_ca_2023 is None and f"more than the {uefi.MAX_SIGNATURE_ENTRIES} entries" in mb.db_unread


def test_without_secure_boot_sb5_says_nothing_of_it():
    raw = with_variable(with_db(siglist(der("uefi-2011"))), "SecureBoot", b"\x00")
    mb, by_id = run_log(raw)
    assert mb.secure_boot is False and mb.db_uefi_ca_2023 is False
    sb5 = by_id["SB-5"]
    assert "KI-260" not in sb5.remediation and "db_holds_microsoft_uefi_ca_2023" not in sb5.evidence


def test_the_verdict_does_not_change():
    genuine = run_log((VECTOR / "eventlog.bin").read_bytes())[1]
    without = run_log(with_db(siglist(der("windows-2011"), der("uefi-2011"), der("windows-2023"), der("option-rom-2023"))))[1]
    assert eac_v2_verdict(list(without.values())) == eac_v2_verdict(list(genuine.values()))
    assert {k: c.status for k, c in without.items()} == {k: c.status for k, c in genuine.items()}
