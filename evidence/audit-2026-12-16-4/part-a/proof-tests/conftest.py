"""Audit 4, part A: proof tests. They import the repository's own test helpers (tests/test_ima_seal.py,
tests/test_tpm_identity.py) and re-use tests/conftest.py's autouse fixture, so that the Fedora vector kernels count as
published (K-10), as in the repository's own end-to-end tests. TGOS_REPO names the checkout (default: the audit copy)."""
from __future__ import annotations

import importlib.util
import os
import sys
from pathlib import Path

REPO = Path(os.environ.get("TGOS_REPO", "/tmp/audit4/part-a/repo"))
TESTS = REPO / "tests"
if str(TESTS) not in sys.path:
    sys.path.insert(0, str(TESTS))
if str(REPO / "src") not in sys.path:
    sys.path.insert(0, str(REPO / "src"))

_spec = importlib.util.spec_from_file_location("tgos_repo_tests_conftest", TESTS / "conftest.py")
_repo_conftest = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(_repo_conftest)

_fedora_vector_kernels_count_as_published = _repo_conftest._fedora_vector_kernels_count_as_published
pytest_configure = _repo_conftest.pytest_configure
