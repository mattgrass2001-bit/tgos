"""tools/unpack-base.py: what it checks before it downloads 4.5 GB (E-500)."""
import importlib.util
from pathlib import Path

import pytest

spec = importlib.util.spec_from_file_location("unpack_base", Path(__file__).resolve().parents[1] / "tools/unpack-base.py")
ub = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ub)


def test_without_zstd_it_stops_before_the_download(tmp_path, monkeypatch):
    """Seen in a new cloud container on 2026-12-22: it downloaded the first layers, then died with a traceback about a missing file `zstd`."""
    monkeypatch.setattr(ub.importlib.util, "find_spec", lambda name: None)
    monkeypatch.setattr(ub.shutil, "which", lambda name: None)
    monkeypatch.setattr(ub, "Registry", lambda repo: pytest.fail("it asked the registry"))
    with pytest.raises(SystemExit, match="install the program `zstd`"):
        ub.main([str(tmp_path / "root")])
    assert not list(tmp_path.iterdir())


@pytest.mark.parametrize("have", ["compression", "zstandard", "zstd"])
def test_each_of_the_three_ways_is_enough(have, monkeypatch):
    monkeypatch.setattr(ub.importlib.util, "find_spec", lambda name: object() if name == have else None)
    monkeypatch.setattr(ub.shutil, "which", lambda name: "/usr/bin/zstd" if name == have else None)
    assert ub.can_decompress()
