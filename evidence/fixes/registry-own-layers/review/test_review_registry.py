import pytest
from test_bootfiles_own_layers import *  # noqa: F401,F403
from test_bootfiles_own_layers import (Registry, layer, tool, MOD, KVER, TGOS_INITRD, BASE_INITRD, BASE_LAYERS,
                                       hexsha, initrd_of)


def _ok(tool, reg_fn):
    """Either refuse (SystemExit) or return the digest the merged file system would show (TGOS's initramfs)."""
    try:
        got = reg_fn()
    except SystemExit:
        return
    assert initrd_of(got) == hexsha(TGOS_INITRD), "silently returned the base's initramfs"


def test_rr1_symlink_made_in_own_layer_then_boot_file_written_through_it(monkeypatch, tool):
    reg = Registry(monkeypatch, tool)
    own = layer(files={f"usr/lib/alias/{KVER}/initramfs.img": TGOS_INITRD}, links={"usr/lib/alias": "modules"})
    # tar order: put the symlink first
    import io, tarfile
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode="w:gz") as t:
        i = tarfile.TarInfo("./usr/lib/alias"); i.type = tarfile.SYMTYPE; i.linkname = "modules"; t.addfile(i)
        i = tarfile.TarInfo(f"./usr/lib/alias/{KVER}/initramfs.img"); i.size = len(TGOS_INITRD)
        t.addfile(i, io.BytesIO(TGOS_INITRD))
    ref = reg.tgos(buf.getvalue())
    _ok(tool, lambda: tool.registry_boot_files(ref))


def test_rr2_usrmerge_lib_symlink_in_base_path_lib_modules(monkeypatch, tool):
    reg = Registry(monkeypatch, tool)
    base_layers = [("chunkah rpm/filesystem", layer(links={"lib": "usr/lib"}))] + [(h, m()) for h, m in BASE_LAYERS]
    base = reg.image("ublue-os/bazzite", base_layers)
    ref = reg.tgos(layer({f"lib/modules/{KVER}/initramfs.img": TGOS_INITRD}), base=base, base_layers=base_layers)
    _ok(tool, lambda: tool.registry_boot_files(ref))


def test_rr3_labels_of_odd_type_exit_cleanly(monkeypatch, tool):
    reg = Registry(monkeypatch, tool)
    ref = reg.tgos(layer({"x": b"y"}), labels=["io.tgos.base.image"])
    with pytest.raises(SystemExit):
        tool.registry_boot_files(ref)
