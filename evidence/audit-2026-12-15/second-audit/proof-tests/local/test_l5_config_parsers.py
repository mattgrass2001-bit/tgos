"""L-5: /etc/tgos/attestation.conf is read by two parsers that disagree.

tgos-attest.service takes the URL, the pinned key and ALLOW_INSECURE_HTTP from `dashboard.sources.parse_attestation_conf`
("systemd EnvironmentFile compatible; keys case-insensitive", `export`, '...' or "..." quotes). The agent itself reads
ONLINE_EK_CERT, and `tgos status` and `tgos verify-result` read VERIFIER_PUBLIC_KEY, with `agent._config` (keys exact, only
'"' stripped, no `export`). Effects: the opt-out ONLINE_EK_CERT='no' (or online_ek_cert=no, export ONLINE_EK_CERT=no) is
ignored and the agent sends the EK public key to the TPM maker's service (INV-19); a single-quoted or lower-case
VERIFIER_PUBLIC_KEY pins a key for the attestation run but not for `tgos status`, which then calls the genuine, pinned
result's signature invalid. Not an attack by another user (the file is root's), a fault in how a privacy setting is read.
"""
from __future__ import annotations

import base64
from pathlib import Path

import pytest

import tgos
from tgos.agent import agent
from tgos.dashboard.sources import parse_attestation_conf

REPO = Path(tgos.__file__).resolve().parents[2]
KEY = base64.b64encode(b"\x07" * 32).decode()


@pytest.mark.parametrize("line", ["ONLINE_EK_CERT='no'", "online_ek_cert=no", "export ONLINE_EK_CERT=no"])
def test_l5_the_online_ek_certificate_opt_out_is_ignored(tmp_path, monkeypatch, line):
    conf = tmp_path / "attestation.conf"
    conf.write_text(line + "\n")
    monkeypatch.setattr(agent, "CONFIG", conf)
    calls = []

    def fake_run(args, cwd, input_=None):
        calls.append(args[0])
        raise agent.AgentError("no network in this test")

    monkeypatch.setattr(agent, "_run", fake_run)
    agent._online_ek_certificate(tmp_path)
    assert "tpm2_getekcertificate" not in calls, f"{line!r}: the agent still asked the TPM maker's service for the EK certificate"


@pytest.mark.parametrize("line", [f"VERIFIER_PUBLIC_KEY='{KEY}'", f"verifier_public_key={KEY}", f"export VERIFIER_PUBLIC_KEY={KEY}"])
def test_l5_the_attestation_run_and_tgos_status_pin_different_keys(tmp_path, monkeypatch, line):
    conf = tmp_path / "attestation.conf"
    conf.write_text(line + "\n")
    monkeypatch.setattr(agent, "CONFIG", conf)
    service_key = parse_attestation_conf(conf.read_text(), str(conf)).verifier_public_key   # tgos-attest.service
    status_key = agent._config().get("VERIFIER_PUBLIC_KEY") or None                        # tgos status, verify-result
    assert service_key == KEY
    assert status_key == service_key, f"{line!r}: the attestation pins {service_key!r}, tgos status pins {status_key!r}"
