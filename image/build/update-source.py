#!/usr/bin/python3
"""Build the source of updates (data/update-source.json) into the image.

  * /etc/containers/policy.json: an image from the project's address is accepted only with a signature of one of the project's two keys, whoever asks for it (bootc, podman, skopeo).
    Bazzite's own rules stay as they are.
  * /usr/share/tgos/update-rules.json: the same rules again, for tgos-update-rule.service. It puts them back if an older, changed policy.json has survived an update.
  * /etc/containers/registries.d/tgos.yaml: the signatures are stored next to the images.
  * "update_source" in /usr/share/tgos/image-info.json: the address of this variant. The installer writes it into the installed system (image/installer/update-source.ks).
  * The "Rebase Helper" of Bazzite's graphical updater is switched off. It takes TGOS for Bazzite, and choosing "an older version" there would replace TGOS by stock Bazzite.
"""
import argparse
import json
import re
from pathlib import Path

REPOSITORY = re.compile(r"[a-z0-9.-]+\.[a-z]{2,}(/[a-z0-9._-]+)+")


def load_source(path: Path) -> dict:
    src = json.loads(path.read_text())
    for v in ("desktop", "nvidia-open"):
        if not REPOSITORY.fullmatch(src[v]):
            raise SystemExit(f"update-source: {src[v]!r} is not a repository address")
    if not re.fullmatch(r"[a-z0-9][a-z0-9._-]*", src["tag"]) or len(src["keys"]) != 2 or not all(k.startswith("/etc/pki/containers/") for k in src["keys"]):
        raise SystemExit("update-source: wrong tag or key paths")
    return src


def rules_for(src: dict) -> dict:
    return {src[v]: [{"type": "sigstoreSigned", "keyPaths": src["keys"], "signedIdentity": {"type": "matchRepository"}}] for v in ("desktop", "nvidia-open")}


def without_rebase(config: str) -> str:
    out, n = re.subn(r"(?m)^(\[Rebase\]\n)enabled=true$", r"\1enabled=false", config)
    if n != 1:
        raise SystemExit("update-source: no [Rebase] enabled=true in the configuration of Bazzite's updater")
    return out


def with_rules(policy: dict, src: dict) -> dict:
    """POLICY plus one rule for each repository of SRC. Every other rule stays as it is."""
    if policy.get("default") != [{"type": "reject"}]:
        raise SystemExit(f"update-source: unexpected default rule in policy.json: {policy.get('default')}")
    docker = policy["transports"]["docker"]
    for v in ("desktop", "nvidia-open"):
        clash = [s for s in docker if s and (src[v] == s or src[v].startswith(s + "/") or s.startswith(src[v] + "/") or s.startswith(src[v] + ":"))]
        if clash:
            raise SystemExit(f"update-source: policy.json already has a rule for {clash}")
    out = json.loads(json.dumps(policy))
    out["transports"]["docker"] = rules_for(src) | docker
    return out


def registries(src: dict) -> str:
    return "docker:\n" + "".join(f"  {src[v]}:\n    use-sigstore-attachments: true\n" for v in ("desktop", "nvidia-open"))


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--source", required=True, type=Path)
    ap.add_argument("--variant", required=True, choices=("desktop", "nvidia-open"))
    ap.add_argument("--root", default="/", type=Path)
    a = ap.parse_args()
    at = lambda p: a.root / p.lstrip("/")
    src = load_source(a.source)
    from cryptography.hazmat.primitives.asymmetric import ec
    from cryptography.hazmat.primitives.serialization import load_pem_public_key
    keys = [load_pem_public_key(at(k).read_bytes()) for k in src["keys"]]
    if not all(isinstance(k, ec.EllipticCurvePublicKey) and k.curve.name == "secp256r1" for k in keys) or keys[0].public_numbers() == keys[1].public_numbers():
        raise SystemExit("update-source: not two different P-256 public keys")
    policy = at("/etc/containers/policy.json")
    policy.write_text(json.dumps(with_rules(json.loads(policy.read_text()), src), indent=4) + "\n")
    updater = at("/etc/bazzite-updater/config.ini")
    updater.write_text(without_rebase(updater.read_text()))
    rules = at("/usr/share/tgos/update-rules.json")
    rules.write_text(json.dumps(rules_for(src), indent=2) + "\n")
    rules.chmod(0o644)
    reg = at("/etc/containers/registries.d/tgos.yaml")
    reg.write_text(registries(src))
    reg.chmod(0o644)
    info = at("/usr/share/tgos/image-info.json")
    doc = json.loads(info.read_text()) | {"variant": a.variant, "update_source": f"{src[a.variant]}:{src['tag']}"}
    info.write_text(json.dumps(doc, indent=2) + "\n")
    print("updates from", doc["update_source"], "signed with one of", *src["keys"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
