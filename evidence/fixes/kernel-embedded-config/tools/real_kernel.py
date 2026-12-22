"""E-371: read published TGOS images from the registry with tools/bootfiles.py's own reader and show that the kernel's
config file was compared with the config the kernel carries inside (CONFIG_IKCONFIG).

    python3 -I evidence/fixes/kernel-embedded-config/tools/real_kernel.py REF [REF ...]

Every layer is digest-checked by the reader. For each comparison it prints the vmlinuz and config digests, the
embedded config's digest, which decompressor ran (Python's zstd module or the zstd program) and the result. A control
then changes one byte of the config file and shows that the same comparison names it."""
import hashlib
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
sys.path.insert(0, str(ROOT / "tools"))
sys.path.insert(0, str(ROOT / "src"))
import bootfiles as tool  # noqa: E402  tools/bootfiles.py

from tgos.policy import bootfiles  # noqa: E402

compare = tool.kernel_config_match_problems


def logged(vmlinuz: bytes, config: bytes) -> list[str]:
    t = time.monotonic()
    inside = bootfiles.embedded_kernel_config(vmlinuz)
    problems = compare(vmlinuz, config)
    print(f"  vmlinuz {len(vmlinuz)} bytes sha256 {hashlib.sha256(vmlinuz).hexdigest()}")
    print(f"  config file {len(config)} bytes sha256 {hashlib.sha256(config).hexdigest()}")
    print(f"  config inside {len(inside)} bytes sha256 {hashlib.sha256(inside).hexdigest()}")
    print(f"  zstd by {'Python module ' + bootfiles._zstd_module().__name__ if bootfiles._zstd_module() else 'the zstd program'}")
    print(f"  problems {problems} ({time.monotonic() - t:.2f} s for both readings)")
    changed = config.replace(b"CONFIG_IKCONFIG_PROC=y", b"# CONFIG_IKCONFIG_PROC is not set", 1)
    assert changed != config
    print(f"  control, one line changed: {compare(vmlinuz, changed)}")
    return problems


tool.kernel_config_match_problems = logged
for ref in sys.argv[1:]:
    print(ref)
    for entry in tool.registry_boot_files(ref):
        print(f"  -> {entry['kernel_version']}: kernel_config_problems {entry['kernel_config_problems']}")
