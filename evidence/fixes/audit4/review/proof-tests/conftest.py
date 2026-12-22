"""Review of wip/audit4-fixes (5691277): proof tests. They import the repository's own test helpers and the new
tests/test_audit4_boot.py, and re-use tests/conftest.py's autouse fixture. TGOS_REPO names the checkout (default: the
review copy /tmp/rv-a4). Run from the copy:
  PYTHONPATH=src PYTHONDONTWRITEBYTECODE=1 python3 -m pytest -q -p no:cacheprovider /tmp/rv-a4-report/proof-tests/"""
from __future__ import annotations

import importlib.util
import os
import sys
from pathlib import Path

REPO = Path(os.environ.get("TGOS_REPO", "/tmp/rv-a4"))
TESTS = REPO / "tests"
for p in (str(TESTS), str(REPO / "src")):
    if p not in sys.path:
        sys.path.insert(0, p)

_spec = importlib.util.spec_from_file_location("tgos_repo_tests_conftest", TESTS / "conftest.py")
_repo_conftest = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(_repo_conftest)

_fedora_vector_kernels_count_as_published = _repo_conftest._fedora_vector_kernels_count_as_published
pytest_configure = _repo_conftest.pytest_configure
