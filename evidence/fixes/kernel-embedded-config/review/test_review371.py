"""Review probes for E-371. A failing test is a finding."""
import gzip, lzma, struct, subprocess, sys, shutil, zlib
sys.path.insert(0, str(__import__("pathlib").Path(__file__).resolve().parents[4] / "tests"))  # the repository's tests/
import pytest
from kernel_image import bzimage, compress, vmlinux
from test_boot_files import KERNEL_CONFIG
from tgos.policy import bootfiles
from tgos.policy.bootfiles import embedded_kernel_config, kernel_config_match_problems as match
CONFIG = KERNEL_CONFIG.read_bytes()

@pytest.mark.parametrize("module", [True, False], ids=["module", "program"])
def test_re1_second_zstd_frame_is_not_read(monkeypatch, module):
    """The kernel's unzstd decompresses the first frame only; the config here is in a second frame."""
    if not module: monkeypatch.setattr(bootfiles, "_zstd_module", lambda: None)
    elif bootfiles._zstd_module() is None: pytest.skip("no module")
    first, second = compress(vmlinux(None), "zstd"), compress(vmlinux(CONFIG), "zstd")
    image = bzimage(CONFIG, payload=first + second + struct.pack("<I", 1))
    assert match(image, CONFIG) != []

def test_re2_second_gzip_member_in_the_config_blob():
    """/proc/config.gz would be both members (zcat concatenates); only the first is compared."""
    blob = gzip.compress(CONFIG) + gzip.compress(b"CONFIG_CMDLINE_BOOL=y\n")
    assert match(bzimage(CONFIG, blob=blob), CONFIG) != []

@pytest.mark.parametrize("err", [OSError(28, "No space left on device"), PermissionError(13, "denied")])
def test_re3_zstd_program_os_errors_are_named(monkeypatch, err):
    monkeypatch.setattr(bootfiles, "_zstd_module", lambda: None)
    image = bzimage(CONFIG, "zstd")
    def boom(*a, **k): raise err
    monkeypatch.setattr(bootfiles.subprocess, "Popen", boom)
    assert match(image, CONFIG)

def test_re4_xz_dictionary_is_bounded(monkeypatch):
    """A .xz header that asks for a 1.5 GiB dictionary is decoded without a memory limit."""
    f = [{"id": lzma.FILTER_LZMA2, "preset": 0}]
    s = bytearray(lzma.compress(vmlinux(CONFIG), format=lzma.FORMAT_XZ, filters=f))
    # block header after the 12-byte stream header: size, flags, filter id 0x21, props size 1, dict byte, padding, crc32
    assert s[14] == 0x21 and s[15] == 1
    s[16] = 37   # 1.5 GiB
    hlen = (s[12] + 1) * 4
    struct.pack_into("<I", s, 12 + hlen - 4, zlib.crc32(bytes(s[12:12 + hlen - 4])))
    image = bzimage(CONFIG, payload=bytes(s))
    assert match(image, CONFIG) != []

def test_re5_duplicated_line_message():
    got = match(bzimage(CONFIG), CONFIG + CONFIG.splitlines(True)[0])
    print(got)
    assert "another order or with other line ends" not in got[0]
