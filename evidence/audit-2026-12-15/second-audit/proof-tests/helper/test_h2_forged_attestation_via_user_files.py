"""H-2: `tgos-dashboard --attestation-conf FILE --attestation-file FILE` shows a forged attestation as authenticated and
current next to the root helper's live status, with the privileged actions still enabled.

The status snapshot is protected (PROTO-3: only a root-owned /run/tgos/status.json is labelled "Root status helper";
`--status-file` and `TGOS_RUN_DIR` are shown as untrusted test data and switch the actions off). The two attestation
options are not: the pinned key is taken from any file the user names, and the result from any other file, and the
model treats both exactly like root's /etc/tgos/attestation.conf and /var/lib/tgos/attestation/latest.json.

Who controls the options: whoever controls how the desktop user starts the dashboard - a program running as that
user that writes ~/.local/share/applications/org.tgos.Dashboard.desktop (it overrides the system entry), an alias,
an autostart entry: the same class as TGOS_RUN_DIR in ~/.config/environment.d, which PROTO-3 closed. The forgery needs
only world-readable inputs: the TPM reset counter and boot mode come from /run/tgos/status.json (0644).

The test fails on the current code because the forged result is shown as MET - physical TPM, signature valid for the
pinned key, current, with the root helper as the status source and Run attestation / mode switches enabled.
"""
from __future__ import annotations

import base64
import copy
import json
from pathlib import Path

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

import tgos
from tgos.dashboard import sources
from tgos.dashboard.model import build_model
from tgos.verifier.service import RESULT_TTL, canonical

REPO = Path(tgos.__file__).resolve().parents[2]
FIX = REPO / "tests" / "fixtures"


def _root_snapshot() -> dict:
    """What root's tgos-status.service wrote on the victim machine (a real snapshot captured from the lab)."""
    return json.loads((FIX / "snapshot-dash-fc45-protected.json").read_text())


def _forge(snapshot: dict, now: float, key: Ed25519PrivateKey) -> dict:
    """A result signed with the attacker's own key, built only from world-readable facts of this boot."""
    signed = copy.deepcopy(snapshot["last_attestation"])
    r = signed["result"]
    r["platform"].update(tpm_trust="physical", tpm_manufacturer="Infineon", tpm_model="SLB9672", virtualization="none")
    r["verdicts"]["eac_linux_v2_platform_requirements"]["state"] = "met"
    r["verdicts"]["hardware_trust"] = "physical"
    for c in r["checks"]:
        c["status"] = "pass"
    r["quote"]["clock"]["reset_count"] = snapshot["meta"]["tpm_clock"]["reset_count"]   # world-readable in status.json
    r["boot"]["mode"] = "protected"
    r["issued_at"] = int(now - 60)
    r["expires_at"] = r["issued_at"] + RESULT_TTL
    signed["signature"] = base64.b64encode(key.sign(canonical(r))).decode()
    signed["verifier_public_key"] = base64.b64encode(
        key.public_key().public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw)).decode()
    return signed


def test_user_chosen_attestation_files_cannot_produce_an_authenticated_current_result(tmp_path, monkeypatch):
    snap = _root_snapshot()
    now = snap["meta"]["generated_at"] + 30

    # Root's files on the victim machine: the status snapshot is genuine and root-owned.
    def fake_read_root_json(path):
        if Path(path) == sources.STATUS_SNAPSHOT:
            return copy.deepcopy(snap), "", ""
        return None, "", ""
    monkeypatch.setattr(sources, "read_root_json", fake_read_root_json)
    monkeypatch.setattr(sources, "local_boot_id", lambda: snap["meta"]["boot_id"])

    # The attacker's files, anywhere the desktop user can write.
    key = Ed25519PrivateKey.generate()
    forged = _forge(snap, now, key)
    att = tmp_path / "result.json"
    att.write_text(json.dumps(forged))
    conf = tmp_path / "attestation.conf"
    conf.write_text(f"VERIFIER_URL=https://verifier.example\nVERIFIER_PUBLIC_KEY={forged['verifier_public_key']}\n")

    inp = sources.gather(attestation_file=str(att), attestation_conf=str(conf), read_library=False)
    inp.now = now
    m = build_model(inp)

    a = m.attestation
    shown_as_valid = a.usable and a.current and a.signature == "valid" and a.status == "pass"
    privileged = {x.id: x.enabled for x in m.actions}
    assert not (shown_as_valid and m.source.kind == "helper"), (
        f"forged result shown as '{a.headline}', signature {a.signature!r}, current={a.current}, next to the "
        f"status source {m.source.label!r}; actions enabled: {privileged}")
