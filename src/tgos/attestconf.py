"""/etc/tgos/attestation.conf: the one reader of the attestation settings (audit L-5).

The agent (`tgos attest`, tgos-attest.service), `tgos status` and `tgos verify-result` read the file here. The dashboard
still has its own parser (`tgos.dashboard.sources.parse_attestation_conf`) with the same rules, and should call this one.
No unit reads the file with systemd's EnvironmentFile=; tgos-attest.service passes its path to the root helper.

The rules: one KEY=VALUE per line; blank lines and lines that start with '#' are skipped; an optional `export ` in front;
keys in any case; spaces around '=' and around the value are dropped; a value in matching '...' or "..." quotes loses
them; a key given twice takes its last value. Switches are read safely: ALLOW_INSECURE_HTTP is on only for 1, yes, true or
on; ONLINE_EK_CERT (default yes, attestation.conf.example) stays on only while it is unset or one of those words, so any
other value, an empty one included, switches the lookup at the TPM maker's service off. A file that is there but cannot be
read also switches it off, and so does a file with any problem (a line the parser cannot read, an unknown or misspelled key)
unless it says ONLINE_EK_CERT with a clear yes: an opt-out written in a form the parser does not know must not leave the
lookup on (review RL-2). A UTF-8 byte-order mark at the start of the file is dropped. Standard library only (the dashboard imports it without GTK or TPM tooling).
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path
from urllib.parse import urlparse

PATH = Path("/etc/tgos/attestation.conf")
YES = ("1", "yes", "true", "on")
NO = ("0", "no", "false", "off")
KEYS = ("VERIFIER_URL", "VERIFIER_PUBLIC_KEY", "ALLOW_INSECURE_HTTP", "ONLINE_EK_CERT")
_LINE = re.compile(r"^(?:export\s+)?([A-Za-z_][A-Za-z0-9_]*)\s*=\s*(.*)$")


@dataclass
class AttestationConf:
    path: str = str(PATH)
    present: bool = False
    verifier_url: str | None = None           # an http(s) URL with a host, else None and a problem
    verifier_public_key: str | None = None    # as written; the agent checks that it is a base64 Ed25519 key
    allow_insecure_http: bool = False
    online_ek_cert: bool = True
    problems: list[str] = field(default_factory=list)


def _switch(conf: AttestationConf, where: str, key: str, value: str) -> bool:
    word = value.lower()
    if word not in YES and word not in NO:
        conf.problems.append(f"{where}: {key}={value[:40]!r} is not yes or no: read as no")
    return word in YES


def parse(text: str, path: str = str(PATH)) -> AttestationConf:
    conf = AttestationConf(path=path, present=True)
    clear_yes = False                         # ONLINE_EK_CERT was given, readably, as one of YES
    for n, line in enumerate(text.removeprefix("\ufeff").splitlines(), 1):
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        m = _LINE.match(line)
        if not m:
            conf.problems.append(f"{path}:{n}: not a KEY=VALUE line")
            continue
        key, value = m.group(1).upper(), m.group(2).strip()
        if len(value) >= 2 and value[0] == value[-1] and value[0] in "'\"":
            value = value[1:-1]
        if key == "VERIFIER_URL":
            try:
                u = urlparse(value)
                usable = u.scheme in ("http", "https") and u.netloc
            except ValueError:                # as for http://[bad
                usable = False
            if not usable:
                conf.problems.append(f"{path}:{n}: VERIFIER_URL must be an http(s) URL")
            else:
                conf.verifier_url = value
        elif key == "VERIFIER_PUBLIC_KEY":
            conf.verifier_public_key = value or None
        elif key == "ALLOW_INSECURE_HTTP":
            conf.allow_insecure_http = _switch(conf, f"{path}:{n}", key, value)
        elif key == "ONLINE_EK_CERT":
            conf.online_ek_cert = clear_yes = _switch(conf, f"{path}:{n}", key, value)
        else:
            conf.problems.append(f"{path}:{n}: unknown key {key[:40]} (known: {', '.join(KEYS)})")
    if conf.problems and not clear_yes:
        conf.online_ek_cert = False           # fail safe: an opt-out may be hidden in what could not be read
    return conf


def load(path: str | Path = PATH) -> AttestationConf:
    """The file's settings. A missing file gives the defaults; one that cannot be read gives the safe values (no
    pinned key, no plain http, no lookup at the TPM maker's service) and says why."""
    try:
        return parse(Path(path).read_text(encoding="utf-8"), str(path))
    except FileNotFoundError:
        return AttestationConf(path=str(path), present=False)
    except (OSError, UnicodeDecodeError) as exc:
        return AttestationConf(path=str(path), present=True, online_ek_cert=False, problems=[f"{path}: {exc}"])
