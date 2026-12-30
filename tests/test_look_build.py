"""The compile step of the look (packaging/look/build, D-501): its lists, what fetch.sh takes and refuses, what run.sh stops at, and how the results get into the image.
UNIT level: no network, no root and no compiler. A small web server on this PC stands in for Fedora's, and stand-ins for rpm and podman answer. E-1000 has the real step."""
import hashlib
import http.server
import os
import re
import shutil
import subprocess
import threading
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parent.parent
LOOK = REPO / "packaging/look"
BUILD = LOOK / "build"
PACKAGING = REPO / "packaging"
PARTS = sorted(p.parent.name for p in BUILD.glob("*/build.sh"))
OTHERS = sorted(p.parent for p in PACKAGING.glob("*/*/build.sh"))                           # what other folders of packaging/ bring along, and take with them when they are left out
PACKAGES = [BUILD / "packages.txt", *(p / "packages.txt" for p in OTHERS if (p / "packages.txt").exists())]
LISTS = [*PACKAGES, *sorted(BUILD.glob("*/sources.txt")), *(p / "sources.txt" for p in OTHERS if (p / "sources.txt").exists())]
SUM = lambda data: hashlib.sha256(data).hexdigest()                                       # noqa: E731


def lines(path):
    return [x.split() for x in path.read_text().splitlines() if x.strip() and not x.startswith("#")]


# --- the lists -----------------------------------------------------------------------------------------------------------------------------
def test_every_line_of_the_lists_is_a_checksum_and_addresses_of_one_file():
    everything = [x for path in LISTS for x in lines(path)]
    assert len(everything) > 10
    for total, *addresses in everything:
        assert re.fullmatch("[0-9a-f]{64}", total) and addresses, (total, addresses)
        assert all(re.fullmatch(r"https://[\w.-]+/[\w./~+-]+", a) for a in addresses), addresses
        assert len({a.rsplit("/", 1)[1] for a in addresses}) == 1, f"one name for one file: {addresses}"
    names = [x[1].rsplit("/", 1)[1] for x in everything]
    assert len(set(names)) == len(names) and len({x[0] for x in everything}) == len(names), "a file stands there twice"
    # two versions of one package, for example after a line was added for a new base and the old one forgotten
    rpms = [x[1] for path in PACKAGES for x in lines(path)]
    packages = [x.rsplit("/", 1)[1].rsplit("-", 2)[0] for x in rpms]
    assert all(x.endswith(".rpm") for x in rpms) and len(set(packages)) == len(packages)


def test_every_part_says_what_it_makes_and_no_two_make_the_same():
    assert PARTS and PARTS == sorted(p.parent.name for p in BUILD.glob("*/makes.txt"))
    makes = [x for part in [*(BUILD / name for name in PARTS), *OTHERS] for x in (part / "makes.txt").read_text().splitlines()]
    assert len(set(makes)) == len(makes) and all(re.fullmatch(r"usr/lib64/(qt6/(plugins|qml/org/tgos)/[\w./]+\.so|lib\w+\.so(\.\d+){3})", x) for x in makes)


# --- fetch.sh ------------------------------------------------------------------------------------------------------------------------------
@pytest.fixture
def server(tmp_path):
    """A folder on http://127.0.0.1, and the names that were asked for."""
    folder, asked = tmp_path / "web", []
    folder.mkdir()

    class Handler(http.server.SimpleHTTPRequestHandler):
        def __init__(self, *args):
            super().__init__(*args, directory=folder)

        def log_message(self, *args):
            asked.append(self.path)

    web = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=web.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{web.server_port}", folder, asked
    web.shutdown()
    web.server_close()


def step(tmp_path, packages, name="build", **parts):
    """A copy of the scripts with another list, and other parts."""
    copy = tmp_path / name
    copy.mkdir(parents=True)
    for script in ("fetch.sh", "run.sh", "lib.sh", "parts.sh"):
        shutil.copy(BUILD / script, copy)
    (copy / "packages.txt").write_text("# a list\n\n" + "".join(f"{total}  {' '.join(addresses)}\n" for total, *addresses in packages))
    for part, files in parts.items():
        (copy / part).mkdir()
        for file, text in files.items():
            (copy / part / file.replace("_", ".")).write_text(text)
    return copy


def fetch(copy, to, **env):
    clean = {k: v for k, v in os.environ.items() if k.lower() not in ("http_proxy", "https_proxy", "all_proxy", "tgos_build_cache")}
    return subprocess.run(["bash", copy / "fetch.sh", to], capture_output=True, text=True, timeout=100, env=clean | env)


def test_fetch_brings_every_file_of_every_list(tmp_path, server):
    at, web, _ = server
    files = {f"p{i}-1-1.rpm": os.urandom(3000) for i in range(9)} | {"source-1.tar.xz": b"\0source"}
    for name, data in files.items():
        (web / name).write_bytes(data)
    copy = step(tmp_path, [(SUM(d), f"{at}/{n}") for n, d in files.items() if n.endswith(".rpm")],
                part={"sources_txt": f"# the source\n{SUM(files['source-1.tar.xz'])}  {at}/source-1.tar.xz\n"})
    done = fetch(copy, tmp_path / "to")
    assert done.returncode == 0, done.stderr
    assert {p.name: p.read_bytes() for p in (tmp_path / "to").iterdir()} == files, "all of them, and nothing half done beside them"
    assert {p.stat().st_mode & 0o777 for p in (tmp_path / "to").iterdir()} == {0o644}


def test_fetch_refuses_a_file_with_another_checksum_and_names_it(tmp_path, server):
    at, web, _ = server
    (web / "good-1.rpm").write_bytes(b"good")
    (web / "other-1.rpm").write_bytes(b"what somebody put there")
    copy = step(tmp_path, [(SUM(b"good"), f"{at}/good-1.rpm"), (SUM(b"what we want"), f"{at}/other-1.rpm")])
    done = fetch(copy, tmp_path / "to", TGOS_BUILD_CACHE=str(tmp_path / "cache"))
    assert done.returncode == 1 and "not the file of the list: other-1.rpm\n" in done.stderr
    assert f"{SUM(b'what somebody put there')}, the list says {SUM(b'what we want')}" in done.stderr
    assert [p.name for p in (tmp_path / "to").iterdir()] == [p.name for p in (tmp_path / "cache").iterdir()] == ["good-1.rpm"]


def test_fetch_takes_the_second_address_when_the_first_is_dead_or_gives_something_else(tmp_path, server):
    at, web, _ = server
    for folder, data in (("old", b"an error page"), ("new", b"the file")):
        (web / folder).mkdir()
        (web / folder / "b-1.rpm").write_bytes(data)
    (web / "a-1.rpm").write_bytes(b"a")
    copy = step(tmp_path, [(SUM(b"a"), "http://127.0.0.1:9/a-1.rpm", f"{at}/nowhere/a-1.rpm", f"{at}/a-1.rpm"), (SUM(b"the file"), f"{at}/old/b-1.rpm", f"{at}/new/b-1.rpm")])
    done = fetch(copy, tmp_path / "to")
    assert done.returncode == 0, done.stderr
    assert (tmp_path / "to/a-1.rpm").read_bytes() == b"a" and (tmp_path / "to/b-1.rpm").read_bytes() == b"the file"


def test_fetch_asks_the_network_only_for_what_it_does_not_have(tmp_path, server):
    at, web, asked = server
    (web / "a-1.rpm").write_bytes(b"a")
    copy, cache = step(tmp_path, [(SUM(b"a"), f"{at}/a-1.rpm")]), {"TGOS_BUILD_CACHE": str(tmp_path / "cache")}
    assert fetch(copy, tmp_path / "one", **cache).returncode == 0 and len(asked) == 1
    assert fetch(copy, tmp_path / "one").returncode == 0 and fetch(copy, tmp_path / "two", **cache).returncode == 0
    assert len(asked) == 1 and (tmp_path / "two/a-1.rpm").read_bytes() == b"a"
    for damaged in "cache/a-1.rpm", "one/a-1.rpm":
        (tmp_path / damaged).write_bytes(b"half")
    assert fetch(copy, tmp_path / "one", **cache).returncode == 0 and len(asked) == 2, "a damaged file is fetched again"
    assert (tmp_path / "one/a-1.rpm").read_bytes() == (tmp_path / "cache/a-1.rpm").read_bytes() == b"a"


def test_a_folder_beside_the_look_brings_its_own_part(tmp_path, server):
    """Console mode's page in Settings is compiled with the rest, and a version without the folder of console mode asks for nothing of it."""
    at, web, asked = server
    for name in "qt-1-1.rpm", "kcm-1-1.rpm", "source-1.tar.xz":
        (web / name).write_bytes(name.encode())
    copy = step(tmp_path, [(SUM(b"qt-1-1.rpm"), f"{at}/qt-1-1.rpm")], name="packaging/look/build")
    page = tmp_path / "packaging/console/settings"
    page.mkdir(parents=True)
    (page / "build.sh").write_text(MAKE)
    (page / "packages.txt").write_text(f"{SUM(b'kcm-1-1.rpm')}  {at}/kcm-1-1.rpm\n")
    (page / "sources.txt").write_text(f"{SUM(b'source-1.tar.xz')}  {at}/source-1.tar.xz\n")
    assert fetch(copy, tmp_path / "with").returncode == 0
    assert sorted(p.name for p in (tmp_path / "with").iterdir()) == ["kcm-1-1.rpm", "qt-1-1.rpm", "source-1.tar.xz"]
    shutil.rmtree(page.parent)
    assert fetch(copy, tmp_path / "without").returncode == 0
    assert [p.name for p in (tmp_path / "without").iterdir()] == ["qt-1-1.rpm"]


# --- run.sh --------------------------------------------------------------------------------------------------------------------------------
RPM = """#!/bin/sh
case "$*" in
  -qa*) printf '%s\\n' glibc-2.44-3.fc45.src.rpm kf6-kconfig-6.33.0-1.fc45.src.rpm "$BASE_QT" ;;
  -qp*) echo "qt6-qtbase-devel 6.12.1-1.fc45 qt6-qtbase-6.12.1-1.fc45.src.rpm"; echo "patch 2.8.1-1.fc45 patch-2.8.1-1.fc45.src.rpm" ;;
  -i*) echo "installed: $*" ;;
esac
"""


def run(tmp_path, base_qt="qt6-qtbase-6.12.1-1.fc45.src.rpm", copy=None, **parts):
    copy = copy or step(tmp_path, [(SUM(b"qt"), "https://x/qt.rpm"), (SUM(b"patch"), "https://x/patch.rpm")], **parts)
    if not (tmp_path / "sources").exists():
        (tmp_path / "sources").mkdir()
        (tmp_path / "sources/qt.rpm").write_bytes(b"qt")
        (tmp_path / "sources/patch.rpm").write_bytes(b"patch")
    (tmp_path / "bin").mkdir()
    (tmp_path / "bin/rpm").write_text(RPM)
    (tmp_path / "bin/rpm").chmod(0o755)
    return subprocess.run(["bash", copy / "run.sh", tmp_path / "sources", tmp_path / "out"], capture_output=True, text=True, timeout=60, stdin=subprocess.DEVNULL,
                          env=os.environ | {"PATH": f"{tmp_path}/bin:{os.environ['PATH']}", "BASE_QT": base_qt, "TMPDIR": str(tmp_path)})


def test_a_base_with_another_version_stops_the_step_and_names_the_line_to_renew(tmp_path):
    done = run(tmp_path, base_qt="qt6-qtbase-6.12.2-1.fc45.src.rpm")
    assert done.returncode and "installed:" not in done.stdout
    assert "These lines have to be renewed" in done.stderr and "qt6-qtbase-devel 6.12.1-1.fc45 is made from qt6-qtbase-6.12.1-1.fc45.src.rpm, the base has qt6-qtbase-6.12.2-1.fc45.src.rpm" in done.stderr
    assert "patch" not in done.stderr, "the base has no sister of that one, so nothing can be wrong with it"


def test_with_the_versions_of_the_base_the_packages_are_installed(tmp_path):
    done = run(tmp_path)
    assert done.returncode == 0, done.stderr
    assert re.search(r"installed: -i .*--nodeps .*sources/qt\.rpm .*sources/patch\.rpm\n", done.stdout)


@pytest.mark.parametrize("damage, says", [(lambda f: f.write_bytes(b"other"), "qt.rpm has not the checksum of packages.txt"), (lambda f: f.unlink(), "qt.rpm is missing")])
def test_run_checks_every_file_once_more(tmp_path, damage, says):
    (tmp_path / "sources").mkdir()
    (tmp_path / "sources/qt.rpm").write_bytes(b"qt")
    (tmp_path / "sources/patch.rpm").write_bytes(b"patch")
    damage(tmp_path / "sources/qt.rpm")
    done = run(tmp_path)
    assert done.returncode and says in done.stderr and "installed:" not in done.stdout


MAKE = 'mkdir -p "$DESTDIR/usr/lib64"; echo text >"$DESTDIR/usr/lib64/a.so"\n'


@pytest.mark.parametrize("script, makes, says", [
    ("echo the compiler says no; exit 3\n", "usr/lib64/a.so\n", "the part one could not be built"),
    (MAKE, "usr/lib64/a.so\nusr/lib64/b.so\n", "< usr/lib64/b.so"),                                    # promised and not made
    (MAKE + 'touch "$DESTDIR/usr/lib64/c.so"\n', "usr/lib64/a.so\n", "> usr/lib64/c.so"),              # made and not promised
    (MAKE, "usr/lib64/a.so\n", "usr/lib64/a.so is no shared object"),
])
def test_a_part_that_fails_or_makes_something_else_stops_the_step(tmp_path, script, makes, says):
    done = run(tmp_path, one={"build_sh": script, "makes_txt": makes})
    assert done.returncode and says in done.stderr, done.stderr
    assert not list(tmp_path.glob("look-build.*")), "its work folder is gone"


@pytest.mark.parametrize("makes, says", [("usr/lib64/b.so\n", "< usr/lib64/b.so"), ("usr/lib64/a.so\n", "usr/lib64/a.so is no shared object")])
def test_a_part_from_beside_the_look_is_checked_like_the_others(tmp_path, makes, says):
    copy = step(tmp_path, [(SUM(b"qt"), "https://x/qt.rpm")], name="packaging/look/build")
    page = tmp_path / "packaging/console/settings"
    page.mkdir(parents=True)
    (page / "packages.txt").write_text(f"{SUM(b'patch')}  https://x/patch.rpm\n")
    (page / "build.sh").write_text(MAKE)
    (page / "makes.txt").write_text(makes)
    done = run(tmp_path, copy=copy)
    assert done.returncode and says in done.stderr, done.stderr
    assert re.search(r"installed: .*sources/qt\.rpm .*sources/patch\.rpm\n", done.stdout) and re.search(r"^console-settings: \d+ s$", done.stdout, re.M)


@pytest.mark.parametrize("answer, builds", [(0, True), (3, False), (1, None), (2, None)])
def test_a_part_can_say_that_this_base_does_not_need_it(tmp_path, answer, builds):
    """KWin's color repair (packaging/kwin) goes by itself with the first base that has it. Its packages may be missing or too old then, and nothing of it is promised."""
    copy = step(tmp_path, [(SUM(b"qt"), "https://x/qt.rpm")], name="packaging/look/build")
    part = tmp_path / "packaging/kwin/library"
    part.mkdir(parents=True)
    (part / "needed.sh").write_text(f"echo asked; exit {answer}\n")
    (part / "build.sh").write_text("echo compiled; exit 1\n")
    (part / "makes.txt").write_text("usr/lib64/a.so\n")
    (part / "packages.txt").write_text(f"{SUM(b'patch')}  https://x/patch.rpm\n")
    done = run(tmp_path, copy=copy)
    assert done.stdout.startswith("asked\n"), "before anything else"
    assert ("compiled" in done.stdout) == bool(builds) and ("sources/patch.rpm" in done.stdout) == bool(builds)
    assert (done.returncode == 0) == (builds is False) and ("kwin/library does not fit this base" in done.stderr) == (builds is None), done.stderr


THEIRS = next((str(p)[1:] for p in (Path("/usr/lib/x86_64-linux-gnu/libz.so.1"), Path("/usr/lib64/libz.so.1"), Path("/usr/lib/libz.so.1")) if p.exists()), "")


@pytest.mark.skipif(not THEIRS or not all(map(shutil.which, ("gcc", "nm", "readelf"))), reason="no compiler here")
@pytest.mark.parametrize("name, says", [("libother.so.1", "has another name inside than the base's: libother.so.1"), ("libz.so.1", "lacks what the base's gives to programs: ")])
def test_a_library_in_the_place_of_the_bases_has_all_that_programs_take_from_it(tmp_path, name, says):
    """The list of drives is in a library that every program with a file window loads (D-590). One without a function that a program needs would keep that program from starting."""
    build = f"""mkdir -p "$DESTDIR/{Path(THEIRS).parent}"
        echo 'int one(void) {{ return 1; }}' | gcc -shared -fPIC -Wl,-z,relro,-z,now -Wl,-soname={name} -x c - -o "$DESTDIR/{THEIRS}"
        """
    done = run(tmp_path, one={"build_sh": build, "makes_txt": THEIRS + "\n"})
    assert done.returncode and f"{THEIRS} {says}" in done.stderr, done.stderr
    assert ("another name" in done.stderr) == (name != "libz.so.1") and "exports more than Qt asks for" not in done.stderr


@pytest.mark.skipif(not THEIRS or not all(map(shutil.which, ("gcc", "nm", "readelf"))), reason="no compiler here")
@pytest.mark.parametrize("beside", ["lacks_txt", "nothing", "other"])
def test_a_library_may_lack_only_the_names_that_its_own_part_writes_down(tmp_path, beside):
    """KWin's library (packaging/kwin/library/lacks.txt). One name that is not in the list still stops the step, and the list of one part is no excuse for another."""
    names = sorted({x.split()[-1] for x in subprocess.run(["nm", "-D", "--defined-only", "--extern-only", f"/{THEIRS}"], capture_output=True, text=True, check=True).stdout.splitlines()})
    build = f"""mkdir -p "$DESTDIR/{Path(THEIRS).parent}"
        echo 'int one(void) {{ return 1; }}' | gcc -shared -fPIC -Wl,-z,relro,-z,now -Wl,-soname=libz.so.1 -x c - -o "$DESTDIR/{THEIRS}"
        """
    written = "# the reason\n" + "".join(f"{x}\n" for x in (names if beside != "nothing" else names[1:]))
    parts = {"one": {"build_sh": build, "makes_txt": THEIRS + "\n"}}
    if beside == "other":
        parts["two"] = {"build_sh": MAKE, "makes_txt": "usr/lib64/a.so\n", "lacks_txt": written}
    else:
        parts["one"]["lacks_txt"] = written
    done = run(tmp_path, **parts)
    lacks = re.findall(r"lacks what the base's gives to programs: (.*)", done.stderr)
    assert lacks == {"lacks_txt": [], "nothing": [names[0]], "other": [" ".join(names)]}[beside], done.stderr
    assert (done.returncode == 0) == (beside == "lacks_txt"), done.stderr


# --- the way into the image ----------------------------------------------------------------------------------------------------------------
@pytest.fixture
def small_look(tmp_path):
    """install.sh with nothing around it but the compiled parts: the rest of the look takes seconds, and tests/test_look.py has it."""
    look = tmp_path / "look"
    look.mkdir()
    text = (LOOK / "install.sh").read_text()
    start, end = text.index("# the compiled parts"), text.index("# the icons are drawn here")
    head = text[:text.index('LOOKS="')]
    (look / "install.sh").write_text(head + text[start:end] + next(line for line in text.splitlines() if '/check.py" after ' in line) + "\n")
    shutil.copy(LOOK / "check.py", look)
    shutil.copytree(BUILD, look / "build")
    compiled = tmp_path / "compiled"
    for path in (x for part in PARTS for x in (BUILD / part / "makes.txt").read_text().split()):
        (compiled / path).parent.mkdir(parents=True, exist_ok=True)
        (compiled / path).write_text("a plugin")
        (compiled / path).chmod(0o755)
    return look / "install.sh", compiled


def install(script, root, **env):
    clean = {k: v for k, v in os.environ.items() if k != "COMPILED"}
    return subprocess.run(["bash", script, root], capture_output=True, text=True, timeout=60, env=clean | env)


def test_the_compiled_files_reach_the_image(tmp_path, small_look):
    script, compiled = small_look
    (tmp_path / "root").mkdir()
    done = install(script, tmp_path / "root", COMPILED=str(compiled))
    assert done.returncode == 0, done.stderr
    for file in (p for p in compiled.rglob("*") if p.is_file()):
        there = tmp_path / "root" / file.relative_to(compiled)
        assert there.read_text() == "a plugin" and there.stat().st_mode & 0o777 == 0o755


def test_an_image_without_a_compiled_file_is_not_built(tmp_path, small_look):
    """KDE's own style would show, and nobody would be told."""
    script, compiled = small_look
    (tmp_path / "root").mkdir()
    victim = next(p for p in compiled.rglob("*.so"))
    victim.unlink()
    done = install(script, tmp_path / "root", COMPILED=str(compiled))
    assert done.returncode and f"{victim.relative_to(compiled)}, from the compiled part " in done.stderr


@pytest.mark.skipif(Path("/compiled").exists(), reason="this is the image build itself")
def test_only_a_folder_may_be_without_the_compiled_parts(tmp_path, small_look):
    """The image build installs into "/" (image/build/build.sh, section 7). There an empty result of the first stage stops it."""
    script, compiled = small_look
    (tmp_path / "root").mkdir()
    done = install(script, tmp_path / "root")
    assert done.returncode == 0 and "the compiled parts are left out" in done.stdout, done.stderr
    (tmp_path / "empty").mkdir()
    for root, env in (("/", {}), ("/", {"COMPILED": str(tmp_path / "empty")}), (tmp_path / "root", {"COMPILED": str(tmp_path / "empty")})):
        done = install(script, root, **env)
        assert done.returncode and "the look's compiled parts are missing" in done.stderr
    assert re.search(r'^  DESTDIR=/ .*bash "\$inst" /$', (REPO / "image/build/build.sh").read_text(), re.M)


STAGE = r"if \[ -e /ctx/packaging/look/build/run\.sh \]; then bash /ctx/packaging/look/build/run\.sh /ctx/packaging/look/build/fetched /out; else mkdir /out; fi\n"


def test_the_containerfile_compiles_in_a_stage_of_its_own_without_a_network():
    text = (REPO / "image/Containerfile").read_text()
    code = re.sub(r"(?m)^#.*\n", "", text).replace("\\\n", " ")
    ctx, compiled, image = re.split(r"(?m)^FROM ", code)[1:]
    assert ctx.startswith("scratch AS ctx\n") and compiled.startswith("${BASE_IMAGE} AS compiled\n") and image.startswith("${BASE_IMAGE}\n")
    assert re.search(r"(?m)^ARG TGOS_CTX_DIGEST=unknown$", compiled) and re.search(r"RUN --mount=type=bind,from=ctx,source=/,target=/ctx,ro [^\n]*" + STAGE, compiled)
    assert " --mount=type=bind,from=compiled,source=/out,target=/compiled,ro " in image
    assert not re.search(r"--network|https?://(?!github\.com/mattgrass2001-bit/tgos)|\b(dnf|curl|wget)\b", code), "the build has no network anywhere"
    assert "COPY" not in compiled + image, "nothing of the stage gets into the image but what install.sh takes"


def test_nothing_in_the_step_itself_uses_the_network():
    for script in (BUILD / "run.sh", BUILD / "lib.sh", BUILD / "parts.sh", *BUILD.glob("*/build.sh"), *(part / "build.sh" for part in OTHERS)):
        assert not re.search(r"(?m)^[^#]*\b(dnf|curl|wget|git)\b", script.read_text()), script


PODMAN = """#!/usr/bin/env bash
case "$*" in
  *"{{len .RepoTags}}"*) echo 0 ;;
  *image.version*) echo 45.20261207 ;; *image.created*) echo 2026-12-07T04:43:55Z ;; *image.revision*) echo 0123 ;; *Created.Unix*) echo 1796618635 ;;
  build*) for last; do :; done; [ -d "$last/ctx" ] && cp "$last/Containerfile" "$KEPT/" && last=$last/ctx; cp -a "$last" "$KEPT/ctx"; echo "podman $*" >"$KEPT/command"; [ -z "$STOP" ] || exit 3 ;;
esac
"""


@pytest.fixture
def checkout(tmp_path, server):
    """A copy of the repository's build parts whose list names one small file, and a podman that keeps what it was given."""
    at, web, _ = server
    (web / "small-1.rpm").write_bytes(b"\xed\xab\xee\xdb\0small\r\n")
    repo = tmp_path / "repo"
    for part in ("lab", "image", "src/tgos", "data", "packaging"):
        shutil.copytree(REPO / part, repo / part, symlinks=True, ignore=shutil.ignore_patterns("__pycache__", "wallpapers", "fetched"))
    build = repo / "packaging/look/build"
    (build / "packages.txt").write_text(f"{SUM((web / 'small-1.rpm').read_bytes())}  {at}/small-1.rpm\n")
    for sources in build.glob("*/sources.txt"):
        sources.unlink()
    (tmp_path / "bin").mkdir()
    for name in ("podman", "skopeo"):
        (tmp_path / "bin" / name).write_text(PODMAN if name == "podman" else "#!/bin/sh\n")
        (tmp_path / "bin" / name).chmod(0o755)
    (tmp_path / "kept").mkdir()
    clean = {k: v for k, v in os.environ.items() if k.lower() not in ("http_proxy", "https_proxy", "all_proxy", "tgos_build_cache")}
    env = clean | {"PATH": f"{tmp_path}/bin:{os.environ['PATH']}", "KEPT": str(tmp_path / "kept"), "STOP": "", "LAB_ROOT": str(tmp_path / "lab")}

    def start(*command, **more):
        done = subprocess.run(["bash", *command], cwd=repo, env=env | more, capture_output=True, text=True, timeout=200)
        assert not (build / "fetched").exists(), "the repository stays as it is"
        return done
    return start, tmp_path, web


def test_the_lab_build_has_the_files_in_its_context(checkout):
    start, tmp_path, _ = checkout
    done = start("lab/image-build.sh", "--evidence", tmp_path / "ev", STOP="1")
    file = tmp_path / "kept/ctx/packaging/look/build/fetched/small-1.rpm"
    assert file.read_bytes() == b"\xed\xab\xee\xdb\0small\r\n" and file.stat().st_mode & 0o777 == 0o644 and file.stat().st_mtime == 1796618635, done.stderr
    assert re.search(rf"(?m)^{SUM(file.read_bytes())}  \./packaging/look/build/fetched/small-1\.rpm$", (tmp_path / "lab/build/ctx.sha256").read_text()), "part of the context's digest"
    assert "--network=none" in (tmp_path / "kept/command").read_text()


def test_the_lab_builds_nothing_when_a_file_cannot_be_fetched(checkout):
    start, tmp_path, web = checkout
    (web / "small-1.rpm").write_bytes(b"other")
    done = start("lab/image-build.sh", "--evidence", tmp_path / "ev", STOP="1")
    assert done.returncode and "small-1.rpm" in done.stderr and "nothing is built" in done.stderr and not (tmp_path / "kept/command").exists()


@pytest.mark.parametrize("words", [("build", "localhost/base", "localhost/here", "x@sha256:0"), ("localhost/parent", "localhost/here")])
def test_a_build_of_this_checkout_on_github_compiles_too(checkout, words):
    start, tmp_path, _ = checkout
    done = start("lab/github/this-checkout.sh", *words)
    assert done.returncode == 0, done.stderr
    assert (tmp_path / "kept/ctx/packaging/look/build/fetched/small-1.rpm").is_file() and "--network=none" in (tmp_path / "kept/command").read_text()
    if words[0] != "build":                          # that one uses image/Containerfile
        text = (tmp_path / "kept/Containerfile").read_text()
        assert text.count("FROM localhost/parent") == 2 and re.search(r"(?m)^FROM \S+ AS compiled\nRUN [^\n]*" + STAGE + "FROM ", text)
        assert " --mount=type=bind,from=compiled,source=/out,target=/compiled " in text.splitlines()[-1]
