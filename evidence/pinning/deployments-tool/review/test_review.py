import importlib.util, json, shutil, subprocess, sys
from pathlib import Path
import pytest
WT = Path("/tmp/e259/wt")
sys.path.insert(0, str(WT / "tests")); sys.path.insert(0, str(WT / "src"))
from test_deployments_tool import deploy, cfs_image, COMMIT_A, listfile, entries, run  # noqa

@pytest.fixture()
def tool():
    spec = importlib.util.spec_from_file_location("dtool_rev", WT / "tools/deployments.py")
    m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m); return m

def test_rd1_non_dev_non_release_build_id_is_accepted(tool, tmp_path, listfile):
    deploy(tmp_path, build_id="lab-test1")      # lab/image-build.sh --build-id accepts any ID
    assert run(tool, listfile, "add", "--image", "tgos", "--release", "0.1.9", "--sysroot", str(tmp_path)) == 1
    assert entries(listfile) == []

def test_rd2_deeply_nested_image_info_crashes_read(tool, tmp_path):
    d = deploy(tmp_path)
    (d / "usr/share/tgos/image-info.json").write_text("[" * 30000)
    assert tool.main(["read", "--sysroot", str(tmp_path)]) in (0, 1)   # must not raise RecursionError

def test_rd3_image_info_reached_through_a_directory_link(tool, tmp_path, listfile):
    d = deploy(tmp_path)
    outside = tmp_path / "outside"; outside.mkdir()
    (outside / "image-info.json").write_text((d / "usr/share/tgos/image-info.json").read_text())
    shutil.rmtree(d / "usr/share/tgos"); (d / "usr/share/tgos").symlink_to(outside)
    assert run(tool, listfile, "add", "--image", "tgos", "--release", "0.1.9", "--sysroot", str(tmp_path)) == 1

def test_rd4_tgos_version_with_escape_codes_reaches_the_terminal(tool, tmp_path, listfile, capsys):
    deploy(tmp_path, version="\x1b[2J evil")
    run(tool, listfile, "add", "--image", "tgos", "--release", "0.1.9", "--sysroot", str(tmp_path))
    assert "\x1b" not in capsys.readouterr().err

def test_rd5_entry_with_null_releases_crashes_add(tool, listfile):
    data = json.loads(listfile.read_text())
    data["entries"] = [{"image": "tgos", "cfs_sha256": "c" * 64, "releases": None}]
    listfile.write_text(json.dumps(data))
    assert run(tool, listfile, "add", "--image", "tgos", "--release", "0.1.9", "--cfs-sha256", "c" * 64) == 1

def test_rd6_add_to_withdrawn_entry_is_silent(tool, listfile, capsys):
    data = json.loads(listfile.read_text())
    data["entries"] = [{"image": "tgos", "cfs_sha256": "c" * 64, "releases": ["0.1.9"], "withdrawn": "unsafe"}]
    listfile.write_text(json.dumps(data))
    rc = run(tool, listfile, "add", "--image", "tgos", "--release", "0.1.10", "--cfs-sha256", "c" * 64)
    cap = capsys.readouterr()
    assert rc != 0 or "withdrawn" in (cap.out + cap.err).replace(str(listfile), "")

def test_rd7_copy_prefers_src_next_to_parent_dir(tmp_path):
    # a copy at <X>/y/deployments.py imports tgos from <X>/src before the system's own copy
    (tmp_path / "src/tgos/policy").mkdir(parents=True)
    (tmp_path / "src/tgos/__init__.py").write_text("print('PLANTED')\n")
    (tmp_path / "y").mkdir(); shutil.copy(WT / "tools/deployments.py", tmp_path / "y/deployments.py")
    r = subprocess.run([sys.executable, "-I", str(tmp_path / "y/deployments.py"), "verify"], capture_output=True, text=True)
    assert "PLANTED" not in r.stdout
