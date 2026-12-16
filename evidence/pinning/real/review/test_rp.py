import subprocess
from pathlib import Path
import test_pin_initrd_scripts as T
import test_verity_migrate as V


def test_rp2_cap_ignores_case_and_dash_spellings_systemd_accepts(tmp_path):
    # systemd's parse_boolean is case-insensitive, so =ON / =YES is a measured boot; the cap takes the graceful path
    # (failure ignored, exit 0, no "must work" branch).
    rc, calls = T.run(tmp_path, "tgos-pcr-cap.sh", "systemd.tpm2_measured_os=YES", tpm2=True, rc=1)
    assert rc != 0, "a measured boot with a TPM 2.0 whose cap fails must not start the shell"


def test_rp3_unsupported_fs_reruns_post_copy_every_start(tmp_path):
    root = V._root(tmp_path)
    cfs = tmp_path / "sysroot/ostree/boot.1/default/0123abcd/0"
    cfs.mkdir(parents=True); (cfs / ".ostree.cfs").write_text("x")
    for _ in range(2):  # ext4 without 'verity': the ioctl answers ENODATA = "missing", before and after
        o = V.Ostree(value=None)
        rc = V.m.main(root=tmp_path, runner=o, state=lambda p: "missing")
        assert "admin post-copy" not in o.did(), "full-repository scan on every start"
