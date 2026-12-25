"""The front page of the store, its picture and its settings (packaging/look)."""
import importlib.util
import re
import subprocess
import sys
from pathlib import Path

import pytest

LOOK = Path(__file__).parents[1] / "packaging/look"
PAGE = LOOK / "files/usr/share/ublue-os/bazaar/content.yaml"
yaml = pytest.importorskip("yaml")


def load(name):
    spec = importlib.util.spec_from_file_location(f"look_{name}", LOOK / name)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


check, store = load("check.py"), load("draw/store.py")
ROWS = yaml.safe_load(PAGE.read_text())["rows"]
SECTIONS = [row["section"] for row in ROWS if "section" in row]
APPS = [app for section in SECTIONS for app in section["appids"]["list"]]
LANGUAGES = {"en", "ru", "fr", "el", "de", "es", "it", "pt_BR", "uk_UA"}


def test_the_page_has_only_what_the_store_knows():
    assert [set(row) for row in ROWS] == [{"banner"}] + [{"section"}] * len(SECTIONS) and len(SECTIONS) >= 6
    assert set(ROWS[0]["banner"]) == {"height", "image"} and set(ROWS[0]["banner"]["image"]) == {"light-uri", "dark-uri", "fit", "can-shrink", "alt"}
    for section in SECTIONS:
        assert set(section) == {"title", "subtitle", "overflow-count", "appids"} and section["overflow-count"] == 6
        assert set(section["title"]) == set(section["subtitle"]["string"]) == LANGUAGES and all(section["title"].values())


def test_every_program_stands_there_once_and_the_ones_left_out_are_named():
    assert len(APPS) == len(set(APPS)) > 100
    left = re.findall(r"(?m)^#   ([\w.-]+)  +\S", PAGE.read_text())
    assert len(left) == 3 and not set(left) & set(APPS)
    assert "Bazzite" in PAGE.read_text().split("rows:")[0], "the selection is Bazzite's work"


def test_the_pictures_exist_and_are_the_ones_that_the_program_draws(tmp_path):
    image = ROWS[0]["banner"]["image"]
    kept = [LOOK / "files" / image[k].removeprefix("file:///") for k in ("light-uri", "dark-uri")]
    store.main(tmp_path)
    assert [(tmp_path / p.name).read_bytes() for p in kept] == [p.read_bytes() for p in kept]


@pytest.fixture
def base(tmp_path):
    (tmp_path / "usr/bin").mkdir(parents=True)
    (tmp_path / "usr/bin/bazaar").write_bytes("\0".join(check.STORE_KEYS).encode())
    (tmp_path / "usr/share/glib-2.0/schemas").mkdir(parents=True)
    (tmp_path / "usr/share/glib-2.0/schemas/io.github.kolunmi.Bazaar.gschema.xml").write_text('<key name="force-adwaita-icons" type="b">')
    (tmp_path / check.STORE).mkdir(parents=True)
    (tmp_path / check.STORE / "blocklist.yaml").write_text("blocklists:\n  - priority: 0\n    block:\n    - com.valvesoftware.Steam\n")
    (tmp_path / check.STORE / "main.yaml").write_text("---\nyaml-blocklist-paths:\n  - /x\n")
    return tmp_path


def test_the_build_names_what_the_store_lacks(base):
    assert check.store_before(base) == []
    (base / "usr/bin/bazaar").write_bytes(b"light-uri dark-uri can-shrink overflow-count hide-auto-update-options")
    (base / check.STORE / "blocklist.yaml").write_text(f"    - com.valvesoftware.Steam\n    - {APPS[5]}\n")
    (base / "usr/share/glib-2.0/schemas/io.github.kolunmi.Bazaar.gschema.xml").write_text("")
    assert [x.split()[0].strip('",') for x in check.store_before(base)] == ["start-on-curated", APPS[5], "the"]


def test_the_settings_are_added_once(base):
    for _ in range(2):
        done = subprocess.run(["bash", LOOK / "install.sh", base], capture_output=True, text=True)
        assert done.returncode == 0, done.stderr
    main = yaml.safe_load((base / check.STORE / "main.yaml").read_text())
    assert main == {"yaml-blocklist-paths": ["/x"], "start-on-curated": True, "hide-auto-update-options": True}
    assert (base / check.STORE / "main.yaml").read_text().count("start-on-curated") == 1
    assert "force-adwaita-icons=false" in (base / "usr/share/glib-2.0/schemas/51-tgos-store.gschema.override").read_text()
