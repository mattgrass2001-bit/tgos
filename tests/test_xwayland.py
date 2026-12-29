"""The repaired Xwayland (packaging/xwayland, D-585): which versions count as repaired, when the base's is exchanged and when it stays, and that the finished image can't have a flawed one (KI-735)."""
import hashlib
import os
import re
import shutil
import struct
import subprocess
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parent.parent
HERE = REPO / "packaging/xwayland"
OURS, = HERE.glob("*.rpm")
NAME, VERSION, RELEASE = re.fullmatch(r"(.+)-([^-]+)-([^-]+)\.x86_64\.rpm", OURS.name).groups()
FLAWED = "26.0.99.903"


def rpm_header(data: bytes, at: int) -> tuple[dict, int]:
    """The entries of a header of an rpm file, and where it ends."""
    entries, size = struct.unpack(">II", data[at + 8:at + 16])
    store, found = at + 16 + 16 * entries, {}
    for n in range(entries):
        tag, kind, offset, count = struct.unpack(">IIII", data[at + 16 + 16 * n:at + 32 + 16 * n])
        start = store + offset
        found[tag] = data[start:data.index(b"\0", start)].decode() if kind == 6 else data[start:start + count] if kind == 7 else None
    return found, store + size


# --- the versions
@pytest.mark.parametrize("version, good", [
    ("24.1.15", True), ("24.1.16", True), ("24.2.0", True), ("26.0.99.904", True), ("26.1.0", True), ("26.1.10", True), ("27.0", True), ("30.1.2", True), ("24.1.15^20261201git1234567", True),
    ("24.1.14", False), ("24.1.9", False), ("24.1.2", False), ("24.1.15~rc1", False), ("23.2.7", False), ("21.1.26", False), ("26.0.99.903", False), ("26.0.99.901", False), ("25.0.0", False),
    ("26.0.99", False), ("", False), ("unknown", False), ("(none)", False), ("24.1.15 && true", False), ("$(id)", False)])
def test_what_counts_as_repaired(version, good):
    """The new series got the repairs only with its fourth test version, so a number above 24.1.15 is not enough: that is how the flawed one came into the base."""
    run = subprocess.run(["bash", "-c", f'. "{HERE}/repaired.sh"; repaired "$1"', "_", version], capture_output=True, text=True)
    assert (run.returncode == 0, run.stderr) == (good, "")


# --- the package
def test_the_package_is_the_one_that_its_name_says_and_has_a_signature_of_terras_key():
    data = OURS.read_bytes()
    assert data[:4] == b"\xed\xab\xee\xdb"
    signature, end = rpm_header(data, 96)
    main_start = (end + 7) // 8 * 8
    main, body = rpm_header(data, main_start)
    assert (main[1000], main[1001], main[1002], main[1022]) == (NAME, VERSION, RELEASE, "x86_64")
    assert signature[273] == hashlib.sha256(data[main_start:body]).hexdigest(), "the header is not the one that was signed"
    key = (HERE / "RPM-GPG-KEY-terra45-extras").read_bytes()
    assert hashlib.sha256(key).hexdigest() == "8302166f0f47c8164c28fbca3be297202d7784f0e65df1e69d1c483da0686529", "the file of the base, /etc/pki/rpm-gpg/RPM-GPG-KEY-terra45-extras"
    assert "b63f296c2c82faa5fc5bd3533545c10583d149ee" in (HERE / "README.md").read_text().replace(" ", "").lower()


def test_the_package_here_is_repaired():
    assert subprocess.run(["bash", "-c", f'. "{HERE}/repaired.sh"; repaired "$1"', "_", VERSION]).returncode == 0


# --- the exchange, with stand-ins for rpm
RPM = r"""#!/bin/bash
# rpm on a PC whose Xwayland is the line in $STATE: NAME VERSION RELEASE
echo "rpm $* SOURCE_DATE_EPOCH=${SOURCE_DATE_EPOCH:-}" >>"$STATE.asked"
case "$*" in
  -qp*BUILDTIME*) printf 1795397700 ;;
  -qp*) echo "$PACKAGE" ;;
  -qf*) [[ -s $STATE ]] || { echo "file /usr/bin/Xwayland is not owned by any package"; exit 1; }; cat "$STATE" ;;
  "--upgrade --oldpackage "*.rpm) [[ -z ${UPGRADE_FAILS:-} ]] || { echo "error: Failed dependencies" >&2; exit 1; }; echo "$PACKAGE" >"$STATE" ;;
  "-q --qf [%{FILEDIGESTS} "*) printf '%064d /usr/share/man/man1/Xwayland.1.gz\n' 0; [[ -z $DIGEST ]] || echo "$DIGEST $FILE" ;;
  *) echo "rpm: $*" >&2; exit 99 ;;
esac
"""
RPMKEYS = r"""#!/bin/bash
echo "rpmkeys $*" >>"$STATE.asked"
case "$*" in
  "--dbpath "*" --import "*/xwayland/RPM-GPG-KEY-terra45-extras) ;;
  "--dbpath "*" --checksig "*.rpm) echo "${*: -1}: ${SIGNATURE:-digests signatures OK}"; [[ -z ${SIGNATURE:-} ]] ;;
  *) exit 99 ;;
esac
"""


class Image:
    """An image in the making, whose base has this Xwayland."""

    def __init__(self, folder: Path, base: str):
        self.folder, self.state, self.lock, self.file = folder, folder / "state", folder / "versionlock.toml", folder / "Xwayland"
        self.part = folder / "xwayland"
        shutil.copytree(HERE, self.part)
        (folder / "bin").mkdir()
        self.program("rpm", RPM)
        self.program("rpmkeys", RPMKEYS)
        self.state.write_text(base and base + "\n")
        self.lock.write_text('version = "1.0"\n' + "".join(f'\n[[packages]]\nname = "{name}"\ncomment = "x"\n\n[[packages.conditions]]\nkey = "evr"\ncomparator = "="\nvalue = "{evr}"\n'
                                                         for name, evr in (("mesa-libGL", "26.3.2-1.fc45"), (NAME, f"{FLAWED}-1.fc45"), ("terra-bluez", "5.87-2.fc45"))))
        self.file.write_text("#!/bin/sh\n" + f"echo 'The X.Org Foundation Xwayland Version {VERSION} (12401015)' >&2\n")
        self.file.chmod(0o755)
        for name in "packages.sh", "install.sh":
            script = self.part / name
            text = script.read_text()
            assert "/usr/bin/Xwayland" in text
            script.write_text(text.replace("/etc/dnf/versionlock.toml", str(self.lock)).replace("file=/usr/bin/Xwayland", f"file={self.file}"))
        self.more = {}

    def program(self, name: str, text: str) -> None:
        (self.folder / "bin" / name).write_text(text)
        (self.folder / "bin" / name).chmod(0o755)

    def run(self, name: str) -> subprocess.CompletedProcess:
        digest = hashlib.sha256(self.file.read_bytes()).hexdigest() if self.file.exists() else ""
        return subprocess.run(["bash", self.part / name, "/"], capture_output=True, text=True,
                              env={**os.environ, "PATH": f"{self.folder}/bin:{os.environ['PATH']}", "STATE": str(self.state), "PACKAGE": f"{NAME} {VERSION} {RELEASE}", "DIGEST": digest, "FILE": str(self.file), **self.more})

    def asked(self) -> str:
        return (self.folder / "state.asked").read_text()


def test_a_flawed_one_is_exchanged_and_dnf_is_held_to_the_repaired_one(tmp_path):
    image = Image(tmp_path, f"{NAME} {FLAWED} 1.fc45")
    before = image.lock.read_text()
    run = image.run("packages.sh")
    assert run.returncode == 0, run.stderr
    assert f"{VERSION}-{RELEASE} in the place of the base's {FLAWED}-1.fc45" in run.stdout
    assert image.state.read_text().split() == [NAME, VERSION, RELEASE]
    assert image.lock.read_text() == before.replace(f"{FLAWED}-1.fc45", f"{VERSION}-{RELEASE}") != before
    assert re.search(r"--upgrade .* SOURCE_DATE_EPOCH=1795397700", image.asked()), "the time in rpm's list is the package's, so two builds are the same"
    assert "--nodeps" not in image.asked() and "--force" not in image.asked()
    again = image.run("packages.sh")
    assert again.returncode == 0 and "is there already" in again.stdout and image.asked().count("--upgrade") == 1


@pytest.mark.parametrize("base", [f"{NAME} 26.1.0 1.fc45", f"{NAME} 26.0.99.904 2.fc45", f"{NAME} 24.1.16 1.fc45", "xorg-x11-server-Xwayland 24.1.15 1.fc45"])
def test_a_base_with_a_repaired_one_keeps_it(tmp_path, base):
    image = Image(tmp_path, base)
    lock = image.lock.read_text()
    run = image.run("packages.sh")
    assert run.returncode == 0 and "NOTE the base has a repaired Xwayland itself" in run.stdout and "this folder can go" in run.stdout
    assert image.state.read_text().strip() == base and image.lock.read_text() == lock and "--upgrade" not in image.asked()


@pytest.mark.parametrize("base, exchanged", [("26.1.0 1.fc45", True), ("24.1.15 1.fc45", True), ("26.1.3 1.fc45", False), ("26.1.2 2.fc45", False), ("26.0.99.903 1.fc45", True)])
def test_a_test_image_gets_the_newer_one_of_the_branch(tmp_path, base, exchanged):
    """lab/github/this-checkout.sh lays the branch over a developer build, which has an earlier package of this folder. Without KEEP_NEWER such a base keeps its own."""
    for keep in "1", "":
        (folder := tmp_path / f"keep{keep}").mkdir()
        image = Image(folder, f"{NAME} {base}")
        image.more = {"PACKAGE": f"{NAME} 26.1.2 1.fc45", "KEEP_NEWER": keep}
        run = image.run("packages.sh")
        assert run.returncode == 0, run.stderr
        assert (image.state.read_text().split()[1] == "26.1.2" and "--upgrade" in image.asked()) == (exchanged and (bool(keep) or "903" in base))


def test_a_repaired_base_needs_no_repaired_package_here(tmp_path):
    """After the next advisory the numbers in repaired.sh rise. A base that has the new repairs goes on, whatever still lies in this folder."""
    image = Image(tmp_path, f"{NAME} 26.1.0 1.fc45")
    image.more["PACKAGE"] = f"{NAME} 24.1.14 1.fc45"
    run = image.run("packages.sh")
    assert run.returncode == 0 and "NOTE the base has a repaired Xwayland itself" in run.stdout and "--upgrade" not in image.asked()


def test_a_lock_that_is_written_in_another_way_stops_the_build_and_a_base_without_one_does_not(tmp_path):
    """dnf held to the flawed version would bring it back into an image that somebody builds on TGOS."""
    for n, other in enumerate((lambda text: text.replace(f'"{NAME}"', f"'{NAME}'"), lambda text: text.replace(f'name = "{NAME}"', f'name="{NAME}"'))):
        (folder := tmp_path / str(n)).mkdir()
        image = Image(folder, f"{NAME} {FLAWED} 1.fc45")
        assert (changed := other(image.lock.read_text())) != image.lock.read_text()
        image.lock.write_text(changed)
        run = image.run("packages.sh")
        assert run.returncode == 1 and f"still holds dnf to {FLAWED}-1.fc45" in run.stderr
    (folder := tmp_path / "none").mkdir()
    image = Image(folder, f"{NAME} {FLAWED} 1.fc45")
    image.lock.unlink()
    assert image.run("packages.sh").returncode == 0 and not image.lock.exists()


def test_an_exchange_that_rpm_refuses_stops_the_build(tmp_path):
    image = Image(tmp_path, f"{NAME} {FLAWED} 1.fc45")
    image.more["UPGRADE_FAILS"], lock = "1", image.lock.read_text()
    run = image.run("packages.sh")
    assert run.returncode == 1 and "Failed dependencies" in run.stderr and "in the place of" not in run.stdout and image.lock.read_text() == lock


def test_the_build_stops_when_there_is_nothing_that_it_could_exchange(tmp_path):
    for n, (base, words) in enumerate({"": "the base has no package with Xwayland in the place where KWin looks for it: file /usr/bin/Xwayland is not owned by any package", "xorg-x11-server-Xwayland 24.1.13 2.fc45": "from another package now"}.items()):
        (folder := tmp_path / str(n)).mkdir()
        run = Image(folder, base).run("packages.sh")
        assert run.returncode == 1 and words in run.stderr


@pytest.mark.parametrize("signature", ["digests SIGNATURES NOT OK", "digests OK"])
def test_a_package_without_terras_signature_is_not_installed(tmp_path, signature):
    image = Image(tmp_path, f"{NAME} {FLAWED} 1.fc45")
    image.more["SIGNATURE"] = signature
    run = image.run("packages.sh")
    assert run.returncode == 1 and "not signed with Terra's key" in run.stderr and "--upgrade" not in image.asked()


def test_a_second_package_or_a_flawed_one_in_the_folder_stops_the_build(tmp_path):
    image = Image(tmp_path, f"{NAME} {FLAWED} 1.fc45")
    image.more["PACKAGE"] = f"{NAME} 24.1.14 1.fc45"
    run = image.run("packages.sh")
    assert run.returncode == 1 and "has known flaws itself" in run.stderr and "--upgrade" not in image.asked()
    (image.part / "another.rpm").write_text("")
    run = image.run("packages.sh")
    assert run.returncode == 1 and "one package belongs here" in run.stderr
    for file in image.part.glob("*.rpm"):
        file.unlink()
    assert image.run("packages.sh").returncode == 1


# --- the check of the finished image
def test_the_finished_image_is_looked_at(tmp_path):
    image = Image(tmp_path, f"{NAME} {VERSION} {RELEASE}")
    run = image.run("install.sh")
    assert run.returncode == 0, run.stderr
    assert run.stdout.startswith(f"xwayland-check: {NAME} {VERSION}-{RELEASE}, which says: The X.Org Foundation Xwayland Version")
    log = re.search(r"(?m)^CHECKS='(.*)'$", (REPO / "lab/image-build.sh").read_text())[1]
    assert re.search(log, run.stdout), "the line stands in the record of each build"


def test_the_finished_image_with_a_flawed_one_is_refused(tmp_path):
    for n, (state, words) in enumerate({f"{NAME} {FLAWED} 1.fc45": "has known flaws", "xorg-x11-server-Xwayland 24.1.14 1.fc45": "has known flaws", "": "is missing, or from no package: file /usr/bin/Xwayland is not owned"}.items()):
        (folder := tmp_path / str(n)).mkdir()
        run = Image(folder, state).run("install.sh")
        assert run.returncode == 1 and words in run.stderr


def test_a_file_that_is_not_the_packages_and_one_that_does_not_start_are_refused(tmp_path):
    image = Image(tmp_path, f"{NAME} {VERSION} {RELEASE}")
    for digest in "0" * 64, "":                                 # another file, and one that the package's list doesn't name
        image.more["DIGEST"] = digest
        run = image.run("install.sh")
        assert run.returncode == 1 and "is not the file of its package" in run.stderr
    image.file.write_text("#!/bin/sh\necho 'error while loading shared libraries: libei.so.1' >&2; exit 127\n")
    image.more.clear()
    run = image.run("install.sh")
    assert run.returncode == 1 and "does not start: error while loading shared libraries: libei.so.1" in run.stderr


# --- its place in the build
def test_the_build_exchanges_it_before_the_list_of_packages_is_closed_and_looks_at_the_end():
    order = "for part in xwayland/packages.sh apps/packages.sh rpm-list.sh; do"
    recipe = (REPO / "image/Containerfile").read_text()
    layer = next(x for x in recipe.split("\nRUN ") if order in x)
    assert "--network" not in layer and recipe.index(order) < recipe.index("bash /ctx/image/build/build.sh")
    parts = subprocess.run(["bash", REPO / "lab/github/this-checkout.sh", "parts", REPO], capture_output=True, text=True, check=True).stdout
    assert [x for x in parts.splitlines() if x.startswith("KEEP_NEWER=1 ")] == [f"KEEP_NEWER=1 bash /ctx/packaging/{x}" for x in ("xwayland/packages.sh", "apps/packages.sh", "rpm-list.sh")]
    assert parts.index("packaging/rpm-list.sh") < parts.index("\n# --- 2. "), "before the parts of build.sh"
    for part in "xwayland/packages.sh", "xwayland/install.sh", "apps/packages.sh", "rpm-list.sh":
        assert (REPO / "packaging" / part).stat().st_mode & 0o111 and (REPO / "packaging" / part).read_text().startswith("#!/usr/bin/env bash\n")
    assert 'for inst in "$CTX"/packaging/*/install.sh; do' in (REPO / "image/build/build.sh").read_text(), "which runs xwayland/install.sh in every build"


def test_the_layer_ends_with_the_first_failure(tmp_path):
    """The loop is the layer's only command: a part that fails in the middle must not be covered by the ones after it."""
    recipe = (REPO / "image/Containerfile").read_text()
    loop = next(line for line in recipe.splitlines() if line.strip().startswith("for part in xwayland/")).strip().replace("/ctx/", f"{tmp_path}/")
    for name in "xwayland/packages.sh", "apps/packages.sh", "rpm-list.sh":
        (file := tmp_path / "packaging" / name).parent.mkdir(parents=True, exist_ok=True)
        file.write_text(f"echo {name} >>{tmp_path}/ran\n")
    done = lambda: (subprocess.run(["sh", "-c", loop]).returncode, (tmp_path / "ran").read_text().split())
    assert done() == (0, ["xwayland/packages.sh", "apps/packages.sh", "rpm-list.sh"])
    (tmp_path / "ran").unlink()
    (tmp_path / "packaging/xwayland/packages.sh").write_text(f"echo first >>{tmp_path}/ran; exit 3")
    assert done() == (1, ["first"])


def test_rpms_list_is_one_file_for_rpm_ostree_too(tmp_path):
    """rpm writes into the first of the two; in an image's layers the link between them breaks with that."""
    (tmp_path / "bin").mkdir()
    (tmp_path / "bin/rpm").write_text("#!/bin/sh\necho rpm\n")
    (tmp_path / "bin/rpm").chmod(0o755)
    rpm, ostree = tmp_path / "rpm", tmp_path / "ostree"
    rpm.mkdir()
    ostree.mkdir()
    script = (REPO / "packaging/rpm-list.sh").read_text().replace("/usr/share/rpm/", f"{rpm}/").replace("/usr/lib/sysimage/rpm-ostree-base-db/", f"{ostree}/")
    (rpm / "rpmdb.sqlite").write_text("new")
    (ostree / "rpmdb.sqlite").write_text("old")
    (rpm / "rpmdb.sqlite-shm").write_bytes(bytes(64))
    run = lambda: subprocess.run(["bash", "-c", script], env={**os.environ, "PATH": f"{tmp_path}/bin:{os.environ['PATH']}"}, capture_output=True, text=True)
    assert run().returncode == 0 and (ostree / "rpmdb.sqlite").samefile(rpm / "rpmdb.sqlite") and (ostree / "rpmdb.sqlite-shm").samefile(rpm / "rpmdb.sqlite-shm")
    assert run().returncode == 0, "a second time, when both are one file already"
    (rpm / "rpmdb.sqlite-shm").write_bytes(bytes(32) + b"\x01\x02\x03\x04" + bytes(28))
    assert run().returncode == 1
