import sys
from pathlib import Path
WT = Path("/tmp/e260/wt")
sys.path.insert(0, str(WT / "tests"))
sys.path.insert(0, str(WT / "src"))
import pytest
import test_pin_initrd_scripts as P
from tgos.policy import checks, cmdline as kcmd


@pytest.mark.parametrize("word", ['tgos.mode="protected"', "tgos.mode=prot''ected", 'tgos.mode=""protected""'])
def test_RB1_1_cap_not_strict_where_systemd_runs_the_barriers(tmp_path, word):
    """systemd unquotes (checked with systemd-analyze condition: succeeds), systemd_reads_protected agrees, but the cap
    script's raw substring match leaves the cap lenient: a failed cap does not stop the shell."""
    proc = "BOOT_IMAGE=(hd0,gpt2)/vmlinuz " + word
    cmd = kcmd.parse(proc)
    assert checks.systemd_reads_protected(cmd), "systemd's reading has the word, so barriers + measurement run"
    rc, calls = P.run(tmp_path, "tgos-pcr-cap.sh", proc, tpm2=True, rc=1)
    assert rc == 1 and calls == ["tgos-emergency"], ("cap lenient:", rc, calls)
