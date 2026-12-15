#!/usr/bin/env python3
"""E-174 (KI-52): does tests/test_installer.py notice a wrong default for a flag that a later Anaconda renamed? Run from the repository's
root:

    python3 -I evidence/fixes/anaconda-flags/mutants.py

The test reads the add-ons from the repository's own tree, so each mutant runs in a copy of `tests/`, `image/installer/`, `lab/` and `docs/` in a
temporary folder (the repository is not changed). "none" is the code as it is.
"""
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

REPO = Path.cwd()
ADDONS = "image/installer/product/usr/share/anaconda/addons"
GUI = f"{ADDONS}/org_tgos_kernel_key/gui/spokes/kernel_key.py"
TUI = f"{ADDONS}/org_tgos_kernel_key/tui/spokes/kernel_key.py"
PASSWORD = f"{ADDONS}/org_tgos_user_password/tui/spokes/user_password.py"
MUTANTS = {
    "none": [],
    "P1 the graphical page stays in the list without the flag": [(GUI, 'getattr(flags, "automatedInstall", True)', 'getattr(flags, "automatedInstall", False)')],
    "P2 the graphical page reads the flag directly": [(GUI, 'getattr(flags, "automatedInstall", True)', "flags.automatedInstall")],
    "P3 the text page about the key: automatic counts as no": [(TUI, 'getattr(flags, "automatedInstall", True)', 'getattr(flags, "automatedInstall", False)')],
    "P4 the text page about the key: ksprompt counts as yes": [(TUI, 'getattr(flags, "ksprompt", False)', 'getattr(flags, "ksprompt", True)')],
    "P5 the text page about the key reads ksprompt directly": [(TUI, 'getattr(flags, "ksprompt", False)', "flags.ksprompt")],
    "P6 the password page is left out without the flag": [(PASSWORD, 'getattr(flags, "automatedInstall", False)', 'getattr(flags, "automatedInstall", True)')],
    "P7 the password page: ksprompt counts as no": [(PASSWORD, 'getattr(flags, "ksprompt", True)', 'getattr(flags, "ksprompt", False)')],
    "P8 the password page reads the flags directly": [(PASSWORD, 'getattr(flags, "automatedInstall", False) or not getattr(flags, "ksprompt", True)',
                                                       "flags.automatedInstall or not flags.ksprompt")],
    "P9 a missing GTK 3 is not caught": [(GUI, "except ValueError as exc:", "except TypeError as exc:")],
    "P10 a missing GTK 3 stays a ValueError": [(GUI, '    raise ImportError(f"TGOS', '    raise ValueError(f"TGOS')],
}


def main() -> None:
    for name, changes in MUTANTS.items():
        with tempfile.TemporaryDirectory() as tmp:
            for part in ("tests", "image/installer", "lab", "docs"):
                shutil.copytree(REPO / part, Path(tmp) / part, symlinks=True)
            for path, a, b in changes:
                text = (Path(tmp) / path).read_text()
                assert text.count(a) == 1, (name, a)
                (Path(tmp) / path).write_text(text.replace(a, b))
            p = subprocess.run([sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", "tests/test_installer.py"], cwd=tmp,
                               capture_output=True, text=True)
            print(f"{name:62} {p.stdout.strip().splitlines()[-1].strip('= ')}")


if __name__ == "__main__":
    main()
