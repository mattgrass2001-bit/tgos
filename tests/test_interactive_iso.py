"""lab/iso-interactive-finish.sh: the installer ISO must not start Anaconda with a kickstart file, because Anaconda then preselects every disk of the PC. Tested with a small medium that has
the layout bootc-image-builder writes (same xorriso options, three copies of the boot menu, EFI partition appended as GPT partition 2, start records for BIOS and UEFI)."""
from __future__ import annotations

import gzip
import hashlib
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[1]
SCRIPT = REPO / "lab" / "iso-interactive-finish.sh"
PRODUCT = REPO / "image" / "installer" / "product"                  # more files for the running installer, each at its place there
LOOK = REPO / "packaging" / "look"                                  # and TGOS's look, which can be left out
TOOLS = ("bash", "xorriso", "cpio", "implantisomd5", "checkisomd5", "mformat", "mmd", "mcopy", "sfdisk", "sha256sum")
pytestmark = pytest.mark.skipif(any(shutil.which(t) is None for t in TOOLS), reason="needs " + ", ".join(TOOLS))

LABEL = "Container-Installer-x86_64"
ENTRY = f"\tlinux /images/pxeboot/vmlinuz inst.stage2=hd:LABEL={LABEL} inst.ks=hd:LABEL={LABEL}:/osbuild.ks%s quiet\n\tinitrd /images/pxeboot/initrd.img\n"
MENU = "".join(f"menuentry 'Install TGOS 45 {i}' {{\n{ENTRY % extra}}}\n" for i, extra in enumerate(("", " rd.live.check", " nomodeset", " inst.rescue")))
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


def finish(iso: Path, stand_ins: Path | None = None, script: Path = SCRIPT, *more: Path) -> tuple[subprocess.CompletedProcess, Path]:
    out = iso.with_name("out.iso")
    env = dict(os.environ) | ({"PATH": f"{stand_ins}:{os.environ['PATH']}"} if stand_ins else {})
    return subprocess.run(["bash", "-c", 'umask 077; exec bash "$0" "$@"', str(script), str(iso), str(out), *map(str, more)], capture_output=True, text=True, env=env), out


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
    fonts = [tmp_path / "AdwaitaSans-Regular.ttf", tmp_path / "NotoSansThai[wght].ttf"] if LOOK.exists() else []
    for font in fonts:
        font.write_bytes(b"letters")
    r, out = finish(iso, None, SCRIPT, *fonts)
    assert r.returncode == 0, r.stderr
    for name in ("/EFI/BOOT/grub.cfg", "/boot/grub2/grub.cfg"):
        text = extract(out, name).decode()
        assert text == MENU.replace(f" inst.ks=hd:LABEL={LABEL}:/osbuild.ks", "").replace("TGOS 45", "TGOS") and text.count("inst.stage2=") == 4 and "rd.live.check" in text
    fat = tmp_path / "fat.img"                                                                                      # the copy that the firmware starts from
    fat.write_bytes(extract(out, "/images/efiboot.img"))
    for name, data in EFI.items():
        assert run("mcopy", "-n", "-i", fat, f"::/EFI/BOOT/{name}", "-").stdout == data
    assert run("mcopy", "-n", "-i", fat, "::/EFI/BOOT/grub.cfg", "-").stdout.decode() == text                       # UEFI shows this one
    assert out.read_bytes().count(fat.read_bytes()) == 2                                                            # as a file and as the EFI partition: no old copy is left
    tree = defaults(out)
    more = {str(p.relative_to(PRODUCT)): p.read_bytes() for p in PRODUCT.rglob("*") if p.is_file() and "__pycache__" not in p.parts}
    assert {"etc/anaconda/conf.d/90-tgos.conf", "usr/share/anaconda/addons/org_tgos_kernel_key/kernel_key.py"} <= set(more)
    if LOOK.exists():
        run(sys.executable, "-I", "-B", LOOK / "draw/installer.py", tmp_path / "look", "dark", *fonts)
        look = {str(p.relative_to(tmp_path / "look")): p.read_bytes() for p in (tmp_path / "look").rglob("*") if p.is_file()}
        assert {"usr/share/anaconda/addons/org_tgos_look/look.py", *(f"usr/share/fonts/tgos/{font.name}" for font in fonts)} <= set(look) and not set(look) & set(more)
        more |= look
    found = {str(p.relative_to(tree)): p.read_bytes() for p in tree.rglob("*") if p.is_file()}
    assert found == more | {DEFAULTS: found[DEFAULTS]}                                                               # every file at its place, and nothing else
    assert {oct(p.stat().st_mode & 0o7777) for p in tree.rglob("*") if p.is_dir()} == {"0o755"}                      # unpacking gives /usr and /usr/share these rights
    table = run("cpio", "-itv", "--quiet", input=gzip.decompress(extract(out, "/images/product.img")), env=dict(os.environ, TZ="UTC", LC_ALL="C")).stdout.decode().splitlines()
    assert len(table) == 1 + len(list(tree.rglob("*"))) and all("root     root" in line and "Jan  1  1970" in line for line in table)          # the same input gives the same file
    head, text = (tree / DEFAULTS).read_text().split("\n%end\n", 1)
    assert head.startswith("# TGOS") and "\n%pre\n" in head
    assert text == BASE + KS.split("\n", 1)[1]                                                                      # every command and script, in the same order
    assert extract(out, "/osbuild.ks").decode() == KS and extract(out, "/images/install.img") == extract(iso, "/images/install.img")


def test_the_files_for_the_installer_get_the_rights_of_a_system_and_nothing_strange_comes_along(tmp_path):
    """A checkout with other rights, or the leftovers of a test run, must not reach the medium; a link would point to something on the build PC. This checkout has no packaging/look: the installer is
    built without it."""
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
    assert not list(tree.rglob("*tgos_look*")) and "without a look" in r.stdout
    assert not list(tree.rglob("__pycache__")) and (tree / "etc/anaconda/conf.d/90-tgos.conf").is_file()
    assert {oct(p.stat().st_mode & 0o7777) for p in tree.rglob("*")} == {"0o755", "0o644"}
    out.unlink()
    (conf / "link.conf").symlink_to("/etc/passwd")
    r, out = finish(tmp_path / "in.iso", script=repo / "lab" / SCRIPT.name)
    assert r.returncode == 1 and "something else than files and folders" in r.stderr and nothing_left(out)


@pytest.mark.skipif(not LOOK.exists(), reason="without the look")
def test_no_medium_comes_out_with_half_a_look_or_with_a_look_over_our_own_files(tmp_path):
    iso = medium(tmp_path)
    r, out = finish(iso, None, SCRIPT, tmp_path / "AdwaitaSans-Regular.ttf")                                        # a font that can't be read
    assert r.returncode == 1 and "AdwaitaSans-Regular.ttf" in r.stderr and nothing_left(out)
    repo = tmp_path / "repo"
    for folder in "lab", "image/installer/product", "packaging/look":
        shutil.copytree(REPO / folder, repo / folder, symlinks=True, ignore=lambda at, names: [n for n in names if n == "__pycache__" or at.endswith("/lab") and n != SCRIPT.name])
    twice = "etc/anaconda/conf.d/90-tgos.conf"
    (repo / "packaging/look/installer/product" / twice).parent.mkdir(parents=True)
    (repo / "packaging/look/installer/product" / twice).write_text("[User Interface]\n")
    r, out = finish(iso, script=repo / "lab" / SCRIPT.name)
    assert r.returncode == 1 and "the look has files that" in r.stderr and twice in r.stderr and nothing_left(out)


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


@pytest.mark.parametrize("cmdline, empty", [("inst.stage2=hd:LABEL=X rd.live.check quiet", False), ("inst.stage2=hd:LABEL=X inst.rescue quiet", True), ("quiet inst.rescue", True)])
def test_the_rescue_entry_does_not_run_the_installation_scripts(tmp_path, cmdline, empty):
    """Anaconda's rescue mode loads the defaults file too and runs its %post scripts on the system that it has mounted. The %pre section empties the file before it is read."""
    f = defaults(finish(medium(tmp_path))[1]) / DEFAULTS
    pre = f.read_text().split("\n%pre\n", 1)[1].split("%end\n", 1)[0]
    (tmp_path / "cmdline").write_text("BOOT_IMAGE=/images/pxeboot/vmlinuz " + cmdline + "\n")
    assert "/proc/cmdline" in pre and "/" + DEFAULTS in pre
    script = pre.replace("/proc/cmdline", str(tmp_path / "cmdline")).replace("/" + DEFAULTS, str(f))
    assert subprocess.run(["sh", "-c", script]).returncode == 0 and (f.stat().st_size == 0) is empty


@pytest.mark.parametrize("answer", ["clearpart --all --initlabel", "autopart --type=btrfs", "ignoredisk --only-use=vda", "zerombr", "user --name=tgos", "rootpw --lock", "reboot", "text"])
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
