"""Read the dashboard's inputs. Runs unprivileged (in the GUI process); it only reads files that the root helper
(or the attestation agent) wrote with world-readable permissions, plus the packaged game list and attestation config.

Nothing here measures the platform. The status always comes from the policy engine run as root.
"""
from __future__ import annotations

import functools
import os
import stat
import time
from pathlib import Path

from .. import attestconf
from .. import games as _games
from ..evidence import strict_json_loads
from .model import AttestationConfig, Inputs, finite_number

# The TRUSTED status location is fixed (review PROTO-3): the root helper (tgos-status.service) writes it, and only a
# root-owned file that nobody else can write, in a root-owned directory that nobody else can write, is labeled
# 'Root status helper'. TGOS_RUN_DIR is honored only behind the explicit testing flag (gather(env_run_dir=True),
# --testing-env-run-dir): everything read that way is shown as UNTRUSTED test data and privileged actions are off.
RUN_DIR = Path("/run/tgos")
STATUS_SNAPSHOT = RUN_DIR / "status.json"
ATTEST_RUN = RUN_DIR / "attest-last.json"
ACCOUNTS = RUN_DIR / "accounts.json"      # who has no password (tgos.status.accounts); only root and wheel can read it
TESTING_RUN_DIR_ENV = "TGOS_RUN_DIR"
ATTESTATION_LATEST = Path("/var/lib/tgos/attestation/latest.json")
ATTESTATION_CONF = Path("/etc/tgos/attestation.conf")
# The tgos CLI by an absolute path, never through PATH (KI-99): the image's, or one that packaging/dashboard/install.sh put
# under /usr/local. A program of that name first in the user's PATH (~/.local/bin) would receive the pkexec calls.
TGOS_BINARIES = ("/usr/bin/tgos", "/usr/local/bin/tgos")
# The game list is found and read by tgos.games, the one home of that rule (`tgos games` reads it the same way).
PACKAGE_DATA = _games.PACKAGE_DATA
GAMES_CANDIDATES = _games.GAMES_CANDIDATES
MAX_JSON = 16 * 1024 * 1024


def parse_json_object(raw: bytes) -> dict:
    """A JSON object read as `tgos status` and `tgos verify-result` read a result (KI-69): strict UTF-8, one value per key,
    finite numbers, no NaN or Infinity, no unpaired surrogate, nesting the parser can follow (evidence.strict_json_loads).
    Every refusal is a ValueError (UnicodeDecodeError and JSONDecodeError are ValueErrors too), so a caller that catches
    ValueError shows the file as unreadable and never shows a reading that another reader of the same bytes would not."""
    data = strict_json_loads(raw.decode("utf-8"))
    if not isinstance(data, dict):
        raise ValueError("does not contain a JSON object")
    return data


def read_json(path: Path) -> tuple[dict | None, str]:
    try:
        st = path.stat()
        if st.st_size > MAX_JSON:
            return None, f"{path} is too large ({st.st_size} bytes)"
        with open(path, "rb") as f:
            raw = f.read(MAX_JSON + 1)
    except FileNotFoundError:
        return None, ""
    except PermissionError:
        return None, f"{path} is not readable by this user"
    except OSError as exc:
        return None, f"{path}: {exc}"
    if len(raw) > MAX_JSON:
        return None, f"{path} is too large (more than {MAX_JSON} bytes)"
    try:
        return parse_json_object(raw), ""
    except ValueError as exc:
        return None, f"{path} is unreadable: {exc}"


def _not_root_only(st: os.stat_result) -> str | None:
    """Why a file or directory is not under root's sole control, or None."""
    if st.st_uid != 0:
        return f"owned by uid {st.st_uid}, not root"
    if st.st_mode & 0o022:
        return f"writable by group or others (mode {stat.S_IMODE(st.st_mode):04o})"
    return None


def read_root_json(path: Path) -> tuple[dict | None, str, str]:
    """Read a JSON object that only root can have written (review PROTO-3). Returns (data, error, refusal): refusal is
    non-empty - and data None - when the file or its directory is not root-owned, is writable by group/others, or the
    file is not a regular file (a symlink is not followed). A missing file is (None, "", "")."""
    directory = path.parent
    try:
        dst = os.lstat(directory)
    except FileNotFoundError:
        return None, "", ""
    except OSError as exc:
        return None, f"{directory}: {exc}", ""
    why = "not a directory" if not stat.S_ISDIR(dst.st_mode) else _not_root_only(dst)
    if why:
        return None, "", f"{directory} is {why}"
    try:
        fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK | getattr(os, "O_CLOEXEC", 0))
    except FileNotFoundError:
        return None, "", ""
    except PermissionError:
        return None, f"{path} is not readable by this user", ""
    except OSError as exc:            # ELOOP: a symbolic link
        return None, "", f"{path} cannot be opened safely ({exc.strerror or exc})"
    with os.fdopen(fd, "rb") as f:
        st = os.fstat(f.fileno())
        why = "not a regular file" if not stat.S_ISREG(st.st_mode) else _not_root_only(st)
        if why:
            return None, "", f"{path} is {why}"
        if st.st_size > MAX_JSON:
            return None, f"{path} is too large ({st.st_size} bytes)", ""
        raw = f.read(MAX_JSON + 1)
    if len(raw) > MAX_JSON:
        return None, f"{path} is too large (more than {MAX_JSON} bytes)", ""
    try:
        return parse_json_object(raw), "", ""
    except ValueError as exc:
        return None, f"{path} is unreadable: {exc}", ""


def _config(c: attestconf.AttestationConf) -> AttestationConfig:
    return AttestationConfig(path=c.path, present=c.present, verifier_url=c.verifier_url,
                             verifier_public_key=c.verifier_public_key, allow_insecure_http=c.allow_insecure_http,
                             problems=list(c.problems))


def parse_attestation_conf(text: str, path: str = str(ATTESTATION_CONF)) -> AttestationConfig:
    """/etc/tgos/attestation.conf as the agent, `tgos status` and tgos-attest.service read it: `tgos.attestconf.parse` is the one
    parser (KI-105), so the dashboard pins the key the service pinned. Unknown keys and unclear switch values are problems here too."""
    return _config(attestconf.parse(text, path))


def load_attestation_conf(path: Path = ATTESTATION_CONF) -> AttestationConfig:
    """A missing file is `present=False`; one that cannot be read gives no key, no URL and the reason (fail safe), as attestconf.load."""
    return _config(attestconf.load(path))


def find_games_file(explicit: str | None = None) -> Path | None:
    return _games.find_game_list(explicit)


def load_games(explicit: str | None = None) -> tuple[dict | None, str, str]:
    """The game list, which is part of the image: an open window reads it again only when the file is another one."""
    path = _games.find_game_list(explicit)
    try:
        st = os.stat(path) if path else None
    except OSError:
        st = None
    found = _load_games(explicit, str(path), st and (st.st_dev, st.st_ino, st.st_mtime_ns, st.st_size))
    if found[0] is None:                           # a disk that failed once is asked again the next time
        _load_games.cache_clear()
    return found


@functools.lru_cache(maxsize=1)
def _load_games(explicit: str | None, _path: str, _file: tuple | None) -> tuple[dict | None, str, str]:
    return _games.load_game_list(explicit)


def local_boot_id() -> str | None:
    try:
        return Path("/proc/sys/kernel/random/boot_id").read_text().strip() or None
    except OSError:
        return None


def slept() -> float:
    """How many seconds this PC has slept since its start: one clock goes on meanwhile, the other stands still."""
    return time.clock_gettime(time.CLOCK_BOOTTIME) - time.clock_gettime(time.CLOCK_MONOTONIC)


def measured_from_now() -> dict:
    """For the `meta` of a check that begins now. What it says is never newer than this time, and nothing from before a sleep is of now."""
    return {"generated_at": int(time.time()), "slept": slept()}


def tgos_command() -> str:
    return next((p for p in TGOS_BINARIES if os.path.isfile(p) and os.access(p, os.X_OK)), TGOS_BINARIES[0])


def root_files() -> tuple:
    """What the files of root that the dashboard shows look like from outside: an open window compares it to see that one was replaced."""
    seen = []
    for p in (STATUS_SNAPSHOT, ATTESTATION_LATEST, ATTEST_RUN, ATTESTATION_CONF):
        try:
            st = os.stat(p)
        except OSError:
            seen.append(None)
        else:
            seen.append((st.st_ino, st.st_mtime_ns, st.st_size))
    return tuple(seen)


def pick_attestation(status: dict | None, latest: dict | None) -> tuple[dict | None, str]:
    """The snapshot embeds the attestation the root helper read; the agent's latest.json may be newer (e.g. right after
    `pkexec tgos attest`). Use whichever was issued later. Signatures are verified later, in the model."""
    def issued(d):          # a finite number, as result_lifetime reads it; anything else is older than every result
        result = d.get("result")
        v = finite_number(result.get("issued_at")) if isinstance(result, dict) else None
        return -1.0 if v is None else v
    emb = status.get("last_attestation") if isinstance(status, dict) else None
    emb = emb if isinstance(emb, dict) else None
    if emb is None and latest is None:
        return None, ""
    if latest is not None and (emb is None or issued(latest) > issued(emb)):
        return latest, str(ATTESTATION_LATEST)
    return emb, "embedded in the status snapshot"


def gather(status_file: str | None = None, games_file: str | None = None, attestation_file: str | None = None,
           attestation_conf: str | None = None, status_override: dict | None = None,
           status_override_source: str = "pkexec", env_run_dir: bool = False, library_home: str | None = None,
           read_library: bool = True) -> Inputs:
    """Collect every input. status_override is used for data obtained directly from `pkexec tgos status --json`.
    env_run_dir (--testing-env-run-dir): read status.json / attest-last.json from $TGOS_RUN_DIR, shown as UNTRUSTED test
    data (source 'testing'); without it TGOS_RUN_DIR is ignored and only the root helper's /run/tgos is read.
    library_home: whose game libraries the Games page shows (default: the user who runs the dashboard; never root's).
    attestation_file, attestation_conf (--attestation-file, --attestation-conf): files the user chose, so the result is shown
    as UNTRUSTED test data and never used, and the privileged actions that depend on it are off (KI-98), as for status_file."""
    from .actions import ATTEST_UNIT, STATUS_UNIT, mode_helper, unit_startable
    inp = Inputs(tgos_command=tgos_command(), local_boot_id=local_boot_id(), slept=slept(), mode_helper=mode_helper(),
                 status_unit=unit_startable(STATUS_UNIT), attest_unit=unit_startable(ATTEST_UNIT))
    inp.attestation_untrusted = " and ".join(opt for opt, given in (("--attestation-file", attestation_file),
                                                                    ("--attestation-conf", attestation_conf)) if given)
    env_dir = os.environ.get(TESTING_RUN_DIR_ENV) or ""
    testing_dir = Path(env_dir) if (env_run_dir and env_dir) else None
    if env_dir and testing_dir is None:
        inp.source_notes.append(f"{TESTING_RUN_DIR_ENV} is set but ignored: the dashboard reads the root status helper's "
                                f"{RUN_DIR} only (for development: --testing-env-run-dir, shown as untrusted).")
    if status_override is not None:
        inp.status, inp.status_source, inp.status_path = status_override, status_override_source, ""
    elif status_file:
        p = Path(status_file)
        inp.status, err = read_json(p)
        inp.status_source, inp.status_path = "file", str(p)
        inp.status_error = err or ("" if inp.status is not None else f"{p} not found")
    elif testing_dir is not None:
        p = testing_dir / STATUS_SNAPSHOT.name
        inp.status, err = read_json(p)
        inp.status_source, inp.status_path = "testing", str(p)
        inp.status_error = err or ("" if inp.status is not None else f"{p} not found")
    else:
        inp.status, err, refusal = read_root_json(STATUS_SNAPSHOT)
        inp.status_path = str(STATUS_SNAPSHOT)
        inp.status_source = "helper" if inp.status is not None else "none"
        inp.status_error = err
        if refusal:
            inp.status_refused = (f"Refused the status snapshot: {refusal}. Only a snapshot written by root "
                                  "(tgos-status.service) is shown; use Refresh to measure this machine again.")
    if inp.status_source in ("helper", "pkexec"):
        inp.without_password = (read_root_json(ACCOUNTS)[0] or {}).get("without_password")
    if attestation_file:
        latest, err = read_json(Path(attestation_file))
        inp.attestation, inp.attestation_path, inp.attestation_error = latest, attestation_file, err
    else:
        latest, err = (None, "") if status_file else read_json(ATTESTATION_LATEST)
        inp.attestation, inp.attestation_path = pick_attestation(inp.status, latest)
        inp.attestation_error = err if inp.attestation is None else ""
        if err and inp.attestation is not None:    # KI-69: never replaced without a word
            inp.source_notes.append(f"The last attestation result is not shown: {err}. The older result embedded in "
                                    "the status snapshot is shown instead.")
    run_err = run_refusal = ""
    if testing_dir is not None and not status_file:
        inp.attest_run, run_err = read_json(testing_dir / ATTEST_RUN.name)
    elif not status_file:
        inp.attest_run, run_err, run_refusal = read_root_json(ATTEST_RUN)
    if run_err or run_refusal:
        inp.source_notes.append(f"The record of the last attestation run is not shown: {run_err or run_refusal}.")
    inp.config = load_attestation_conf(Path(attestation_conf) if attestation_conf else ATTESTATION_CONF)
    inp.games, inp.games_path, inp.games_error = load_games(games_file)
    # KI-106 (RD-4): only the image's list (the packaged candidates) is the image's. A list named by --games or by
    # $TGOS_GAMES_FILE (which ~/.config/environment.d can set for every program) decides which checks a game needs, so it is marked.
    inp.games_untrusted = "--games" if games_file else ("$TGOS_GAMES_FILE" if os.environ.get("TGOS_GAMES_FILE") else "")
    if read_library and (library_home or os.geteuid() != 0):
        inp.library, note = read_library_in_time(library_home)
        if note:
            inp.source_notes.append(note)
    return inp


LIBRARY_SECONDS = 3.0          # what a person at the page Games waits for a first word


def library_note(lib, late: bool, error: str, seconds: float, longer: bool = True) -> str:
    """What the page Games says about a reading that tgos.games.read_in_time ended. LONGER: the command would wait longer than it did."""
    command = " The command ujust tgos-games waits longer." if longer else ""
    if late and lib:
        return f"Only Steam's games are shown: reading the lists of the other launchers took longer than {seconds:g} s (a disk that sleeps or is gone?).{command}"
    if late:
        return f"Your game libraries weren't read: reading them took longer than {seconds:g} s (a disk that sleeps or is gone?)."
    if error:
        return (f"Only Steam's games are shown: the lists of the other launchers couldn't be read: {error}") if lib else f"Your game libraries couldn't be read: {error}"
    if lib and lib.slow:
        return f"Some of your games aren't shown: reading {_games.in_quotes(lib.slow)} took longer than the page waits (a disk that sleeps or is gone?).{command}"
    return ""


def from_before(note: str) -> str:
    """The same when a reading found fewer games than there were, and these stay on the page."""
    return "The games from before are shown: " + (f"reading them again failed. {note}" if note and "took longer" not in note else
                                                  "reading them again took longer than the page waits (a disk that sleeps or is gone?).")


def read_library_in_time(library_home: str | None = None, seconds: float = LIBRARY_SECONDS):
    """(tgos.games.Library | None, note), after `seconds` at most. A library on a disk that sleeps, an automount whose disk is gone or a dead network share can block a read
    for minutes: a library folder of Steam's that was not read after five sixths of `seconds` is named, and after `seconds` there are Steam's games alone, or none
    (tgos.games.read_in_time). The dashboard's window doesn't wait for this (LibraryRead)."""
    lib, late, error = _games.read_in_time(Path(library_home) if library_home else Path.home(), seconds, seconds * 5 / 6)
    return lib, library_note(lib, late, error, seconds)


class LibraryRead:
    """One reading of the player's game libraries beside the window, which must not wait for it, in a thread that ends by itself. What is known just before LIBRARY_SECONDS is
    shown then; a disk that only slept gets the time that `tgos games` gives it, and then the rest comes. `ended` is called in that thread each time there is something new."""
    LOOKS = ((LIBRARY_SECONDS - 0.5, LIBRARY_SECONDS - 1, None), (_games.CLI_SECONDS * 2 + 5, _games.CLI_SECONDS, _games.CLI_SECONDS))          # in all, for Steam's folders, for the other launchers

    def __init__(self, library_home: str | None = None, ended=None):
        import threading
        self.home, self.ended, self.known, self.done = Path(library_home) if library_home else Path.home(), ended or (lambda: None), None, False
        self.whole = False               # nothing of what is known took too long or failed
        self.thread = threading.Thread(target=self._work, name="tgos-games-library", daemon=True)
        self.thread.start()

    def _work(self):
        try:
            for look in self.LOOKS:
                lib, late, error = _games.read_in_time(self.home, *look)
                self.known = lib, library_note(lib, late, error, look[0], longer=look != self.LOOKS[-1])
                self.whole = not (late or error or lib and (lib.slow or lib.others_late))
                self.done = self.whole or bool(error)
                if not self.done:
                    self.ended()
                if self.done or not _games.nothing_left(_games.CLI_SECONDS):       # the disk still doesn't answer: a second look would wait for it as well
                    break
        finally:
            self.done = True
            self.ended()

    def running(self) -> bool:
        return not self.done and self.thread.is_alive()

    def answer(self, seconds: float):
        """(tgos.games.Library | None, note): what is known now."""
        return self.known or (None, library_note(None, self.running(), "" if self.running() else "the reading ended without a result", seconds))
