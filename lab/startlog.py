"""What the errors and warnings in the log of an untouched start mean (the case `a-start-without-warnings`, D-384, evidence/start-without-warnings).

A line of the log is "program | message". GONE are the lines that TGOS has repaired: none may come back. KNOWN are the ones that were read and stay, with whose they are and why. An error of the
kernel or of a service that stands in neither list is news, and the case fails until somebody has read it. News among the desktop's messages and among mere warnings is only shown:
which of them come depends on the moment."""
import base64
import gzip
import json
import re

GONE = {
    "a group that the initramfs didn't find": r"systemd-(tmpfiles|udevd) \| .*(Unknown group|Failed to parse ACL)",
    "`bbr` in the initramfs": r"systemd-sysctl \| Couldn't write 'bbr'",
    "/home, /root and /srv, which are links": r'systemd-tmpfiles \| "/(home|root|srv)" already exists and is not a directory',
    "the rights of /": r"systemd-tmpfiles \| fchmod\(\) of / failed",
    "the key maps of input-remapper before the login": r"\(udev-worker\) \| .*input-remapper-control --command autoload",
    "lm_sensors' two empty words": r"\S+ \| lm_sensors\.service: Referenced but unset",
    "the group plugdev": r"systemd-sysusers \| .*Conflict with earlier configuration for group 'plugdev'",
    "CUPS's limits": r"cupsd \| No limit for Set-Printer-Attributes",
    "the health of SATA disks, asked by udisks": r"udisksd \| .*Error updating SMART data",
}
VM, HARDWARE, TGOS, BASE = "the virtual PC", "the kernel or the hardware", "TGOS, on purpose", "a program of Fedora, KDE or Bazzite"
KNOWN = (
    (HARDWARE, r"kernel \| (Speculative Return Stack Overflow|virt/tdx: TDX not supported)", "the kernel names what this processor can't do"),
    (BASE, r"kernel \| \w+: loading out-of-tree module taints kernel", "the first of the drivers that Bazzite adds to the kernel, for wheels and other controllers; which one it is differs (K-12 reads all of them)"),
    (TGOS, r"kernel \| (Lockdown: .* restricted; see man|lockdown_is_locked_down: \d+ callbacks suppressed)", "the kernel refuses a program something: Protected Gaming Mode at work"),
    (BASE, r"\(udev-worker\) \| sr\d+: Process '/usr/sbin/pktsetup", "udftools does this for every CD drive without a disc"),
    (BASE, r"systemd \| Failed to subscribe to NameOwnerChanged signal for", "systemd had asked for the same news a moment before"),
    (BASE, r"accounts-daemon \| Unable to open /etc/tcb", "a place for passwords that Fedora doesn't use"),
    (TGOS, r"accounts-daemon \| couldn't list homed users", "systemd's home areas are off until somebody makes one (D-266)"),
    (BASE, r'plasmalogin-helper \| Detected locale "C"', "KDE's login screen reads the quotes in /etc/locale.conf as a part of the language's name; TGOS's installer leaves them out (D-384), the lab's does not"),
    (BASE, r"dbus-broker-launch \| Service file '.*' is not named after the D-Bus name", "KDE names two files in its own way"),
    (BASE, r'\w+ \| XKB: .*unrecognized keysym', "new keys that the keyboard library doesn't know yet"),
    (VM, r"kernel \| ata\d+\.\d+: Model 'QEMU HARDDISK', .* applying quirks: ", "the lab's SATA disk"),
    (VM, r"sshd-session \| fatal: Access denied for user \w+ by PAM account configuration", "the lab asks, over a door that it opened itself, before the start lets anybody in"),
    (VM, r"kded6 \| Failed to connect to Bolt manager DBus interface", "a PC without Thunderbolt"),
    (BASE, r"kactivitymanagerd \| (The Wayland connection broke|Attempting wayland reconnect)", "a helper of KDE's login screen, when that closes"),
    (VM, r"wireplumber \| spa\.bluez5: BlueZ system service is not available|kded6 \| PendingCall Error: .*org\.bluez", "a PC without Bluetooth"),
    (VM, r"backlighthelper \| no kernel backlight interface found", "a screen whose brightness can't be set"),
    (BASE, r"systemd-logind \| Existing logind session ID", "systemd's note when sudo runs inside a login"),
    (BASE, r"pkexec \| pam_systemd\(polkit-1:session\): Failed to check if /run/user/\d+/bus exists", "systemd's note when a program of the desktop asks for a right"),
    (BASE, r".* \| (Failed to register with host portal|No object for name \"@DEFAULT_SOURCE@\")", "KDE's programs, at each start"),
)
SESSION = ("user@", "session-")                            # the units of a logged-in person: the desktop's own messages


def lines(blob: str) -> list[dict]:
    """The journal's lines out of what the case asked for: JSON, gzip, base64."""
    return [json.loads(x) for x in gzip.decompress(base64.b64decode(blob)).decode("utf-8", "replace").splitlines() if x.startswith("{")]


def text(e: dict) -> str:
    m = e.get("MESSAGE")
    m = m if isinstance(m, str) else bytes(m or []).decode("utf-8", "replace")            # the journal gives bytes that are no text as numbers
    return f"{e.get('SYSLOG_IDENTIFIER') or e.get('_COMM') or '?'} | {m}"


def judge(journal: list[dict]) -> tuple[list[str], list[str], dict[str, int], list[str]]:
    """(lines that came back, errors that nobody has read, how many lines each owner has, the other lines that stand in no list)."""
    back, errors, owners, others = [], [], {}, []
    for e in journal:
        line = text(e)
        gone = next((name for name, p in GONE.items() if re.match(p, line, re.S)), None)
        if gone:
            back.append(f"{gone}: {line}")
            continue
        owner = next((o for o, p, _ in KNOWN if re.match(p, line, re.S)), None)
        desktop = (e.get("_SYSTEMD_UNIT") or "").startswith(SESSION) or bool(e.get("_SYSTEMD_USER_UNIT"))
        if owner is None and int(e.get("PRIORITY", 4)) <= 3 and not desktop:
            errors.append(line)
        elif owner is None:
            others.append(line)
        owner = owner or ("the desktop's own messages" if desktop else "not read yet")
        owners[owner] = owners.get(owner, 0) + 1
    return back, errors, owners, others
