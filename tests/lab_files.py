"""Files that only the TGOS lab has, under /srv/tgos-lab (docs/build-and-test.md). A test that reads one runs only where this user
can read it. On the development PC outside the lab, /srv/tgos-lab exists and parts of it belong to root: asking pathlib whether a
path in such a folder exists raises PermissionError (Python 3.13 and earlier), and that stopped the whole test file at collection."""
from __future__ import annotations

import os
from pathlib import Path


def readable(path: Path) -> bool:
    """True if `path` is a file that this user can read, or a folder that it can list and enter. Never raises."""
    try:
        if path.is_dir():
            return os.access(path, os.R_OK | os.X_OK)
        return path.is_file() and os.access(path, os.R_OK)
    except OSError:
        return False
