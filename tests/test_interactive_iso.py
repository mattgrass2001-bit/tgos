"""lab/iso-interactive-finish.sh: the installer ISO must not start Anaconda with a kickstart file, because Anaconda then preselects every disk of the PC. Tested with a small medium that has
the layout bootc-image-builder writes (same xorriso options, three copies of the boot menu, EFI partition appended as GPT partition 2, start records for BIOS and UEFI)."""
from __future__ import annotations

import gzip
import hashlib
import os
import pty
import re
import select
import shutil
import subprocess
import sys
import time
from pathlib import Path
from types import SimpleNamespace

import pytest

REPO = Path(__file__).resolve().parents[1]
SCRIPT = REPO / "lab" / "iso-interactive-finish.sh"
PRODUCT = REPO / "image" / "installer" / "product"                  # more files for the running installer, each at its place there
WORDS = PRODUCT / "usr/share/anaconda/tgos-needs-uefi.txt"
TOOLS = ("bash", "xorriso", "cpio", "implantisomd5", "checkisomd5", "mformat", "mmd", "mcopy", "sfdisk", "sha256sum")
pytestmark = pytest.mark.skipif(any(shutil.which(t) is None for t in TOOLS), reason="needs " + ", ".join(TOOLS))

LABEL = "Container-Installer-x86_64"
ENTRY = f"\tlinux /images/pxeboot/vmlinuz inst.stage2=hd:LABEL={LABEL} inst.ks=hd:LABEL={LABEL}:/osbuild.ks%s quiet\n\tinitrd /images/pxeboot/initrd.img\n"
MENU = "".join(f"menuentry 'Install {i}' {{\n{ENTRY % extra}}}\n" for i, extra in enumerate(("", " rd.live.check", " nomodeset", " inst.rescue")))
KS = "%include /run/install/repo/osbuild-base.ks\n# a comment\n%post --erroronfail\necho 'protected & \\1 parameters'\n%end\n"
BASE = "ostreecontainer --url=/run/install/repo/container --transport=oci\n%post --erroronfail\necho base\n%end\n"
EFI = {"BOOTX64.EFI": b"shim" * 999, "grubx64.efi": b"grub" * 5000, "mmx64.efi": b"mokm" * 3000}
BLOBS = [b"layer one" * 3000, b"layer two" * 9000]
DEFAULTS = "usr/share/anaconda/interactive-defaults.ks"


@pytest.fixture(autouse=True)
def no_big_leftovers(tmp_path):
    yield
    shutil.rmtree(tmp_path, ignore_errors=True)                     # pytest keeps the folders of the last three runs, and /tmp is memory in the lab


def run(*cmd, **kw):
    return subprocess.run([str(c) for c in cmd], check=True, capture_output=True, **kw)


def medium(tmp: Path, ks: str = KS, base: str = BASE, menu: str = MENU) -> Path:
    root = tmp / "root"
    for d in ("EFI/BOOT", "boot/grub2", "images/pxeboot", "container/blobs/sha256"):
        (root / d).mkdir(parents=True)
    (root / "osbuild.ks").write_text(ks)
    (root / "osbuild-base.ks").write_text(base)
    (root / "container/index.json").write_text("{}")
    for blob in BLOBS:
        (root / "container/blobs/sha256" / hashlib.sha256(blob).hexdigest()).write_bytes(blob)
    for d in ("EFI/BOOT", "boot/grub2"):
        (root / d / "grub.cfg").write_text(menu)
    for name, data in EFI.items():
        (root / "EFI/BOOT" / name).write_bytes(data)
    for name in ("install.img", "pxeboot/vmlinuz", "pxeboot/initrd.img", "eltorito.img"):
        (root / "images" / name).write_bytes(name.encode() * 4000)
    (tmp / "boot_hybrid.img").write_bytes(b"\xeb\x63\x90" + bytes(509))
    fat = root / "images/efiboot.img"
    fat.write_bytes(bytes(4 << 20))
    run("mformat", "-i", fat, "::")
    run("mmd", "-i", fat, "::/EFI", "::/EFI/BOOT")
    for name in (*EFI, "grub.cfg"):
        run("mcopy", "-i", fat, root / "EFI/BOOT" / name, f"::/EFI/BOOT/{name}")
    iso = tmp / "in.iso"
    run("xorriso", "-as", "mkisofs", "-V", LABEL, "-rock", "-joliet", "-b", "images/eltorito.img", "-c", "boot.cat", "--boot-catalog-hide", "-no-emul-boot", "-boot-load-size", "4", "-boot-info-table",
        "--grub2-boot-info", "--grub2-mbr", tmp / "boot_hybrid.img", "-partition_offset", "16", "-appended_part_as_gpt", "-append_partition", "2", "C12A7328-F81F-11D2-BA4B-00A0C93EC93B", fat,
        "-iso_mbr_part_type", "EBD0A0A2-B9E5-4433-87C0-68B6B72699C7", "-eltorito-alt-boot", "-e", "--interval:appended_partition_2:all::", "-no-emul-boot", "-o", iso, root)
    run("implantisomd5", iso)
    return iso


def finish(iso: Path, stand_ins: Path | None = None, script: Path = SCRIPT) -> tuple[subprocess.CompletedProcess, Path]:
    out = iso.with_name("out.iso")
    env = dict(os.environ) | ({"PATH": f"{stand_ins}:{os.environ['PATH']}"} if stand_ins else {})
    return subprocess.run(["bash", "-c", 'umask 077; exec bash "$0" "$@"', str(script), str(iso), str(out)], capture_output=True, text=True, env=env), out


def extract(iso: Path, name: str) -> bytes:
    to = iso.with_name("extracted")
    to.unlink(missing_ok=True)
    run("xorriso", "-osirrox", "on", "-indev", iso, "-extract", name, to)
    return to.read_bytes()


def defaults(out: Path) -> Path:
    """The content of product.img, unpacked."""
    tree = out.with_name("product")
    tree.mkdir()
    run("cpio", "-idm", "--quiet", cwd=tree, input=gzip.decompress(extract(out, "/images/product.img")))
    return tree


def nothing_left(out: Path) -> bool:
    return not list(out.parent.glob("out.iso*"))


def test_the_defaults_take_the_place_of_the_kickstart_file(tmp_path):
    iso = medium(tmp_path)
    r, out = finish(iso)
    assert r.returncode == 0, r.stderr
    text = extract(out, "/EFI/BOOT/grub.cfg").decode()
    assert text == MENU.replace(f" inst.ks=hd:LABEL={LABEL}:/osbuild.ks", "") and text.count("inst.stage2=") == 4 and "rd.live.check" in text
    fat = tmp_path / "fat.img"                                                                                      # the copy that the firmware starts from
    fat.write_bytes(extract(out, "/images/efiboot.img"))
    for name, data in EFI.items():
        assert run("mcopy", "-n", "-i", fat, f"::/EFI/BOOT/{name}", "-").stdout == data
    assert b"inst.ks" not in run("mcopy", "-n", "-i", fat, "::/EFI/BOOT/grub.cfg", "-").stdout
    assert out.read_bytes().count(fat.read_bytes()) == 2                                                            # as a file and as the EFI partition: no old copy is left
    tree = defaults(out)
    more = {str(p.relative_to(PRODUCT)): p.read_bytes() for p in PRODUCT.rglob("*") if p.is_file() and "__pycache__" not in p.parts}
    assert {"etc/anaconda/conf.d/90-tgos.conf", "usr/share/anaconda/addons/org_tgos_kernel_key/kernel_key.py"} <= set(more)
    found = {str(p.relative_to(tree)): p.read_bytes() for p in tree.rglob("*") if p.is_file()}
    assert found == more | {DEFAULTS: found[DEFAULTS]}                                                               # every file at its place, and nothing else
    assert {oct(p.stat().st_mode & 0o7777) for p in tree.rglob("*") if p.is_dir()} == {"0o755"}                      # unpacking gives /usr and /usr/share these rights
    table = run("cpio", "-itv", "--quiet", input=gzip.decompress(extract(out, "/images/product.img")), env=dict(os.environ, TZ="UTC", LC_ALL="C")).stdout.decode().splitlines()
    assert len(table) == 1 + len(list(tree.rglob("*"))) and all("root     root" in line and "Jan  1  1970" in line for line in table)          # the same input gives the same file
    head, text = (tree / DEFAULTS).read_text().split("\n%end\n", 1)
    assert head.startswith("# TGOS") and [line for line in head.split("\n%pre\n")[0].splitlines() if not line.startswith("#")] == ["clearpart --none"]      # text mode: "Use Free Space"
    own = BASE + KS.split("\n", 1)[1]                                                                                # every command and script, in the same order
    assert text.startswith(own) and text[len(own):].count("%post --erroronfail\n") == 1 and text.endswith("\nexit 1\n%end\n")      # and TGOS's look at the account after them
    assert extract(out, "/osbuild.ks").decode() == KS and extract(out, "/images/install.img") == extract(iso, "/images/install.img")


def test_the_files_for_the_installer_get_the_rights_of_a_system_and_nothing_strange_comes_along(tmp_path):
    """A checkout with other rights, or the leftovers of a test run, must not reach the medium; a link would point to something on the build PC."""
    repo = tmp_path / "repo"
    (repo / "lab").mkdir(parents=True)
    shutil.copy(SCRIPT, repo / "lab")
    shutil.copytree(PRODUCT, repo / "image/installer/product", ignore=shutil.ignore_patterns("__pycache__"))
    conf = repo / "image/installer/product/etc/anaconda/conf.d"
    (conf / "__pycache__").mkdir()
    (conf / "__pycache__/x.pyc").write_bytes(b"old")
    (conf / "90-tgos.conf").chmod(0o600)
    conf.chmod(0o700)
    r, out = finish(medium(tmp_path), script=repo / "lab" / SCRIPT.name)
    assert r.returncode == 0, r.stderr
    tree = defaults(out)
    assert not list(tree.rglob("__pycache__")) and (tree / "etc/anaconda/conf.d/90-tgos.conf").is_file()
    assert {oct(p.stat().st_mode & 0o7777) for p in tree.rglob("*")} == {"0o755", "0o644"}
    out.unlink()
    (conf / "link.conf").symlink_to("/etc/passwd")
    r, out = finish(tmp_path / "in.iso", script=repo / "lab" / SCRIPT.name)
    assert r.returncode == 1 and "something else than files and folders" in r.stderr and nothing_left(out)


def test_the_medium_still_starts_everywhere_and_keeps_its_names(tmp_path):
    iso = medium(tmp_path)
    _, out = finish(iso)
    for i in (iso, out):
        text = run("xorriso", "-indev", i, "-report_el_torito", "plain", "-report_system_area", "plain").stdout.decode()
        assert text.count("El Torito boot img") == 2 and "BIOS" in text and "UEFI" in text and "grub2-mbr" in text and "GPT type GUID      :   2  28732ac11ff8d211ba4b00a0c93ec93b" in text
        assert i.read_bytes()[16 * 2048 + 40:16 * 2048 + 72].decode().strip() == LABEL                              # the boot menu looks for this name
    assert subprocess.run(["checkisomd5", str(out)], capture_output=True).returncode == 0                           # "Test this media" of the boot menu
    names = [set(run("xorriso", "-read_fs", "norock", "-indev", i, "-find", "/").stdout.decode().split("\n")) for i in (iso, out)]          # as Windows shows them
    assert names[1] - names[0] == {"'/images/product.img'"} and names[0] <= names[1]


def first_section(tmp: Path, cmdline: str, uefi: bool) -> SimpleNamespace:
    """Runs the %pre section that comes first in the defaults, on a PC of our own with a real terminal. Enter is in the keyboard's buffer before it begins, and comes again only when the words have stood there for a
    while. DEFAULTS: the file; SCREEN; ASKED: what it asked the system for; EARLY: whether it had done so before the second Enter; TOP: the folder that stands in for the installer's "/"."""
    f = defaults(finish(medium(tmp))[1]) / DEFAULTS
    script = f.read_text().split("\n%pre\n", 1)[1].split("%end\n", 1)[0]
    (tmp / "cmdline").write_text("BOOT_IMAGE=/images/pxeboot/vmlinuz " + cmdline + "\n")
    if uefi:
        (tmp / "efi").mkdir()
    (tmp / "bin").mkdir()
    (tmp / "top").mkdir()
    asked = tmp / "asked"
    for name, does in (("systemctl", f'echo "systemctl $*" >>{asked}'), ("sleep", f'echo "sleep $*" >>{asked}; exit 7')):      # it would wait for the restart forever
        (tmp / "bin" / name).write_text(f"#!/bin/sh\n{does}\n")
        (tmp / "bin" / name).chmod(0o755)
    person, terminal = pty.openpty()
    for there, here in (("/proc/cmdline", tmp / "cmdline"), ("/dev/tty ", f"{os.ttyname(terminal)} "), ("/sys/firmware/efi", tmp / "efi"), ("/usr/share/anaconda/", f"{f.parent}/"),
                        ('mkdir -p "/', f'mkdir -p "{tmp}/top/')):
        assert there in script, there
        script = script.replace(there, str(here))
    os.write(person, b"\r")
    # /bin/sh is bash in the installer (Fedora). A shell that has no "read -t" would say so here.
    p = subprocess.Popen(["bash", "--posix", "-c", script], env={"PATH": f"{tmp}/bin:{os.environ['PATH']}"}, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    screen, end = b"", time.time() + 60
    while p.poll() is None and WORDS.read_bytes().splitlines()[-1] not in screen and time.time() < end:
        if select.select([person], [], [], 0.1)[0]:
            screen += os.read(person, 65536)
    time.sleep(3 if p.poll() is None else 0)
    early = asked.exists()
    while select.select([person], [], [], 0)[0]:
        screen += os.read(person, 65536)
    while p.poll() is None and time.time() < end:
        os.write(person, b"\r")
        time.sleep(3)                                       # longer than it wants silence for
    assert p.poll() is not None, "it does not go on after Enter"
    said = p.communicate()[0].decode()
    os.close(person)
    os.close(terminal)
    assert not said, said
    return SimpleNamespace(rc=p.returncode, defaults=f, screen=screen.decode().replace("\r\n", "\n"), asked=asked.read_text().splitlines() if asked.exists() else [], early=early, top=tmp / "top")


@pytest.mark.parametrize("cmdline, empty", [("inst.stage2=hd:LABEL=X rd.live.check quiet", False), ("inst.stage2=hd:LABEL=X inst.rescue quiet", True), ("quiet inst.rescue", True)])
@pytest.mark.parametrize("uefi", [True, False])
def test_the_rescue_entry_does_not_run_the_installation_scripts(tmp_path, cmdline, empty, uefi):
    """Anaconda's rescue mode loads the defaults file too and runs its %post scripts on the system that it has mounted. The %pre section empties the file before it is read. A rescue
    works the old BIOS way too."""
    ran = first_section(tmp_path, cmdline, uefi)
    assert (ran.defaults.stat().st_size == 0) is empty and (ran.rc == 0) is (empty or uefi)
    assert ("TGOS" in ran.screen) is not (empty or uefi) and bool(ran.asked) is not (empty or uefi)


def test_started_the_old_bios_way_the_installer_says_what_to_do_and_goes_no_further(tmp_path):
    """TGOS installed that way has no Secure Boot and never meets the requirements. This section runs before Anaconda looks for disks; it ends only with the restart, and an Enter that was
    pressed before the words doesn't restart the PC."""
    ran = first_section(tmp_path, "inst.stage2=hd:LABEL=X quiet", uefi=False)
    assert ran.screen.endswith("\x1b[H\x1b[2J" + WORDS.read_text()) and not ran.early
    assert ran.rc == 7 and ran.asked == ["systemctl reboot", "sleep infinity"]


@pytest.mark.parametrize("cmdline, uefi", [("inst.stage2=hd:LABEL=X quiet", True), ("inst.stage2=hd:LABEL=X quiet", False), ("inst.stage2=hd:LABEL=X inst.rescue quiet", True)])
def test_the_installer_refuses_the_names_that_the_system_uses_itself(tmp_path, cmdline, uefi):
    """Anaconda refuses a login name that is a folder in "/" of the installer. Without them somebody named "power" ended with a TGOS that has no account (KI-510). A rescue needs none."""
    names = (REPO / "image/installer/product/usr/share/anaconda/tgos-taken-names.txt").read_text().splitlines()
    ran = first_section(tmp_path, cmdline, uefi)
    assert sorted(p.name for p in ran.top.iterdir() if p.is_dir()) == ([] if "inst.rescue" in cmdline else names) and "power" in names


@pytest.mark.parametrize("shadow, good", [
    ("root:!locked::0:99999:7:::\nlabperson:$y$j9T$abc$def:20450:0:99999:7:::\n", True), ("root:$6$abc$def:20450:0:99999:7:::\n", True),          # only root has one, as it was asked for
    ("root:!locked::0:99999:7:::\ndaemon:*::0:99999:7:::\nlabperson:!$y$j9T$abc$def:20450:0:99999:7:::\n", False), ("root:!locked::0:99999:7:::\ndaemon:*::0:99999:7:::\n", False), ("", False)],
    ids=["an account", "only root", "a locked account", "no account", "an empty file"])
def test_an_installation_without_an_account_does_not_end_as_complete(tmp_path, shadow, good):
    """Whoever typed a group of the system into the field for groups got a TGOS without an account, and the installer said that it was complete. Anaconda shows these words and ends."""
    text = (defaults(finish(medium(tmp_path))[1]) / DEFAULTS).read_text()
    script = text.rsplit("%post --erroronfail\n", 1)[1].split("%end\n")[0]
    assert script.count("/etc/shadow") == 1
    (tmp_path / "shadow").write_text(shadow)
    p = subprocess.run(["bash", "--posix", "-c", script.replace("/etc/shadow", str(tmp_path / "shadow"))], capture_output=True, text=True)
    assert (p.returncode, p.stderr) == (0 if good else 1, "") and ("install TGOS once more" in p.stdout and "leave the field for groups as it is" in p.stdout) is not good
    # Beside Windows the first TGOS holds the free space now, and the next choice in the list erases Windows.
    assert all((words in " ".join(p.stdout.split())) is not good for words in ("never choose \"Use All Space\" or \"Delete all\": they erase Windows", "\"Installing TGOS again next to Windows\"")) and max(map(len, ["", *p.stdout.splitlines()])) < 90
    guide = (REPO / "docs/install-and-recovery.md").read_text()
    assert "**Installing TGOS again next to Windows**" in guide.split("\n## 7")[0] and "your account could not be created" in guide.split("\n## 7", 1)[1]


def test_the_boot_menu_for_the_old_bios_way_installs_nothing_and_says_what_to_do(tmp_path):
    """The words are the installer's own, GRUB's screen (80 x 25) and the installer's window (one line less) hold them, and GRUB reads them as they are."""
    lines = WORDS.read_text().splitlines()
    assert len(lines) <= 22 and max(map(len, lines)) < 80 and all(re.fullmatch(r"[ -~]*", line) and not re.search(r'["$\\]', line) for line in lines)
    menu = extract(finish(medium(tmp_path))[1], "/boot/grub2/grub.cfg").decode()
    assert [line for line in menu.splitlines() if not line.startswith("#")] == ["clear", *(f'echo "{line}"' for line in lines), "sleep --interruptible 2", "read key", "reboot"]      # the keys of the two seconds count for nothing
    text = " ".join(" ".join(lines).split())
    for fact in ("UEFI in its name", "switch CSM off", "Nothing on this PC has been changed", "this PC has no UEFI, and TGOS can't be installed on it", "Press Enter to restart the PC.", "F8, F11 or F12", "it doesn't start while CSM is off. Switch CSM on again", "TGOS can't share a disk with such a Windows"):
        assert fact in text, fact
    assert text.index("have its recovery key ready first") < text.index("switch CSM off")


@pytest.mark.parametrize("answer", ["clearpart --all --initlabel", "clearpart --none", "autopart --type=btrfs", "ignoredisk --only-use=vda", "zerombr", "user --name=tgos", "rootpw --lock", "reboot", "poweroff", "text", "cmdline", "part / --size=30000", "reqpart"])
def test_a_kickstart_that_answers_for_the_person_is_refused(tmp_path, answer):
    r, out = finish(medium(tmp_path, ks=KS + answer + "\n"))
    assert r.returncode == 1 and "answers a question" in r.stderr and nothing_left(out)


@pytest.mark.parametrize("change, message", [
    ({"base": BASE.replace("ostreecontainer", "ostreesetup")}, "no ostreecontainer"), ({"ks": KS.replace("%include", "#")}, "does not include"),
    ({"menu": MENU.replace("inst.ks=", "ks=")}, "unexpected boot menu"), ({"menu": MENU.replace(" rd.live.check", " inst.ks=cdrom:/other.ks")}, "unexpected boot menu")])
def test_another_layout_is_refused_instead_of_half_converted(tmp_path, change, message):
    r, out = finish(medium(tmp_path, **change))
    assert r.returncode == 1 and message in r.stderr and nothing_left(out)


def test_a_damaged_medium_gets_no_new_checksum(tmp_path):
    iso = medium(tmp_path)
    data = bytearray(iso.read_bytes())
    data[data.index(BLOBS[1]) + 4711] ^= 1
    iso.write_bytes(data)
    r, out = finish(iso)
    assert r.returncode == 1 and "input medium is damaged" in r.stderr and nothing_left(out)
    run("implantisomd5", "--force", iso)                                                                            # damaged before the checksum was made
    r, out = finish(iso)
    assert r.returncode == 1 and "part of the container is damaged" in r.stderr and nothing_left(out)


@pytest.mark.parametrize("what, message", [
    ("bios-menu", "BIOS boot menu"), ("uefi-menu", "UEFI boot menu"), ("partition", "EFI partition"), ("no-partition-table", "exactly one EFI partition"),
    ("no-start-records", "start records"), ("label", "start records or the label"),
    ("lost-file", "other files changed"), ("installer", "/images/install.img changed"), ("container", "container is damaged"), ("no-product", "")])
def test_a_wrong_result_is_refused(tmp_path, what, message):
    """A stand-in for xorriso that writes the medium differently: every check at the end of the script must be able to fail."""
    iso = medium(tmp_path)
    junk = tmp_path / "junk"
    junk.write_bytes(b"x" * (len(BLOBS[0]) if what == "container" else len("install.img") * 4000))
    stand_in = tmp_path / "bin" / "xorriso"
    stand_in.parent.mkdir()
    stand_in.write_text(f"""#!{sys.executable}
import os, sys
a = sys.argv[1:]
def drop(target):
    i = a.index(target) - 2
    assert a[i] == "-map"
    del a[i:i + 3]
if "-outdev" in a:
    what = {what!r}
    if what == "bios-menu": drop("/boot/grub2/grub.cfg")
    if what == "uefi-menu": drop("/EFI/BOOT/grub.cfg")
    if what == "no-product":
        drop("/images/product.img")
        a[:] = [x for x in a if x != "/images/product.img"]
    if what == "partition":
        i = a.index("-append_partition"); del a[i:i + 4]
    if what == "no-start-records":
        i = a.index("-boot_image"); a[i:i + 3] = ["-boot_image", "any", "replay", "-boot_image", "any", "discard"]
    if what == "no-partition-table":
        i = a.index("-boot_image"); a[i:i + 3] = ["-boot_image", "any", "discard"]
    if what == "label": a += ["-volid", "TGOS"]
    if what == "lost-file": a += ["-rm", "/osbuild.ks", "--"]
    if what == "installer": a += ["-map", {str(junk)!r}, "/images/install.img"]
    if what == "container": a += ["-map", {str(junk)!r}, "/container/blobs/sha256/{hashlib.sha256(BLOBS[0]).hexdigest()}"]
os.execv({shutil.which("xorriso")!r}, ["xorriso", *a])
""")
    stand_in.chmod(0o755)
    r, out = finish(iso, stand_in.parent)
    assert r.returncode != 0 and message in r.stderr and nothing_left(out), (r.returncode, r.stderr)


def test_the_stand_in_itself_changes_nothing(tmp_path):
    """... so that the refusals above come from the change."""
    stand_in = tmp_path / "bin" / "xorriso"
    stand_in.parent.mkdir()
    stand_in.write_text(f"#!/bin/sh\nexec {shutil.which('xorriso')} \"$@\"\n")
    stand_in.chmod(0o755)
    r, out = finish(medium(tmp_path), stand_in.parent)
    assert r.returncode == 0 and out.exists() and not out.with_name("out.iso.part").exists()


def test_an_existing_file_is_not_overwritten(tmp_path):
    iso = medium(tmp_path)
    (tmp_path / "out.iso").write_text("mine")
    r, out = finish(iso)
    assert r.returncode == 2 and out.read_text() == "mine"
