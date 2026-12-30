"""KWin's library with the color repair (packaging/kwin, D-620): its lists and patches belong together, a base with another KWin stops the build, one with the repair keeps its own, and the image
is not built with a library that is wrong. UNIT level: stand-ins answer for rpm and KWin, and nothing is compiled. E-1180 has the real step."""
import hashlib
import os
import re
import shutil
import subprocess
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parent.parent
HERE = REPO / "packaging/kwin"
PART = HERE / "library"
OURS, THEIRS, MARK = (re.search(rf"^{name}=(\S+)", (HERE / "base.sh").read_text(), re.M)[1] for name in ("ours", "theirs", "mark"))
VERSION = OURS.split("-")[0]
PATCHES = sorted((HERE / "patches").glob("*.patch"))


def lines(path):
    return [x.split() for x in path.read_text().splitlines() if x.strip() and not x.startswith("#")]


# --- the lists and the patches
def test_everything_is_for_one_version_of_kwin():
    source, = lines(PART / "sources.txt")
    assert {a.rsplit("/", 1)[1] for a in source[1:]} == {f"kwin-{VERSION}.tar.xz"}
    assert (PART / "makes.txt").read_text() == f"usr/lib64/libkwin.so.{VERSION}\n"
    assert set(re.findall(r"kwin-(\d[\d.]+\d)|libkwin\.so\.(\d\.[\d.]+\d)", (PART / "build.sh").read_text())) == {(VERSION, ""), ("", VERSION)}
    assert f"KWin {VERSION}" in (HERE / "README.md").read_text()


def test_the_readme_names_each_patch_with_where_it_comes_from():
    """KWin is under the GPL, and whoever renews this folder has to know which commit each file is."""
    table = dict(re.findall(r"^\| `(\d\d\d\d-[^`]+\.patch)` \| (.+) \|$", (HERE / "README.md").read_text(), re.M))
    assert PATCHES and sorted(table) == [p.name for p in PATCHES]
    assert [p.name[:4] for p in PATCHES] == [f"{n:04}" for n in range(1, len(PATCHES) + 1)]
    for patch in PATCHES:
        ids = re.findall(r"`([0-9a-f]{40})`", table[patch.name])
        assert ids or "ours" in table[patch.name], f"{patch.name}: a commit of KWin's, or a change of ours"
        for commit in ids:
            assert commit in patch.read_text(), f"{patch.name} does not name {commit}"
    assert all(any(word in x for p in PATCHES for x in p.read_text().splitlines() if x.startswith("+")) for word in (THEIRS, MARK)), "the names by which base.sh knows the repair"


def test_a_patch_changes_only_kwins_own_source():
    for patch in PATCHES:
        changed = re.findall(r"^\+\+\+ b/(\S+)", patch.read_text(), re.M)
        assert changed and all(x.startswith(("src/", "autotests/")) for x in changed), patch.name


def test_the_color_hardware_is_on_unless_somebody_switches_it_off():
    """The README tells a player to set the variable to 0. In KWin 6.8.4 it is off without the variable."""
    text = "".join(p.read_text() for p in PATCHES)
    added = [x for x in text.splitlines() if x.startswith("+") and "s_colorPipelineEnv" in x]
    assert len(added) == 1 and "s_colorPipelineEnv.value_or(" in added[0] and "value_or(false)" not in added[0]
    assert "KWIN_DRM_USE_COLOR_PIPELINE=0" in (HERE / "README.md").read_text()


def test_the_color_hardware_is_on_by_itself_for_radeon_cards_only():
    """D-620, point 3: the colors were compared with a model of a Radeon's display hardware and with nothing else, so NVIDIA and Intel cards stay as KWin 6.8.4 has them.

    KWin sets the switch in one line. All patches together take away one line and add one that name the switch (`m_colorPipelineSupported`, or the function
    `colorPipelineSupported()` that answers for it), the variable of the environment or the kernel's capability: the two of patch 0008, compared whole. A second line
    that sets the switch, more on the same line, or a changed line where the switch is read would decide anew for which cards it is on."""
    switch = [x for p in PATCHES for x in p.read_text().splitlines() if x.startswith(("+", "-")) and not x.startswith(("+++", "---"))
              and any(name in x for name in ("colorPipelineSupported", "s_colorPipelineEnv", "DRM_CLIENT_CAP_PLANE_COLOR_PIPELINE"))]
    assert switch == ["-        m_colorPipelineSupported = s_colorPipelineEnv.value_or(false) && drmSetClientCap(m_fd, DRM_CLIENT_CAP_PLANE_COLOR_PIPELINE, 1) == 0;",
                      "+        m_colorPipelineSupported = s_colorPipelineEnv.value_or(m_drmDevice->isAmdgpu()) && drmSetClientCap(m_fd, DRM_CLIENT_CAP_PLANE_COLOR_PIPELINE, 1) == 0;"]


def test_the_library_leaves_out_nothing_of_kwin():
    """Constants of the C++ standard library may be missing, which each program has from the compiler. A function of KWin's (_ZN4KWin...) never."""
    names = [x for x, in lines(PART / "lacks.txt")]
    assert names and all(re.match(r"_ZNSt6ranges\d|_ZSt\d|_ZTISt\d", x) for x in names)


# --- the image, with stand-ins
RPM = r"""#!/bin/bash
case "$*" in
  "-q --qf %{VERSION}-%{RELEASE}\n kwin-libs") [[ $KWIN ]] || { echo "package kwin-libs is not installed"; exit 1; }; echo "$KWIN" ;;
  "-q --qf [%{FILEDIGESTS} "*) echo "$DIGEST $LIBRARY" ;;
  "-ql kwin kwin-libs kwin-common") printf '%s\n' "$PROGRAM" "$PLUGIN" "$LIBRARY" /usr/share/kwin ;;
  *) echo "rpm: $*" >&2; exit 99 ;;
esac
"""
KWIN = r"""#!/bin/bash
# libkwin.so.6
[[ $0 == */kwin_wayland ]] || { echo "Could not load the Qt platform plugin"; exit 134; }
case "$*" in
  --version) [[ -z ${DEAD:-} ]] || exit 134; [[ -z ${FIRST:-} ]] || echo "$FIRST" >&2; [[ ${SILENT:-} ]] || echo "kwin $SAYS" ;;
  *--virtual*) [[ -z ${CRASHES:-} ]] || { echo "a crash"; exit 139; }; bash -c "${*: -1}" ;;
esac
"""


class Image:
    """An image whose base has this KWin, and the library that the first stage has made."""

    def __init__(self, folder: Path, base=f"{OURS}.fc45", library="Fedora's library", made=f"our library {MARK}"):
        self.folder, self.part = folder, folder / "part"
        shutil.copytree(HERE, self.part)
        (folder / "bin").mkdir()
        (lib := folder / "lib64").mkdir()
        self.library = lib / f"libkwin.so.{VERSION}"
        self.library.write_text(library)
        (lib / "libkwin.so.6").symlink_to(self.library.name)
        self.made = folder / f"compiled/usr/lib64/libkwin.so.{VERSION}"
        self.made.parent.mkdir(parents=True)
        self.made.write_text(made)
        self.program_file, self.plugin = folder / "kwin_wayland", folder / "screencast.so"
        self.plugin.write_text("a plugin that loads libkwin.so.6")
        for name, text in (("../kwin_wayland", KWIN.replace("$SAYS", base.split("-")[0])), ("rpm", RPM), ("wayland-info", "#!/bin/sh\necho \"interface: 'wl_compositor', version: 6\"\n"),
                           ("ldd", '#!/bin/sh\necho "  libc.so.6 => /lib64/libc.so.6"\ncase "$2" in *"${LACKS:-nothing}"*) echo "${ODD:-undefined symbol: _ZN4KWin1xEv} ($2)";; esac\n'),
                           ("getcap", '#!/bin/sh\n[ -z "$RIGHT" ] || echo "$1 $RIGHT"\n')):
            (folder / "bin" / name).write_text(text)
            (folder / "bin" / name).chmod(0o755)
        for name, old, new in (("base.sh", "file=/usr/lib64/libkwin.so.6", f"file={lib}/libkwin.so.6"), ("install.sh", "program=/usr/bin/kwin_wayland", f"program={self.program_file}"),
                               ("install.sh", "env -i PATH=/usr/bin ", f"env PATH={folder}/bin:/usr/bin:/bin ")):
            text = (self.part / name).read_text()
            assert text.count(old) == 1
            (self.part / name).write_text(text.replace(old, new))
        self.env = {"KWIN": base, "DIGEST": hashlib.sha256(b"Fedora's library" if library != f"a newer library {THEIRS}" else library.encode()).hexdigest(), "LIBRARY": str(self.library),
                    "PROGRAM": str(self.program_file), "PLUGIN": str(self.plugin), "RIGHT": "cap_sys_nice=ep", "COMPILED": str(folder / "compiled")}

    def run(self, script="install.sh", *words, **more):
        return subprocess.run(["bash", self.part / script, *(words or ("/",))], capture_output=True, text=True, timeout=60,
                              env={**os.environ, "PATH": f"{self.folder}/bin:{os.environ['PATH']}", **self.env, **more})


def test_the_library_of_this_build_comes_into_the_image(tmp_path):
    image = Image(tmp_path)
    done = image.run()
    assert done.returncode == 0, done.stderr
    assert image.library.read_text() == f"our library {MARK}" and image.library.stat().st_mode & 0o777 == 0o755
    assert (image.folder / "lib64/libkwin.so.6").is_symlink() and len(list((image.folder / "lib64").iterdir())) == 2
    assert f"kwin-check: kwin {VERSION} with the library ours of {OURS}, sha256 {hashlib.sha256(image.made.read_bytes()).hexdigest()}. 2 files" in done.stdout


def test_a_build_container_without_real_time_is_no_fault_of_kwin(tmp_path):
    """dev's image build of 2026-12-30 stopped here: KWin wrote a warning before its version, and both were compared with the package's number."""
    done = Image(tmp_path).run(FIRST="Failed to gain real time thread priority (See CAP_SYS_NICE in the capabilities(7) man page). error: Operation not permitted")
    assert done.returncode == 0, done.stderr
    assert f"kwin-check: kwin {VERSION} with the library" in done.stdout


def test_a_second_run_over_a_finished_image_exchanges_our_own_library(tmp_path):
    """lab/github/this-checkout.sh lays a change over a developer build. Its library has the repair and is ours, so it is no reason to leave out the new one."""
    image = Image(tmp_path, library=f"our library of yesterday {MARK}")
    assert image.run("library/needed.sh").returncode == 0
    done = image.run()
    assert done.returncode == 0 and image.library.read_text() == f"our library {MARK}", done.stderr


@pytest.mark.parametrize("damage, says", [
    (lambda i: i.made.unlink(), "the library is missing"),
    (lambda i: i.made.write_text("Fedora's library"), "has not the color repair"),
    (lambda i: i.env.update(RIGHT=""), "has another right than cap_sys_nice=ep: none"),
    (lambda i: i.env.update(RIGHT="cap_sys_nice,cap_sys_admin=ep"), "has another right than cap_sys_nice=ep: "),
    (lambda i: i.env.update(LACKS="screencast.so"), "screencast.so does not find what it needs: undefined symbol"),
    (lambda i: i.env.update(LACKS="kwin_wayland"), "kwin_wayland does not find what it needs"),
    (lambda i: i.env.update(LACKS="kwin_wayland", ODD="Symbol `_ZTVN4KWin11OutputLayerE' has different size in shared object, consider re-linking"), "kwin_wayland does not find what it needs: Symbol"),
    (lambda i: i.env.update(DEAD="1"), "KWin does not start"),
    (lambda i: i.env.update(FIRST="a warning", SILENT="1"), "KWin does not say its version: a warning"),
    (lambda i: i.env.update(CRASHES="1"), "KWin does not run without a screen: a crash"),
    (lambda i: (i.folder / "bin/wayland-info").write_text("#!/bin/sh\nexit 0\n"), "a program does not find KWin"),
    (lambda i: i.env.update(KWIN="6.8.5-1.fc45"), f"the base has KWin 6.8.5-1.fc45, and packaging/kwin was made for {OURS}"),
    (lambda i: i.env.update(KWIN=f"{VERSION}-31.fc45"), f"packaging/kwin was made for {OURS}"),
    (lambda i: i.env.update(KWIN=""), "the base has no package kwin-libs"),
    (lambda i: (i.library.rename(i.library.with_name("libkwin.so.6.8.9")), (i.folder / "lib64/libkwin.so.6").unlink(), (i.folder / "lib64/libkwin.so.6").symlink_to("libkwin.so.6.8.9")),
     f"KWin loads libkwin.so.6.8.9, and the library made here is libkwin.so.{VERSION}"),
])
def test_an_image_with_a_wrong_kwin_is_not_built(tmp_path, damage, says):
    image = Image(tmp_path)
    damage(image)
    done = image.run()
    assert done.returncode and says in done.stderr, done.stdout + done.stderr


def test_a_base_with_the_repair_keeps_its_own_kwin(tmp_path):
    """Also without anything compiled, because needed.sh has said so in the first stage."""
    image = Image(tmp_path, base="6.9.0-1.fc45", library=f"a newer library {THEIRS}")
    image.made.unlink()
    asked = image.run("library/needed.sh")
    assert asked.returncode == 3 and "NOTE the base's KWin 6.9.0-1.fc45 has merge request 10567 itself" in asked.stdout and "games may stutter with HDR again" in asked.stdout
    done = image.run()
    assert done.returncode == 0, done.stderr
    assert "NOTE the base's KWin" in done.stdout and "with the library the base's own" in done.stdout and image.library.read_text() == f"a newer library {THEIRS}"


@pytest.mark.parametrize("base", ["6.8.5-1.fc45", "6.9.0-1.fc45", f"{VERSION}-4.fc45", ""])
def test_another_kwin_without_the_repair_stops_the_compile_step(tmp_path, base):
    """A newer number is not enough: the merge request can come later than planned."""
    done = Image(tmp_path, base=base or "6.8.4-3.fc45").run("library/needed.sh", KWIN=base)
    assert done.returncode == 1 and (not base or f"the base has KWin {base}, " in done.stderr and "README.md" in done.stderr)


def test_only_the_image_itself_gets_the_library(tmp_path):
    image = Image(tmp_path)
    done = image.run("install.sh", str(tmp_path / "other"))
    assert done.returncode == 0 and "only the image itself" in done.stdout and image.library.read_text() == "Fedora's library"
