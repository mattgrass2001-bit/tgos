"""D-115: TGOS builds its own initramfs, and the image's own list of boot files learns it at build time.

The initramfs of a build is known only once it is built, so the repository's list (data/reference/boot-files.json) can hold
it only for a release, added before the release run builds (docs/build-and-test.md "Publishing a version"). For any other
build (dev, a pull request's image check) image/build/build.sh section 8b gives the image's own copy an entry named
"image build VERSION" (bootfiles.own_initramfs_entries), and only for a kernel that the list already holds for the image,
so the gate keeps its meaning for the kernel: an image with another kernel still stops. A remote verifier never trusts a
build-named entry: its list is the repository's, and no such name can enter it (test below). Section 7c keeps dracut's
log out of the image, because it names a random folder and the image would not reproduce (E-231, VIRTUAL).
"""
from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path

from test_boot_files import LIST, ROOT, fake_root, ref  # noqa: E402

BUILD = ROOT / "image/build/build.sh"
BUILD_INITRAMFS = ROOT / "image/build/build-initramfs.sh"
VERSION = "45.20261207-tgos.0.1.9"


def own(root: Path, entries: list[dict], image: str = "tgos") -> list[dict]:
    from tgos.policy.bootfiles import own_initramfs_entries
    return own_initramfs_entries(root, image, ref(entries), "ghcr.io/ublue-os/bazzite@sha256:" + "1" * 64, VERSION)


def test_a_listed_kernel_with_the_builds_own_initramfs_gets_a_build_named_entry(tmp_path):
    root, listed = fake_root(tmp_path, initrd=b"TGOS's own initramfs")
    base = dict(listed, initrd=[{"sha256": "a" * 64, "size": 9}], releases=["0.1.8"], pins_deployment=True)   # another initramfs, which the lab tried
    got = own(root, [base])
    assert len(got) == 1, got
    e = got[0]
    assert e["releases"] == [f"image build {VERSION}"] and e["published_images"] == [] and e["withdrawn"] == ""
    assert e["initrd"] == [{"sha256": hashlib.sha256(b"TGOS's own initramfs").hexdigest(), "size": 20}]
    for k in ("image", "kernel_version", "vmlinuz_sha256", "vmlinuz_authenticode_sha256", "vmlinuz_size"):
        assert e[k] == base[k], k
    assert "pins_deployment" not in e                      # K-11: only a lab run sets it, by hand, in the repository


def test_the_gate_passes_once_the_entry_is_in_the_images_list(tmp_path):
    from tgos.policy.bootfiles import check_image_root
    root, listed = fake_root(tmp_path, initrd=b"TGOS's own initramfs")
    base = dict(listed, initrd=[{"sha256": "a" * 64, "size": 9}], releases=["0.1.8"])
    assert check_image_root(root, "tgos", ref([base]))                                    # without it: stops
    assert check_image_root(root, "tgos", ref([base] + own(root, [base]))) == []


def test_no_entry_when_the_list_holds_the_initramfs_already(tmp_path):
    """A release: its initramfs was added under its version before the release images were built."""
    root, listed = fake_root(tmp_path)
    assert own(root, [listed]) == []


def test_no_entry_for_a_kernel_the_list_does_not_hold(tmp_path):
    from tgos.policy.bootfiles import check_image_root
    root, listed = fake_root(tmp_path)
    other = dict(listed, vmlinuz_sha256="b" * 64, initrd=[{"sha256": "a" * 64, "size": 9}])
    assert own(root, [other]) == []
    assert check_image_root(root, "tgos", ref([other]))                                   # the build stops


def test_no_entry_for_a_kernel_listed_only_under_another_authenticode_digest(tmp_path):
    root, listed = fake_root(tmp_path)
    other = dict(listed, vmlinuz_authenticode_sha256="c" * 64, initrd=[{"sha256": "a" * 64, "size": 9}])
    assert own(root, [other]) == []


def test_no_entry_for_a_kernel_listed_only_for_the_other_image(tmp_path):
    root, listed = fake_root(tmp_path)
    nvidia = dict(listed, image="tgos-nvidia", initrd=[{"sha256": "a" * 64, "size": 9}])
    assert own(root, [nvidia]) == [] and own(root, [nvidia], image="tgos-nvidia") != []


def test_no_entry_for_a_withdrawn_kernel(tmp_path):
    root, listed = fake_root(tmp_path)
    base = dict(listed, initrd=[{"sha256": "a" * 64, "size": 9}])
    withdrawn_elsewhere = dict(listed, image="tgos-nvidia", withdrawn="vulnerable (test)")
    assert own(root, [base, withdrawn_elsewhere]) == []


def test_no_build_named_entry_can_enter_the_repositorys_list():
    """The verifier's list holds releases only: every name is a version number, never "image build ..."."""
    from tgos.policy.bootfiles import BUILD_RELEASE_PREFIX
    names = [r for e in json.loads(LIST.read_text())["entries"] for r in e["releases"]]
    assert names and all(re.fullmatch(r"[0-9]+\.[0-9]+\.[0-9]+", r) for r in names), names
    assert not re.fullmatch(r"[0-9]+\.[0-9]+\.[0-9]+", (BUILD_RELEASE_PREFIX + VERSION)[:64])


# --- the build script --------------------------------------------------------------------------------------------------
def section(text: str, start: str, end: str) -> str:
    return text[text.index(start):text.index(end)]


def test_dracuts_log_stays_out_of_the_image():
    text = BUILD.read_text()
    s7c = section(text, "# --- 7c.", "BOOT_AFTER=$(boot_path_digest)")
    assert "/var/tmp/tgos-initramfs/dracut.log" in s7c and "rm -rf /var/tmp/tgos-initramfs" in s7c
    assert not re.search(r'REPORT_DIR[^\n]*\.log', s7c), "a log in /usr/share/tgos/build"
    assert '>"$REPORT_DIR/initramfs-tgos.txt"' in s7c                    # one line: the SHA-256 (lab/image-build.sh reads it)
    assert 'echo "TGOS initramfs (D-115): $(cat "$REPORT_DIR/initramfs-tgos.txt")"' in s7c     # in the build log
    assert "rebuild-base" not in text and "initramfs-reproducible" not in text


def test_build_initramfs_prints_only_the_digest_on_stdout():
    text = BUILD_INITRAMFS.read_text()
    dracut = [ln for ln in text.splitlines() if ln.startswith("DRACUT_NO_XATTR=1 /usr/bin/dracut")]
    assert len(dracut) == 1 and dracut[0].endswith(">&2") and "--reproducible" in dracut[0], dracut
    assert '--add "fido2 tgos-pin"' in dracut[0]
    assert text.rstrip().splitlines()[-1] == 'sha256sum "$out"'


def test_the_image_list_learns_the_initramfs_before_the_gate_reads_it():
    text = BUILD.read_text()
    s8b = text[text.index("# --- 8b."):]
    learn, gate = s8b.index("own_initramfs_entries(Path(\"/\")"), s8b.index("check_image_root(Path(\"/\"), image, listed)")
    assert learn < gate
    assert text.index("# --- 7c.") < text.index("# --- 8b.")
