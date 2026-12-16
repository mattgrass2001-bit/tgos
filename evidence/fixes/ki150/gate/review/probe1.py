import sys
sys.path.insert(0, sys.argv[1] + "/src")
from pathlib import Path
from tgos.policy.bootfiles import kernel_config_problems as kp
GOOD = Path(sys.argv[1] + "/tests/fixtures/kernel-config/7.3.6-ogc4.1.fc45.x86_64.lines").read_text()
def show(n, t): print(n, kp(t))
show("good", GOOD)
# 1 EMBED line simply absent (kernel could have it on; gate never requires it to be named)
show("embed-line-absent", GOOD.replace("# CONFIG_BOOT_CONFIG_EMBED is not set\n", ""))
# 2 minimal 4-line config
show("minimal", 'CONFIG_X86_64=y\nCONFIG_BLK_DEV_INITRD=y\nCONFIG_INITRAMFS_SOURCE=""\n# CONFIG_CMDLINE_BOOL is not set\n')
# 3 splitlines separators: Kconfig splits on \n only
show("vt-split", GOOD.replace("CONFIG_X86_64=y\n", "CONFIG_X86_64=y\x0b\n"))
show("u2028", GOOD.replace('CONFIG_INITRAMFS_SOURCE=""\n', 'CONFIG_INITRAMFS_SOURCE="" CONFIG_CMDLINE_OVERRIDE=y\n'))
show("embed-hidden-by-ff", GOOD.replace("# CONFIG_BOOT_CONFIG_EMBED is not set\n", "# CONFIG_BOOT_CONFIG_EMBED is not set\x0cCONFIG_BOOT_CONFIG_EMBED=y\n"))
# 4 trailing text Kconfig accepts after 'is not set'? gate strict
show("not-set-trailing", GOOD.replace("# CONFIG_CMDLINE_BOOL is not set", "# CONFIG_CMDLINE_BOOL is not set "))
# 5 BOM
show("bom", "﻿" + GOOD)
# 6 value line with CMDLINE present but BOOL off (Kconfig ignores) -> refused
show("cmdline-with-bool-off", GOOD + 'CONFIG_CMDLINE="x"\n')
# 7 Other embed route: CMDLINE_FROM_BOOTCONFIG alone
show("from-bootconfig", GOOD + "CONFIG_CMDLINE_FROM_BOOTCONFIG=y\n")
# 8 =m forms
show("embed=m", GOOD.replace("# CONFIG_BOOT_CONFIG_EMBED is not set", "CONFIG_BOOT_CONFIG_EMBED=m"))
