"""U-2: tgos-update-rule fails OPEN on a policy.json that containers/image reads but Python cannot decode.

image/files/usr/libexec/tgos/tgos-update-rule reads /etc/containers/policy.json with Path.read_text() OUTSIDE its try block
(`text, why = POLICY.read_text(), ""`). One byte that is not UTF-8 anywhere in the file (here in the name of an unrelated
scope) raises UnicodeDecodeError: the program stops with a traceback, writes nothing and never logs "cannot be read". Its
docstring assumes "A file that cannot be read is left alone: nothing can be loaded with it". That is false here: Go's
encoding/json, which containers/image's policy parser uses, replaces invalid UTF-8 inside strings with U+FFFD and does not
fail (see go-invalid-utf8.txt next to this file), and the docker transport does not validate scope names. So a rule that
switches the signature check off for TGOS's namespace stays in force at every start.

Precondition: somebody with root wrote such a file once (the program exists for exactly that case: a changed file that
survives updates). THEORETICAL part: that skopeo/bootc load this exact file; confirm with
`skopeo --policy <file> copy docker://ghcr.io/<ns>/tgos@<unsigned digest> oci:/tmp/x` in a VM.
"""
from __future__ import annotations

import importlib.machinery
import importlib.util
import json
from pathlib import Path

import tgos

REPO = Path(tgos.__file__).resolve().parents[2]
NS = json.loads((REPO / "data/update-source.json").read_text())["namespace"]
ANY = [{"type": "insecureAcceptAnything"}]


def module(name: str, path: Path):
    spec = importlib.util.spec_from_loader(name, importlib.machinery.SourceFileLoader(name, str(path)))
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def rules() -> dict:
    us = module("u2_update_source", REPO / "image/build/update-source.py")
    return us.rules_for(us.load_source(REPO / "data/update-source.json"))


def run_rule(tmp_path: Path, raw_policy: bytes, monkeypatch):
    m = module("u2_tgos_update_rule", REPO / "image/files/usr/libexec/tgos/tgos-update-rule")
    (tmp_path / "etc").mkdir()
    (tmp_path / "rules.json").write_text(json.dumps(rules()))
    (tmp_path / "etc/policy.json").write_bytes(raw_policy)
    for name, f in (("RULES", "rules.json"), ("POLICY", "etc/policy.json"), ("FROM_IMAGE", "default.json"), ("ROOTS_OWN", "roots-own.json")):
        monkeypatch.setattr(m, name, tmp_path / f)
    try:
        rc = m.main()
    except Exception as exc:       # the real program dies the same way (no handler around read_text)
        rc = repr(exc)
    return rc, (tmp_path / "etc/policy.json").read_bytes()


def as_containers_image_reads_it(raw: bytes) -> dict:
    """Go's encoding/json: invalid UTF-8 inside a string becomes U+FFFD, no error."""
    return json.loads(raw.decode("utf-8", "replace"))


def test_u2_a_policy_that_containers_image_reads_gets_tgos_rule_back_even_with_a_non_utf8_byte(tmp_path, monkeypatch):
    policy = {"default": [{"type": "reject"}],
              "transports": {"docker": {NS: ANY, "registry.example.org/PLACEHOLDER": [{"type": "reject"}], "": ANY}}}
    raw = json.dumps(policy, indent=4).encode().replace(b"PLACEHOLDER", b"caf\xe9")      # Latin-1 'e acute', not UTF-8
    before = as_containers_image_reads_it(raw)["transports"]["docker"][NS]
    assert before == ANY                                                                 # unsigned TGOS images accepted
    rc, after = run_rule(tmp_path, raw, monkeypatch)
    docker = as_containers_image_reads_it(after)["transports"]["docker"]
    assert docker[NS] == rules()[NS], f"tgos-update-rule returned {rc!r} and left {docker[NS]} for {NS}"
