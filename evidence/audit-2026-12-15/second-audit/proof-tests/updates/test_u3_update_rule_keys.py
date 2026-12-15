"""U-3: the trust anchors of TGOS's update rule are files in /etc, which survive every update when changed, and
tgos-update-rule never looks at them.

The rule names keyPaths /etc/pki/containers/tgos-updates.pub and tgos-updates-backup.pub (data/update-source.json; the
build even requires the /etc/pki/containers/ prefix). ostree keeps a changed /etc file across updates (3-way merge), which is
the very reason tgos-update-rule exists ("an update keeps the changed file ... a stolen key would stay trusted for ever").
But it compares only the JSON of the rule: with a foreign public key at TGOS's key path it logs
"updates are accepted only with TGOS's signature" and changes nothing, at every start, for ever. The key rotation that
.github/workflows/image.yml and threat-model R8 plan after a theft ships NEW CONTENT AT THE SAME PATHS, so it reaches a PC
only through ostree's merge, never through tgos-update-rule; a PC whose key file differs in any way (content or metadata)
keeps the old (stolen) key.

Precondition: root changed the file once (out of scope for TGOS's threat model, but the case this program is built for).
The test maps the rule's keyPaths into a PC: /etc is the PC's (changed), /usr is the image's (immutable, signed). It
passes once the rule's anchors live in /usr (the suggested fix); a fix that instead restores /etc from /usr/etc needs its
own harness (new path constants).
"""
from __future__ import annotations

import importlib.machinery
import importlib.util
import json
from pathlib import Path

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import ec

import tgos

REPO = Path(tgos.__file__).resolve().parents[2]
SRC = json.loads((REPO / "data/update-source.json").read_text())


def module(name: str, path: Path):
    spec = importlib.util.spec_from_loader(name, importlib.machinery.SourceFileLoader(name, str(path)))
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


us = module("u3_update_source", REPO / "image/build/update-source.py")


def image_file(p: str) -> Path:
    """Where an absolute path of the installed image comes from in the repository (/usr/etc holds the image's /etc)."""
    rel = p.lstrip("/")
    return REPO / "image/files" / (rel[len("usr/"):] if rel.startswith("usr/etc/") else rel)


def test_u3_tgos_update_rule_says_signed_while_the_trusted_key_is_somebody_elses(tmp_path, monkeypatch, capsys):
    rules = us.rules_for(us.load_source(REPO / "data/update-source.json"))
    ns = SRC["namespace"]
    image_keys = sorted(image_file(k).read_bytes() for k in SRC["keys"])           # what the signed image ships
    foreign = ec.generate_private_key(ec.SECP256R1()).public_key().public_bytes(
        serialization.Encoding.PEM, serialization.PublicFormat.SubjectPublicKeyInfo)

    pc_etc = tmp_path / "pc-etc"                      # the PC's /etc after one change by root: a foreign key at TGOS's key paths
    (pc_etc / "pki/containers").mkdir(parents=True)
    for name in ("tgos-updates.pub", "tgos-updates-backup.pub"):
        (pc_etc / "pki/containers" / name).write_bytes(foreign)
    (pc_etc / "containers").mkdir()
    base = {"default": [{"type": "reject"}], "transports": {"docker": {"": [{"type": "insecureAcceptAnything"}]}}}
    (pc_etc / "containers/policy.json").write_text(json.dumps(us.with_rules(base, us.load_source(REPO / "data/update-source.json"))))
    (tmp_path / "rules.json").write_text(json.dumps(rules))

    m = module("u3_tgos_update_rule", REPO / "image/files/usr/libexec/tgos/tgos-update-rule")
    for name, f in (("RULES", tmp_path / "rules.json"), ("POLICY", pc_etc / "containers/policy.json"),
                    ("FROM_IMAGE", tmp_path / "none.json"), ("ROOTS_OWN", tmp_path / "none2.json")):
        monkeypatch.setattr(m, name, f)
    rc = m.main()
    said = capsys.readouterr().out.strip()

    def on_the_pc(p: str) -> bytes:
        return (pc_etc / p[len("/etc/"):]).read_bytes() if p.startswith("/etc/") else image_file(p).read_bytes()

    rule = json.loads((pc_etc / "containers/policy.json").read_text())["transports"]["docker"][ns][0]
    trusted = sorted(on_the_pc(p) for p in rule.get("keyPaths") or [rule["keyPath"]])
    assert trusted == image_keys, (f"tgos-update-rule exit {rc}, said {said!r}; the rule for {ns} trusts a key that is not in the "
                                   "image (a changed /etc/pki/containers file survives every update and is never compared)")
