"""Reuse the scaffolding of tests/conftest.py (K-10 test vectors count as published, no ostree system) for the review
tests in this folder, and put tests/ on the import path for test_ima_seal's helpers. Nothing in tests/ is changed."""
from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
sys.path.insert(0, str(ROOT / "tests"))

_spec = importlib.util.spec_from_file_location("_tgos_tests_conftest", ROOT / "tests" / "conftest.py")
_mod = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(_mod)

pytest_configure = _mod.pytest_configure
_fedora_vector_kernels_count_as_published = _mod._fedora_vector_kernels_count_as_published
