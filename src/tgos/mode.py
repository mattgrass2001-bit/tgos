"""Boot-mode selection: Protected Gaming Mode (the default boot) vs General (developer) mode (decision D-003).

  tgos mode status [--json]             current mode (from the running kernel command line) and next-boot selection
  tgos mode general [--reboot]          boot General mode ONCE (next boot only), via GRUB's next_entry
  tgos mode protected [--reboot]        cancel a pending one-shot selection: next boot = default = protected

Protected mode needs no menu entry of its own: it is the default ostree/BLS entry, whose options carry the
protected parameters from /usr/lib/bootc/kargs.d. General mode is the default deployment's TGOS-managed entry
tgos-general-0 in /boot/grub2/custom.cfg (see tgos.bootentries: the n of tgos-general-<n> is the deployment index,
and only TGOS deployments have an entry). The selection is one-shot by design (grub2-reboot semantics): after any
General boot the machine returns to Protected Gaming Mode by default, unless its security chip gives no answer
(`after_check`, D-460). If the default deployment is not a TGOS
deployment (e.g. after `bootc switch` to stock Bazzite), there is no General entry at all (tgos.bootentries writes
none then) and `tgos mode general` refuses.

The GRUB environment block is edited exactly like `grub2-editenv - set next_entry=...` (= grub2-reboot), with an
atomic write. Switching requires root; desktop users go through polkit:
    pkexec /usr/libexec/tgos/tgos-mode general --reboot       (action org.tgos.mode.switch)
"""
from __future__ import annotations

import argparse
import contextlib
import json
import os
import re
import subprocess
import sys
from pathlib import Path

from . import bootentries as be
from . import others

GRUBENV_REL = Path("grub2/grubenv")
SIGNATURE = b"# GRUB Environment Block\n"
ENVBLK_SIZE = 1024
# Words of cli_main by which the dashboard (actions.interpret_mode) knows what happened:
REFUSED = "The PC can't restart right now"            # logind keeps the PC on, for example while fwupd writes firmware
STAYS = "stays selected for the next start"           # ... and General mode could not be taken back, or was chosen before already
LOST = "TGOS's normal start has lost its protection settings"
OTHER = "which isn't TGOS"                            # another system starts next
TPM2_TABLE = Path("/sys/firmware/acpi/tables/TPM2")   # the firmware names a TPM 2.0
TPM_DEVICES = Path("/sys/class/tpmrm")                # ... and here Linux lists the one that it can use (systemd looks here too)
NO_ANSWER = "The BIOS says this PC has a security chip (TPM), but it isn't answering"      # the BIOS's word: whether there is a chip, nobody here knows
COMES_BACK = "If the security chip (TPM) still isn't answering, the PC says so and goes back by itself: to General mode, or to the version before an update."
MEASURED = "tgos_start_measured"                      # in GRUB's environment: the versions (version_of) whose Protected Gaming Mode starts the chip has recorded, up to KEPT, with commas; after one that it did not, a word of tgos-cannot-measure
KEPT = 3
NOT_ONE = ("refused", "silent", "failed")             # ... these: the chip was there; it gave no answer; the BIOS names none, and the start ended all the same
NOT_RECORDED = "The security chip (TPM) didn't record the last start in Protected Gaming Mode. If that happens again, the PC says so and restarts in General mode"
CHOSEN = Path("/run/tgos-mode-protected")             # `tgos mode protected` was asked for in this start, although the chip gives no answer
UNSURE = "What's loaded for the next start isn't Protected Gaming Mode"        # another system, or TGOS without its kernel parameters
STAGED = Path("/run/ostree/staged-deployment")        # ostree's note of what is loaded for the next start: an update, or changed kernel parameters
PKEXEC_HELPER = "/usr/libexec/tgos/tgos-mode"
POLKIT_ACTION = "org.tgos.mode.switch"


class ModeError(RuntimeError):
    pass


# --------------------------------------------------------------------------------------------------------------
# GRUB environment block (grub-core/lib/envblk.c format)
# --------------------------------------------------------------------------------------------------------------
def parse_grubenv(data: bytes) -> dict[str, str]:
    if not data.startswith(SIGNATURE):
        raise ModeError("not a GRUB environment block (bad signature)")
    env: dict[str, str] = {}
    text = data[len(SIGNATURE):].decode("utf-8", errors="replace")
    i, n = 0, len(text)
    while i < n:
        if text[i] == "#":                      # padding / comment line
            j = text.find("\n", i)
            i = n if j == -1 else j + 1
            continue
        # name=value with backslash escapes, terminated by an unescaped newline
        eq = text.find("=", i)
        nl = text.find("\n", i)
        if eq == -1 or (nl != -1 and nl < eq):
            i = n if nl == -1 else nl + 1
            continue
        name = text[i:eq]
        val, k = [], eq + 1
        while k < n and text[k] != "\n":
            if text[k] == "\\" and k + 1 < n:
                k += 1
            val.append(text[k])
            k += 1
        env[name] = "".join(val)
        i = k + 1
    return env


def render_grubenv(env: dict[str, str], size: int = ENVBLK_SIZE) -> bytes:
    body = bytearray(SIGNATURE)
    for name, value in env.items():
        if not name or "=" in name or "\n" in name:
            raise ModeError(f"invalid GRUB environment variable name {name!r}")
        esc = value.replace("\\", "\\\\").replace("\n", "\\\n")
        body += f"{name}={esc}\n".encode()
    if len(body) > size:
        raise ModeError("GRUB environment block overflow")
    body += b"#" * (size - len(body))
    return bytes(body)


def grubenv_path(boot: Path = be.BOOT) -> Path:
    return boot / GRUBENV_REL


def read_grubenv(path: Path) -> dict[str, str]:
    """A damaged block, as after a power loss while it was written, is empty for GRUB, and so it is here: the next write_grubenv makes a whole one of it, as
    tgos-failed-updates does at every start (D-176)."""
    try:
        data = path.read_bytes()
    except FileNotFoundError:
        return {}
    return parse_grubenv(data) if data.startswith(SIGNATURE) else {}


def write_grubenv(path: Path, env: dict[str, str], remount=be.remount_rw_private) -> list[str]:
    """Atomically replace the environment block, following a symlinked grubenv to its target."""
    target = Path(os.path.realpath(path))
    notes = []
    size = ENVBLK_SIZE
    if target.exists():
        size = max(ENVBLK_SIZE, target.stat().st_size)
    note = be.ensure_writable(target.parent, remount)
    if note:
        notes.append(note)
    be.atomic_write(target, render_grubenv(env, size))
    return notes


# --------------------------------------------------------------------------------------------------------------
# Mode detection
# --------------------------------------------------------------------------------------------------------------
def mode_from_cmdline(cmdline: str) -> str:
    """'protected' | 'general' | 'unmarked' - the LAST tgos.mode= wins, like the kernel's parameter parsing."""
    mode = None
    for tok in be.split_options(cmdline):
        key, sep, val = tok.partition("=")
        if key == be.MODE_KEY and sep:
            mode = val
    return mode if mode in ("protected", "general") else "unmarked"


def version_of(options: str) -> str:
    """The checksum of its kernel and initramfs, by which ostree= names a version on the kernel's line and in the boot menu, or "". The rest of that word changes with each writing of the menu."""
    found = re.search(r"(?:^|\s)ostree=\S*/([0-9a-f]{64})/[0-9]+(?=\s|$)", options)
    return found[1] if found else ""


def _read_cmdline(path: Path) -> str:
    try:
        return path.read_text().strip()
    except OSError:
        return ""


def chip_silent(table: Path | None = None, devices: Path | None = None) -> bool:
    """Whether the firmware names a TPM 2.0, and Linux has none that programs can use (KI-535). A Protected Gaming Mode start cannot be measured then, so it
    ends with a restart into General mode (tgos-cannot-measure in the initramfs, D-460). /sys/class/tpm says less: a chip in the middle of a firmware
    update, or one that fails after its self-test, is listed there and answers nobody. The one place that decides this, for the status (TPM-1) too."""
    table, devices = table or TPM2_TABLE, devices or TPM_DEVICES
    try:
        return table.exists() and not any(devices.iterdir())
    except FileNotFoundError:
        return True                                     # no such class: the kernel has registered no TPM 2.0
    except OSError:
        return False


def chip_there(devices: Path | None = None) -> bool:
    """Whether Linux has a TPM 2.0 that programs can use. Not the opposite of chip_silent: where the firmware names none, both are false."""
    try:
        return any((devices or TPM_DEVICES).iterdir())
    except OSError:
        return False


def not_recorded(boot: Path = be.BOOT, cmdline_path: Path = Path("/proc/cmdline"), there=chip_there) -> bool:
    """Whether this is a General start and a security chip that is there now did not record the last try of Protected Gaming Mode (D-460): the next one may end the same way. It may have been there
    and refused, or it answers at each start only when Protected Gaming Mode has given up."""
    try:
        return mode_from_cmdline(_read_cmdline(cmdline_path)) == "general" and read_grubenv(grubenv_path(boot)).get(MEASURED) in NOT_ONE and there()
    except (ModeError, OSError):
        return False


GONE = "General mode was chosen, but its entry in the boot menu is gone, so the PC starts as usual"


def not_protected(default: dict) -> str:
    """Why the next ordinary start isn't Protected Gaming Mode, and what to do; "" if it is. `default`: the boot menu's first entry, from bootentries.status."""
    if default.get("tgos_mode") == "protected":
        return ""
    if default.get("tgos_deployment") is False:         # as after `bootc switch` to another system: TGOS's parameters don't belong there
        return f"The next start is {default['title']}, {OTHER}. To go back to TGOS, run: sudo bootc rollback, then restart."
    if default.get("loaded_other"):
        return (f"{UNSURE}. To see what it is, run: ujust tgos-updates status. If it's TGOS, run: ujust tgos-restore-parameters, then restart. "
                "If it's another system, this drops it: sudo rpm-ostree cleanup -p")
    return f"{LOST}, so a restart wouldn't turn on Protected Gaming Mode. Run: ujust tgos-restore-parameters, then restart."


def as_loaded(default: dict | None) -> dict | None:
    """The boot menu's first entry as the next start finds it. What is loaded now (an update, or `ujust tgos-restore-parameters`) gets its entry only while the PC shuts down, so
    /boot still shows the one before. ostree's note names the kernel parameters that the entry will get, each ended by a zero byte.
    It does not say whether that is TGOS at all: `loaded_other` stands there when the entry of now is protected and that one won't be."""
    try:
        words = STAGED.read_bytes().split(b"\0")
    except OSError:
        return default
    kargs = [w.decode("utf-8", "replace") for w in words if w.startswith((f"{be.MODE_KEY}=".encode(), b"root="))]
    if default is None or not kargs:                    # it names none: then it takes over those of the start before it
        return default
    new = mode_from_cmdline(" ".join(kargs))
    return default | {"title": "what's loaded now", "tgos_mode": new, "tgos_deployment": default.get("tgos_deployment") if new == "unmarked" else True,
                      "loaded_other": new == "unmarked" and default.get("tgos_mode") == "protected"}


def status(boot: Path = be.BOOT, sysroot: Path = be.SYSROOT, cmdline_path: Path = Path("/proc/cmdline"),
           running_root: Path = Path("/"), silent=chip_silent, there=chip_there) -> dict:
    cmdline = _read_cmdline(cmdline_path)
    entries = be.status(boot, sysroot, running_root)
    errors = list(entries.get("errors", []))
    env_path = grubenv_path(boot)
    root_only = bool(entries.get("root_only"))
    try:
        env = {} if root_only else read_grubenv(env_path)
    except PermissionError:
        env, root_only = {}, True
    except OSError as exc:
        env, errors = {}, errors + [f"{env_path}: {exc}"]
    nxt = env.get("next_entry", "")
    general_ids = [g["id"] for g in entries["general_entries"]]
    default = as_loaded(entries["default_entries"][0] if entries["default_entries"] else None)
    if root_only:
        next_boot = {"mode": "unknown", "entry": "?",
                     "note": "only shown to an administrator (sudo tgos mode status)"}
    elif nxt in general_ids:
        next_boot = {"mode": "general", "entry": nxt, "note": f"{NO_ANSWER}. Protected Gaming Mode needs it. `ujust tgos-status` says what to do" if silent() else ""}
    elif nxt and not nxt.startswith(be.ENTRY_ID_PREFIX):
        next_boot = {"mode": "unknown", "entry": nxt, "note": "next_entry set by something other than TGOS"}
    elif default is None:
        next_boot = {"mode": "unknown", "entry": "?", "note": f"the boot menu's settings weren't found: {'; '.join(errors)}"}
    else:
        dmode = default.get("tgos_mode")
        next_boot = {"mode": dmode if dmode in ("protected", "general") else "unmarked", "entry": "default",
                     "note": not_protected(default) or (GONE if nxt else "")          # a chosen entry that isn't there: GRUB takes the default one
                     or (COMES_BACK.rstrip(".") if silent() else NOT_RECORDED if not_recorded(boot, cmdline_path, there) else "")}
    from .policy.cmdline import missing_words, parse, removals, taken_back
    current = mode_from_cmdline(cmdline)
    words = [w for _, _, w in parse(cmdline, strip_image=False).tokens]
    missing = missing_words(words, be.own_words(running_root) or []) if current == "protected" else []                      # KI-552, as PM-1 reads them
    back = {w: later for w in missing if (later := taken_back(words, w))}
    return {
        "current_mode": current,
        "missing": missing,
        "taken_back": back,                                                                                                  # {a missing one: the words that take it back}
        "remove": removals(words, list(dict.fromkeys(t for later in back.values() for t in later))),
        "kernel_cmdline": cmdline,
        "next_boot": next_boot,
        "next_entry": nxt or None,
        "default_entry": default,
        "general_entries": entries["general_entries"],
        "general_entries_up_to_date": entries["up_to_date"],
        "root_only": root_only,
        "grubenv": str(env_path),
        "switch": {"polkit_action": POLKIT_ACTION,
                   "general": f"pkexec {PKEXEC_HELPER} general [--reboot]",
                   "protected": f"pkexec {PKEXEC_HELPER} protected [--reboot]"},
        "errors": errors,
    }


# --------------------------------------------------------------------------------------------------------------
# Switching
# --------------------------------------------------------------------------------------------------------------
def select(target: str, boot: Path = be.BOOT, sysroot: Path = be.SYSROOT, remount=be.remount_rw_private, silent=chip_silent, chosen: Path | None = None) -> dict:
    """Make the NEXT boot use `target` ('general' = one-shot tgos-general-0, 'protected' = default entry). "warning": why the default entry isn't protected.
    `chosen`: where a person's choice of Protected Gaming Mode is noted for this start, against a chip that gives no answer; after_check leaves it then."""
    notes, warning = [], ""
    if chosen is not None:
        with contextlib.suppress(OSError):
            chosen.touch(mode=0o644) if target == "protected" and silent() else chosen.unlink(missing_ok=True)
    env_path = grubenv_path(boot)
    env = read_grubenv(env_path)
    if target == "general":
        res = be.regenerate(boot, sysroot, remount=remount)
        env = read_grubenv(env_path)                    # that may have taken a while, and tgos-failed-updates writes here too
        notes += res.notes
        if res.changed:
            notes.append("General mode entries were missing or stale and have been regenerated")
        target_id = f"{be.ENTRY_ID_PREFIX}0"            # the default deployment's General entry (bootentries ids)
        entry = next((g for g in res.general if g["id"] == target_id), None)
        if entry is None:
            default = res.deployments[0] if res.deployments else {}
            why = default.get("no_general_entry_reason") or "it has no General entry"
            raise ModeError(
                f"no General mode entry for the default deployment ({default.get('title') or 'unknown'}): {why}. "
                + ("General mode is offered only while a TGOS deployment is the default: make one the default first "
                   "(e.g. `sudo bootc rollback` back to TGOS), then select General mode."
                   if default.get("tgos_deployment") is False else ""))
        if env.get("next_entry") != target_id:
            env["next_entry"] = target_id
            notes += write_grubenv(env_path, env, remount)
        notes.append(f"next boot (once): {target_id} = {entry['title']}")
    elif target == "protected":
        if "next_entry" in env:
            del env["next_entry"]
            notes += write_grubenv(env_path, env, remount)
            notes.append("pending one-shot selection cleared")
        st = be.status(boot, sysroot)
        if not st["default_entries"]:
            raise ModeError(f"the boot menu's settings weren't found: {'; '.join(st['errors'])}")
        default = as_loaded(st["default_entries"][0])
        warning = not_protected(default)
        if not warning:
            notes.append(f"next boot: default entry = {default['title']} (Protected Gaming Mode)" + (f". {COMES_BACK}" if silent() else f". {NOT_RECORDED}." if not_recorded(boot) else ""))
    else:
        raise ModeError(f"unknown mode {target!r}")
    return {"selected": target, "notes": notes, "warning": warning}


def undo_general(boot: Path, before: str | None, remount=be.remount_rw_private) -> str:
    """The restart after `tgos mode general --reboot` was refused (logind obeys shutdown locks even for root, e.g. while fwupd writes firmware). Without
    this the selection stayed armed, and an ordinary restart days later went to General mode without a visible reason (honest-machines review TLO-3)."""
    env_path = grubenv_path(boot)
    try:
        env = read_grubenv(env_path)
        if before is None:
            env.pop("next_entry", None)
        else:
            env["next_entry"] = before
        write_grubenv(env_path, env, remount)
    except (ModeError, be.BootEntriesError, OSError, subprocess.CalledProcessError):
        return f"General mode {STAYS}, because that couldn't be undone. To cancel it, run: sudo tgos mode protected"
    if (before or "").startswith(be.ENTRY_ID_PREFIX):
        return f"General mode was already selected before and {STAYS}. To cancel it, run: sudo tgos mode protected"
    return "Nothing was changed."


def boot_sync(boot: Path = be.BOOT, cmdline_path: Path = Path("/proc/cmdline"), remount=be.remount_rw_private) -> list[str]:
    """At boot: if this boot is a General boot and next_entry still names a TGOS General entry, GRUB could not
    clear it (save_env fails on some /boot filesystems); clear it so the selection really is one-shot.

    A Protected Gaming Mode start that got here was recorded, or it had nothing to record because the firmware names no chip anymore. Either way an
    earlier start that was not recorded is no news now (D-460)."""
    here, env_path = mode_from_cmdline(_read_cmdline(cmdline_path)), grubenv_path(boot)
    env = read_grubenv(env_path)
    if here == "general" and env.get("next_entry", "").startswith(be.ENTRY_ID_PREFIX):
        del env["next_entry"]
        return write_grubenv(env_path, env, remount) + ["cleared one-shot next_entry that GRUB did not clear"]
    if here == "protected" and MEASURED in env and env[MEASURED] != (noted := ",".join(measured(env))):
        env[MEASURED] = noted
        if not noted:
            del env[MEASURED]
        return write_grubenv(env_path, env, remount) + ["Protected Gaming Mode starts again"]
    return []


def measured(env: dict[str, str]) -> list[str]:
    """The versions whose Protected Gaming Mode starts the chip has recorded, as MEASURED names them."""
    noted = env.get(MEASURED, "").removeprefix("again:")
    return [] if re.search("[^0-9a-f,]", noted) else [v for v in noted.split(",") if v]        # as tgos-cannot-measure reads it


def measured_before(entries: list[dict], env: dict[str, str], own: str) -> bool:
    """Whether GRUB goes back, at the end of its count, to a version whose Protected Gaming Mode starts the chip has recorded, and this one (OWN) has none. tgos-cannot-measure
    asks the same before it leaves a start to the count. ENTRIES: the boot menu's, in GRUB's order."""
    noted = measured(env)
    return len(entries) > 1 and own not in noted and version_of(entries[1]["options"]) in noted


def after_check(boot: Path = be.BOOT, sysroot: Path = be.SYSROOT, cmdline_path: Path = Path("/proc/cmdline"), remount=be.remount_rw_private,
                silent=chip_silent, table: Path | None = None, chosen: Path | None = None) -> list[str]:
    """Once greenboot's check has passed (tgos-count-after-check.service). First the General entries: greenboot may just have made the previous version
    the default, and with it ostree's folder in every entry has another name. The entries were written before that, and at a clean shutdown they are
    written again, but a session can end with the reset button. Then they would lead nowhere, just when a start that cannot be measured needs one
    (review of D-460).

    Then the choice: in a General start without an answer from the chip, choose General mode for the next start too. Without it every
    start would try Protected Gaming Mode first, which waits for the chip, says so and restarts. A chip that answers again ends this: nothing is
    chosen, and the next start is Protected Gaming Mode as usual. Only after the check (tgos-count-after-check.service): in GRUB a chosen entry goes before
    its way back to the previous version, so a start that fails must find nothing chosen. A choice that is there already stays, and so does `tgos mode protected`
    of this start.

    A Protected Gaming Mode start that got here on a PC with a chip was recorded, or it would have ended in the initramfs. That is noted, with the version (MEASURED): the
    starts of another version are left to GRUB's count only where the version before can record them, because the count ends in that one. What is noted of the other versions in the
    menu stays: who starts the older one once has not left the newer one, which works.

    General mode does not stay in a version that has recorded nothing yet while the version before it has: the kernel of this one could be the reason, and then nothing would ever
    say so. Its next start is Protected Gaming Mode, which GRUB counts, so the PC ends in the version that works."""
    done, table, chosen = [], table or TPM2_TABLE, chosen or CHOSEN
    menu = be.status(boot, sysroot)
    if not menu["up_to_date"]:
        be.regenerate(boot, sysroot, remount=remount)
        done = ["the General mode entries were out of date and have been written anew"]
    line = _read_cmdline(cmdline_path)
    here, own, env = mode_from_cmdline(line), version_of(line), read_grubenv(grubenv_path(boot))
    if here == "protected" and own and table.exists() and not silent():
        versions = dict.fromkeys(version_of(e["options"]) for e in menu["default_entries"]) or [own]           # in GRUB's order
        noted = ",".join([v for v in versions if v == own or v in measured(env)][:KEPT])
        if env.get(MEASURED) == noted:
            return done
        return [*done, *write_grubenv(grubenv_path(boot), {**env, MEASURED: noted}, remount), "noted that the security chip (TPM) recorded this start"]
    if here != "general" or not silent() or env.get("next_entry") or chosen.exists():
        return done
    if measured_before(menu["default_entries"], env, own):
        return [*done, f"{NO_ANSWER} this version, and it answered the one before: the next start tries Protected Gaming Mode, and GRUB counts it (D-460)"]
    return [*done, f"{NO_ANSWER}, so the next start is General mode again (KI-535)", *select("general", boot, sysroot, remount)["notes"]]


# --------------------------------------------------------------------------------------------------------------
# CLI (`tgos mode ...` and the pkexec helper /usr/libexec/tgos/tgos-mode)
# --------------------------------------------------------------------------------------------------------------
def add_arguments(p: argparse.ArgumentParser) -> None:
    p.add_argument("action", nargs="?", default="status", choices=["status", "protected", "general"])
    p.add_argument("--reboot", action="store_true", help="reboot immediately after selecting")
    p.add_argument("--json", action="store_true")
    p.add_argument("--boot", default=str(be.BOOT), help=argparse.SUPPRESS)
    p.add_argument("--sysroot", default=str(be.SYSROOT), help=argparse.SUPPRESS)
    p.add_argument("--boot-sync", action="store_true",
                   help="(used by tgos-bootentries.service) clear a one-shot selection GRUB could not clear")
    p.add_argument("--after-check", action="store_true",
                   help="(used by tgos-count-after-check.service) bring the General entries up to date, and stay in General mode while the security chip gives no answer")
    p.add_argument("--ask-first", action="store_true",
                   help="(used by ujust tgos-mode) ask before a restart if somebody else is still logged in; exit code 1: don't restart")


def cli_main(args) -> int:
    if args.ask_first:
        return others.ask_first()
    boot, sysroot = Path(args.boot), Path(args.sysroot)
    try:
        if args.boot_sync or args.after_check:
            if os.geteuid() != 0:
                print(f"error: --{'boot-sync' if args.boot_sync else 'after-check'} must run as root", file=sys.stderr)
                return 2
            for n in boot_sync(boot) if args.boot_sync else after_check(boot, sysroot):
                print(n)
            return 0
        if args.action == "status":
            st = status(boot, sysroot)
            if args.json:
                print(json.dumps(st, indent=2))
            else:
                nb = st["next_boot"]
                unseen = nb["entry"] == "?"
                print(f"Current boot: {st['current_mode']}")
                if st["missing"]:
                    from .dashboard.plain import settings
                    todo = st["remove"] + (["ujust tgos-restore-parameters"] if len(st["taken_back"]) < len(st["missing"]) else [])
                    print(f"              This start isn't fully protected. It lacks: {settings(st['missing'], st['taken_back'])}.\n"
                          f"              Run: {'; '.join(todo)}, then restart.")
                if st["current_mode"] == "unmarked" and (unseen or nb["mode"] == "protected"):       # else the line below says what to do
                    print("              This start is neither of TGOS's two modes. " + (
                        "Restart the PC. If it's the same after that, run: ujust tgos-restore-parameters" if unseen else
                        "Restart the PC to get Protected Gaming Mode."))
                print("Next boot:    " + (nb["note"] if unseen else
                                          f"{nb['mode']} ({nb['entry']})" + (f" - {nb['note']}" if nb["note"] else "")))
                for g in st["general_entries"]:
                    print(f"  available: {g['id']}: {g['title']}")
                if not unseen and not st["general_entries_up_to_date"]:
                    print("  General mode entries are missing or stale (run: sudo tgos bootentries regenerate)")
                for e in st["errors"]:
                    if e not in nb["note"] and not (st.get("root_only") and "readable by root only" in e):
                        print(f"error: {e}", file=sys.stderr)
            return 0
        if os.geteuid() != 0:
            print(f"error: switching modes requires root; run: pkexec {PKEXEC_HELPER} {args.action}"
                  + (" --reboot" if args.reboot else ""), file=sys.stderr)
            return 2
        before = read_grubenv(grubenv_path(boot)).get("next_entry") if args.reboot and args.action == "general" else None
        out = select(args.action, boot, sysroot, chosen=CHOSEN)
        try:
            if args.json or out["notes"]:
                print(json.dumps(out, indent=2) if args.json else "\n".join(out["notes"]))
            if sys.stdout:                              # None: it was closed
                sys.stdout.flush()                      # before anything that systemctl writes
        except OSError:                                 # a full disk, for example: an error, so nothing of it may stay for a later restart
            if args.reboot and args.action == "general":
                undo_general(boot, before)
            raise
        if out["warning"]:                              # no restart into a start without the protection: it would look like this one, again and again
            print(out["warning"], file=sys.stderr)
            return 1
        if args.reboot:
            try:
                subprocess.run(["systemctl", "reboot"], check=True)
            except KeyboardInterrupt:                   # changed their mind at the last moment: then no later restart goes to General mode by itself
                if args.action == "general":
                    print(undo_general(boot, before), file=sys.stderr)
                raise
            except (OSError, subprocess.CalledProcessError):
                after = undo_general(boot, before) if args.action == "general" else "The next start is Protected Gaming Mode."
                print(f"{REFUSED}, probably because another program is in the middle of something, like a firmware update. Don't switch the PC off. "
                      f"Wait until that's done, then try again (systemd-inhibit --list shows the program). {after}", file=sys.stderr)
                return 1
        return 0
    except (ModeError, be.BootEntriesError, OSError, subprocess.CalledProcessError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="tgos-mode", description="Select Protected Gaming Mode or General (developer) mode")
    add_arguments(p)
    return cli_main(p.parse_args(argv))


if __name__ == "__main__":  # pragma: no cover
    sys.exit(main())
