#!/usr/bin/python3
"""Build the source of updates (data/update-source.json) into the image.

  * /etc/containers/policy.json: every image under the project's namespace is accepted only with a signature of one of the project's two keys for tested versions, whoever asks for it (bootc,
    podman, skopeo), also images whose names Bazzite's recipes derive (ujust toggle-nvk asks for tgos-nvidia-open). Bazzite's own rules stay as they are.
    The developer builds have a key of their own ("keys" of "dev"), and two rules for their two repositories: that key counts there and nowhere else, so whoever
    steals it cannot sign a tested version (D-360). Without such a key in the source they follow the rule of the namespace.
  * /usr/share/tgos/update-rules.json: the same rule again, for tgos-update-rule.service. It puts it back if an older, changed policy.json has survived an update.
  * /etc/containers/registries.d/tgos.yaml: the signatures are stored next to the images.
  * "update_source" in /usr/share/tgos/image-info.json: the address of this variant. The installer writes it into the installed system (image/installer/update-source.ks).
  * Two pages of Bazzite's graphical updater are switched off. The "Rebase Helper" takes TGOS for Bazzite: "an older version" there would replace TGOS by stock Bazzite.
    "Rollback Last Update" only swaps two versions, and the updater installs the newer one again the next day; the guide says to use `ujust tgos-updates back`.
    Its switch "Automatic updates" stays: since Bazzite testing-45.20261229 its configuration takes the switch away, and TGOS's page there says that it is in the settings (E-1179).
  * Bazzite's terminal tips (one is shown in every new terminal) that describe Bazzite's way back get TGOS's tip instead.
  * Bazzite's greeting in a new terminal named `ghcr.io/ublue-os/bazzite:stable` as the image, which is not where TGOS's updates come from: it names TGOS's version and the
    helper instead (hands-on session of 0.1.6, E-055). The words of the rest are own-name.py's.
"""
import argparse
import json
import re
from pathlib import Path

REPOSITORY = re.compile(r"[a-z0-9.-]+\.[a-z]{2,}(/[a-z0-9._-]+)+")
TIP = re.compile(r"roll(?:ing)?[ _-]?back|rebase|\bbrh\b|\bbruh\b", re.I)                # the same words as in rollback-check.py, which stops the build if such a tip is left
TGOS_TIP = ("*Update break something?* Run `ujust tgos-updates back` and restart: the previous version starts, and updates skip only the one you left. "
            "`ujust tgos-updates hold` keeps a PC on its version until you run `ujust tgos-updates`")

# Bazzite 45.20261221 moved it from the first place to the last. The updater looks in all of them, so a second file could bring the two pages back.
UPDATER_CONFIGS = ("/etc/bazzite-updater/config.ini", "/etc/xdg/bazzite-updater/config.ini", "/usr/etc/bazzite-updater/config.ini",
                   "/usr/local/etc/bazzite-updater/config.ini", "/usr/share/bazzite-updater/config.ini")


def load_source(path: Path) -> dict:
    src = json.loads(path.read_text())
    if not REPOSITORY.fullmatch(src["namespace"]):
        raise SystemExit(f"update-source: {src['namespace']!r} is not a namespace of a registry")
    for v in ("desktop", "nvidia-open"):
        if not REPOSITORY.fullmatch(src[v]) or not src[v].startswith(src["namespace"] + "/"):
            raise SystemExit(f"update-source: {src[v]!r} is not a repository address under {src['namespace']!r}")
    if not re.fullmatch(r"[a-z0-9][a-z0-9._-]*", src["tag"]) or len(src["keys"]) != 2 or not all(k.startswith("/etc/pki/containers/") for k in src["keys"]):
        raise SystemExit("update-source: wrong tag or key paths")
    # The developer builds: repositories of their own under the same namespace, so the same rule holds for them until they have a key of their own, and never the addresses of the tested versions
    dev = src["dev"]
    for v in ("desktop", "nvidia-open"):
        if not REPOSITORY.fullmatch(dev[v]) or not dev[v].startswith(src["namespace"] + "/") or dev[v] in (src["desktop"], src["nvidia-open"]):
            raise SystemExit(f"update-source: {dev[v]!r} is not a repository of its own under {src['namespace']!r}")
    if dev["desktop"] == dev["nvidia-open"] or not re.fullmatch(r"[a-z0-9][a-z0-9._-]*", dev["tag"]):
        raise SystemExit("update-source: wrong addresses or tag of the developer builds")
    own = dev.get("keys", [])
    if len(own) > 1 or not all(k.startswith("/etc/pki/containers/") and k not in src["keys"] for k in own):
        raise SystemExit("update-source: the developer builds have at most one key of their own, and it is none of the keys of the tested versions")
    return src


def rules_for(src: dict) -> dict:
    """SCOPE: its rule. The longest scope that fits an image counts. The keys of the tested versions stay good for the developer builds, so that one of them can still carry these PCs
    over when the developer key is lost or stolen."""
    rule = lambda keys: [{"type": "sigstoreSigned", "keyPaths": keys, "signedIdentity": {"type": "matchRepository"}}]
    dev = src.get("dev", {})
    return {src["namespace"]: rule(src["keys"])} | {dev[v]: rule(dev["keys"] + src["keys"]) for v in ("desktop", "nvidia-open") if dev.get("keys")}


def without_rebase(config: str) -> str:
    """Bazzite's updater: no rebase page, no "Rollback Last Update" (an empty command hides it), and the switch for automatic updates as before."""
    out, n = re.subn(r"(?m)^(\[Rebase\]\n(?:#.*\n|\n)*)enabled=true$", r"\1enabled=false", config)
    out, m = re.subn(r"(?m)^systemRollbackCommand=.+$", "systemRollbackCommand=", out)
    out, k = re.subn(r"(?m)^allowChangingAutoUpdates=.*$", "allowChangingAutoUpdates=true", out)
    if n != 1 or m != 1 or k != out.count("allowChangingAutoUpdates") or k > 1:
        raise SystemExit("update-source: the configuration of Bazzite's updater does not look as expected ([Rebase] enabled=true, systemRollbackCommand=...)")
    return out


def tgos_tips(tips: Path) -> int:
    """Bazzite's tips that describe its own way back (a rollback that the daily update undoes, a rebase to stock Bazzite): TGOS's tip instead, once, in the English files;
    in the translations those lines go. Returns the number of lines that changed (fourth review of 0.1.6, MOTD-ROLLBACK-TIP)."""
    n, said = 0, False
    for f in sorted(tips.rglob("*.md")):
        lines = f.read_text().splitlines()
        out = []
        for line in lines:
            if TIP.search(line) and "ujust tgos-updates" not in line:
                n += 1
                if f.parent == tips and not said:
                    out.append(TGOS_TIP)
                    said = True
            else:
                out.append(line)
        if out != lines:
            f.write_text("\n".join(out) + "\n")
    return n


IMAGE_LINE = re.compile(r"`\$\{MOTD_IMAGE_NAME\}[^`]*`")


def tgos_motd(motd: Path, version: str, build_id: str = "release") -> int:
    """The image line of the greeting's templates (template.md and its translations): TGOS's version (a developer build: its pre-release, D-425) and the helper instead
    of Bazzite's image address. Returns the number of lines that changed."""
    if not re.fullmatch(r"[0-9]+\.[0-9]+\.[0-9]+", version):
        raise SystemExit(f"update-source: {version!r} is not a TGOS version")
    pre = " pre-release" if build_id.startswith("dev") else ""
    n = 0
    for f in sorted(motd.glob("template*.md")):
        lines = f.read_text().splitlines()
        out = [IMAGE_LINE.sub(f"`TGOS {version}{pre}` · updates: `ujust tgos-updates`", line) for line in lines]
        n += sum(a != b for a, b in zip(lines, out))
        if out != lines:
            f.write_text("\n".join(out) + "\n")
    return n


def with_rules(policy: dict, src: dict) -> dict:
    """POLICY plus the rule for the namespace of SRC. Every other rule stays as it is."""
    if policy.get("default") != [{"type": "reject"}]:
        raise SystemExit(f"update-source: unexpected default rule in policy.json: {policy.get('default')}")
    docker = policy["transports"]["docker"]
    ns = src["namespace"]
    clash = [s for s in docker if s and (ns == s or ns.startswith(s + "/") or s.startswith(ns + "/") or s.startswith(ns + ":"))]
    if clash:
        raise SystemExit(f"update-source: policy.json already has a rule for {clash}")
    out = json.loads(json.dumps(policy))
    out["transports"]["docker"] = rules_for(src) | docker
    return out


def registries(src: dict) -> str:
    return f"docker:\n  {src['namespace']}:\n    use-sigstore-attachments: true\n"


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
    keys = [load_pem_public_key(at(k).read_bytes()) for k in src["keys"] + src["dev"].get("keys", [])]
    if not all(isinstance(k, ec.EllipticCurvePublicKey) and k.curve.name == "secp256r1" for k in keys) or len({k.public_numbers() for k in keys}) != len(keys):
        raise SystemExit("update-source: the public keys are not all different P-256 keys")
    policy = at("/etc/containers/policy.json")
    policy.write_text(json.dumps(with_rules(json.loads(policy.read_text()), src), indent=4) + "\n")
    updater = [at(f) for f in UPDATER_CONFIGS if at(f).exists()]
    if len(updater) != 1:
        raise SystemExit(f"update-source: the configuration of Bazzite's updater must be one of {', '.join(UPDATER_CONFIGS)}; there are {len(updater)}")
    updater[0].write_text(without_rebase(updater[0].read_text()))
    rules = at("/usr/share/tgos/update-rules.json")
    rules.write_text(json.dumps(rules_for(src), indent=2) + "\n")
    rules.chmod(0o644)
    reg = at("/etc/containers/registries.d/tgos.yaml")
    reg.write_text(registries(src))
    reg.chmod(0o644)
    tips = at("/usr/share/ublue-os/motd/tips")
    changed = tgos_tips(tips) if tips.is_dir() else 0
    info = at("/usr/share/tgos/image-info.json")
    doc = json.loads(info.read_text()) | {"variant": a.variant, "update_source": f"{src[a.variant]}:{src['tag']}"}
    motd = at("/usr/share/ublue-os/motd")
    greeting = tgos_motd(motd, doc["tgos_version"], doc["build_id"]) if motd.is_dir() else 0
    info.write_text(json.dumps(doc, indent=2) + "\n")
    print("updates from", doc["update_source"], "and every image under", src["namespace"], "signed with one of", *src["keys"])
    print("developer builds:", "signed with " + " ".join(src["dev"]["keys"]) + ", which counts for nothing else" if src["dev"].get("keys") else "signed with the same keys")
    print(changed, "of Bazzite's terminal tips about going back replaced or removed;", greeting, "image line(s) of the greeting name TGOS")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
