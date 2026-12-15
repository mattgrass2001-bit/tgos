"""A pytest plugin that replays the CI failure of 2026-12-15 (tests/test_dashboard_helper.py, an empty result file, 4.4 s): it makes
the helper's reading of an empty result file take STALL seconds, as a busy machine can. Used by dashboard-check.py."""
import os
import time

import pytest

STALL = float(os.environ.get("TGOS_TEST_STALL", "1.5"))


@pytest.fixture(autouse=True)
def stall_on_an_empty_file(monkeypatch):
    from tgos.status import collectors
    read = collectors._json_file

    def slow(path, *a, **kw):
        try:
            empty = os.path.getsize(path) == 0
        except OSError:
            empty = False
        if empty:
            time.sleep(STALL)
        return read(path, *a, **kw)
    monkeypatch.setattr(collectors, "_json_file", slow)
