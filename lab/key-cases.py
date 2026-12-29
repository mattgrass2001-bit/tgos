#!/usr/bin/env python3
"""Changes of the update keys on a whole PC (edge cases 9.4 to 9.8, 9.15 and 9.16, docs/release-criteria-0.9.md; D-177, D-360, D-362, D-363), in a lab VM.

  lab/key-cases.py make STORE ROOT                    versions of the image "pc" of STORE (lab/cloud/images.py), unpacked at ROOT, with keys made here
  lab/key-cases.py run STORE [--from SNAPSHOT] CASE... | all

The keys A to G exist only on this machine; TGOS's real keys are neither read nor used. Each version ships two of them, the main one and the spare, in the place of
TGOS's, and is signed with others, so the PC's own rule for signatures judges it. A version with a third one ships it for the developer builds, with the rules that go with it (D-360). The VM (tgos-dev, SNAPSHOT `installed`) was made by lab/cloud/install-disk.sh with
version "one"; for it, and for it alone, ghcr.io is lab/cloud/registry.py on this machine. The updates are loaded by the PC's own daily service. LAB ONLY.

Output: evidence/edge-cases-1.0/vm/CASE.txt, each ending in RESULT: PASS or FAIL.
"""
from __future__ import annotations

import argparse
import base64
import importlib.util
import json
import random
import re
import subprocess
import sys
import time
import traceback
import urllib.request
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]


def module(name: str, path: str):
    spec = importlib.util.spec_from_file_location(name, REPO / path)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


edge, images = module("edge_cases", "lab/edge-cases.py"), module("images", "lab/cloud/images.py")
source = module("update_source", "image/build/update-source.py")
OURS = f"{images.OWNER}/tgos"
CONTROL = 8443
#           ships (main, spare)  signed with
VERSIONS = {"one": ("AB", "A"), "one-more": ("AB", "A"), "two": ("BC", "B"), "three": ("BC", "B"), "four": ("CD", "C"), "five": ("CD", "CB"), "six": ("CD", "C"),
            "thief": ("AB", "A"), "unsigned": ("CD", ""), "mixed-up": ("CD", ""),
            "seven": ("EFG", "EA"), "take-back": ("EFG", "EA"), "eight": ("EFG", "E"), "old-thief": ("AB", "A"), "dev-thief": ("EFG", "G"), "dev-build": ("EFG", "G"), "nine": ("EFG", "F"),
            "dev-both": ("EFG", "GA")}
DEV, DEV_BUILDS = f"{OURS}-dev", ("dev-build", "dev-both")  # where these two are
own_tag = lambda digest: "g" + digest[7:14]                # the name that a developer build keeps, like :gCOMMIT on GitHub
DEV_KEY = "etc/pki/containers/tgos-dev.pub"
RULE_FILES = ("etc/containers/policy.json", "usr/share/tgos/update-rules.json")
# Why a version is refused, in bootc's words (evidence/edge-cases-1.0/vm/the-registry-answers-with-old-or-wrong-data.txt), and for OLDER in TGOS's (evidence/fixes/older-update/vm/this-build.txt)
OTHER_KEY, NO_SIGNATURE, ANOTHER_ONES = "invalid signature when validating", "A signature was required, but no signature exists", r"Signature for digest sha256:\w+ does not match"
OLDER = "is older than the running version"
CASES: dict[str, tuple] = {}                               # name: (function, numbers in the list)


def case(numbers: str):
    def add(f):
        CASES[f.__name__.replace("_", "-")] = (f, numbers.split())
        return f
    return add


class Shop(images.Store):
    def sign_with(self, digest: str, keys: str, of: str | None = None, repo: str = OURS) -> None:
        """A signature of each of KEYS stands at the version DIGEST, made for the version OF (as a rule the same)."""
        said = json.dumps({"critical": {"identity": {"docker-reference": f"ghcr.io/{repo}:stable"}, "image": {"docker-manifest-digest": of or digest},
                                        "type": "cosign container image signature"}, "optional": {"creator": "lab/key-cases.py"}}).encode()
        layer = {"mediaType": "application/vnd.dev.cosign.simplesigning.v1+json", "digest": self.put(said), "size": len(said)}
        layers = [{**layer, "annotations": {"dev.cosignproject.cosign/signature":
                   base64.b64encode(images.sh("openssl", "dgst", "-sha256", "-sign", self.key(k), input=said)).decode()}} for k in keys]
        config = json.dumps({"architecture": "", "os": "", "rootfs": {"type": "layers", "diff_ids": [layer["digest"]] * len(keys)}}).encode()
        self.tag(repo, digest.replace(":", "-") + ".sig", self.put(json.dumps({
            "schemaVersion": 2, "mediaType": "application/vnd.oci.image.manifest.v1+json",
            "config": {"mediaType": "application/vnd.oci.image.config.v1+json", "digest": self.put(config), "size": len(config)}, "layers": layers}).encode()))


def rules(ships: str, policy: dict) -> dict[str, bytes]:
    """The two files with the rule for signatures of a version that ships SHIPS, as image/build/update-source.py writes them. POLICY: the image's."""
    src = source.load_source(REPO / "data/update-source.json")
    src["dev"] = {k: v for k, v in src["dev"].items() if k != "keys"} | ({"keys": ["/" + DEV_KEY]} if len(ships) == 3 else {})
    ours, docker = source.rules_for(src), policy["transports"]["docker"]
    policy = {**policy, "transports": {**policy["transports"], "docker": {s: r for s, r in docker.items() if not s.startswith(src["namespace"])} | ours}}
    return dict(zip(RULE_FILES, (json.dumps(policy, indent=4).encode(), json.dumps(ours, indent=1).encode())))


def make(shop: Shop, root: Path) -> None:
    info = json.loads((root / "usr/share/tgos/image-info.json").read_text())
    label = shop.json(shop.json(shop.name("pc"))["config"]["digest"])["config"]["Labels"]["org.opencontainers.image.version"]
    front, number = label.rsplit(".", 1)
    policy = json.loads((root / RULE_FILES[0]).read_text())
    for n, (name, (ships, signed)) in enumerate(VERSIONS.items(), 1):
        version = f"{front}.{int(number) + n}"
        about = {**info, "tgos_version": version.split("-tgos.")[1], "image_version": version}
        files = {path: shop.public(key) for path, key in zip((*images.KEY_FILES, DEV_KEY), ships)} | rules(ships, policy)
        repo = DEV if name in DEV_BUILDS else OURS
        digest = shop.derive(name, "pc", {"usr/share/tgos-lab/name": name.encode(), "usr/share/tgos/image-info.json": json.dumps(about, indent=2).encode(), **files},
                             {"org.opencontainers.image.version": version, "version": version}, n)
        shop.tag(repo, own_tag(digest) if repo == DEV else about["tgos_version"], digest)
        if signed:
            shop.sign_with(digest, signed, repo=repo)
        print(f"{name:9} {version} ships {ships}, signed with {signed or 'no key'}: {digest}")
    shop.sign_with(shop.name("mixed-up"), "C", of=shop.name("six"))
    shop.tag(OURS, "stable", shop.name("one"))
    shop.tag(DEV, "latest", shop.name("dev-build"))


class Pc(edge.Edge):
    def __init__(self, report, shop: Shop):
        super().__init__(report, {n: shop.name(n) for n in VERSIONS}, 1, 1, random.Random(1))
        self.shop = shop

    def serve(self, name: str) -> str:
        """`stable`, or `latest` of the developer builds, leads to version NAME from now on."""
        repo, tag = (DEV, "latest") if name in DEV_BUILDS else (OURS, "stable")
        body = json.dumps({"tags": {repo: {tag: self.images[name]}}}).encode()
        urllib.request.urlopen(f"http://127.0.0.1:{CONTROL}/", body, timeout=30).read()
        return self.images[name]

    def takes(self, name: str, then: str = "") -> None:
        """The daily update loads version NAME, and the PC starts it."""
        self.r.say(f"--- stable leads to \"{name}\" (ships {VERSIONS[name][0]}, signed with {VERSIONS[name][1] or 'no key'}){then}")
        self.update(name)
        self.restart()
        self.runs(name, f"\"{name}\" runs")
        self.keys(name)

    def goes_by_hand(self, name: str) -> None:
        """The guide's way (docs/install-and-recovery.md, section 6): version NAME by its number."""
        number = self.shop.json(self.shop.json(self.images[name])["config"]["digest"])["config"]["Labels"]["version"].split("-tgos.")[1]
        self.goes_to(number, name)

    def goes_to(self, tag: str, name: str, repo: str = OURS) -> None:
        self.r.say(self.out(f"sudo bootc switch --enforce-container-sigpolicy ghcr.io/{repo}:{tag} 2>&1 | tail -n 2", 1800))
        self.restart()
        self.runs(name, f"\"{name}\", from the address {tag}")
        self.keys(name)

    def ujust(self, what: str, name: str) -> None:
        """`ujust tgos-updates WHAT` loads version NAME, and the PC starts it."""
        self.serve(name)
        self.r.say(self.out(f"yes | sudo ujust tgos-updates {what} 2>&1 | tail -n 8", 2400))
        self.restart()
        self.runs(name, f"\"{name}\" runs")
        self.keys(name)

    def keys(self, name: str) -> None:
        ships = VERSIONS[name][0]
        here = self.out("cd /etc/pki/containers && cat tgos-updates.pub tgos-updates-backup.pub" + " tgos-dev.pub" * (len(ships) == 3))
        want = "".join(self.shop.public(k).decode() for k in ships).strip()
        self.r.check(here.replace("\r", "") == want, f"the PC trusts {ships} now")
        ours = {s: r for s, r in json.loads(self.out("sudo cat /etc/containers/policy.json"))["transports"]["docker"].items() if s.startswith("ghcr.io/" + images.OWNER)}
        self.r.check(ours == json.loads(rules(ships, {"transports": {"docker": {}}})[RULE_FILES[1]]), f"and its rule is that version's, for {', '.join(ours)}")

    def refuses(self, name: str, why: str, because: str) -> None:
        """Version NAME is not loaded, and the reason given for this try, not for one before it, is BECAUSE."""
        since = self.out("date +%s")
        self.r.say(f"--- stable leads to \"{name}\" (ships {VERSIONS[name][0]}, signed with {VERSIONS[name][1] or 'no key'}): {why}")
        self.update(name, arrives=False)
        said = self.out(f"sudo journalctl -b -S @{since} --no-pager -o cat | grep -E 'failed to invoke method OpenImage|{OLDER}' | tail -n 2")
        self.r.check(re.search(because, said) is not None, f"and the journal says that this is why: {said[-700:]}")


@case("9.4 9.5")
def the_main_key_is_lost(v: Pc):
    """The spare key signs for the first time, and the version ships a new spare."""
    v.takes("two", ": A is lost, and the spare B signs for the first time")
    v.takes("three", ": B is the main key now")
    v.verdict()


@case("9.6")
def a_key_is_revoked_while_its_update_is_loaded(v: Pc):
    v.update("one-more")
    v.r.say("--- the key A is revoked now, before the PC has started what is loaded")
    v.serve("three")
    v.restart()
    v.runs("one-more", "the loaded version starts")
    v.takes("three", ": the next version, without A")
    v.refuses("thief", "a newer number, signed with the revoked key", OTHER_KEY)
    v.runs("three", "after it")
    v.verdict()


@case("9.7")
def off_during_two_changes_of_keys(v: Pc):
    v.refuses("four", "the PC knows A and B only", OTHER_KEY)
    v.r.say("--- the guide's way (section 6): the version between, by its number, then stable again")
    v.goes_by_hand("three")
    v.goes_to("stable", "four")
    v.verdict()


@case("9.4 9.6")
def no_key_for_tested_versions_on_github(v: Pc):
    """D-360: from 0.1.10 (A was on GitHub, B is its spare) to a version whose keys E and F are nowhere online, and whose developer builds have the key G."""
    v.refuses("eight", "this PC knows A and B only, so A has to sign along", OTHER_KEY)
    v.takes("seven", ": the new main key E signs, and A too")
    v.refuses("old-thief", "a newer number, signed with A, the key that was on GitHub", OTHER_KEY)
    v.refuses("dev-thief", "a newer number, signed with G, the key of the developer builds, at the address of the tested versions", OTHER_KEY)
    v.takes("eight", ": signed with E alone")
    v.r.say("--- the developer builds, signed with G alone")
    v.ujust("dev", "dev-build")
    v.r.say("--- back to the tested versions. The newest one is signed with the spare F")
    v.ujust("", "nine")
    v.verdict()


@case("9.15")
def the_version_with_new_keys_is_withdrawn(v: Pc):
    """D-362: "seven" brought the new keys and is bad. The PC has no older version on its disk, like one that was installed with "seven"."""
    v.takes("seven", ": the version with the new keys")
    v.out("sudo rpm-ostree cleanup -r")
    v.r.check(v.names() == "*seven", f"no other version is on the disk ({v.names()})")
    v.refuses("one-more", "it is withdrawn, and the address gives the older version again", OLDER)
    v.r.say("--- the commands of the guide")
    v.r.say(v.out("sudo ujust tgos-updates back 2>&1 | tail -n 3"))
    said = v.out("sudo bootc upgrade 2>&1 | tail -n 3", 1800)
    v.r.check(re.search(OTHER_KEY, said) is not None and v.names() == "*seven", f"by hand it is refused for its signature, and nothing changes ({v.names()}): {said}")
    v.takes("take-back", ": a higher number and the new keys, as the older content will have them")
    v.refuses("old-thief", "a newer number, signed with A: the PC did not go back to the first keys", OTHER_KEY)
    v.verdict()


@case("9.16")
def the_first_key_is_lost_after_the_change(v: Pc):
    """D-363: "seven" brought the new keys while this PC was off. Since then A, the key that signs along, is lost, so nothing newer has its signature."""
    v.refuses("eight", "this PC knows A and B only, and A can sign nothing anymore", OTHER_KEY)
    v.r.say("--- the guide's way (section 6): the version that brought the new keys, by its number, then stable again")
    v.goes_by_hand("seven")
    v.goes_to("stable", "eight")
    v.refuses("old-thief", "a newer number, signed with A", OTHER_KEY)
    v.verdict()


@case("9.16")
def the_first_key_is_lost_and_only_a_developer_build_has_both(v: Pc):
    """D-363: the same before any tested version with the new keys was signed with A. A developer build signed with G and A is the way across, by its own number: the newest one has G alone."""
    v.refuses("eight", "this PC knows A and B only", OTHER_KEY)
    v.serve("dev-build")
    said = v.out("yes | sudo ujust tgos-updates dev 2>&1", 2400)
    v.r.check(re.search(OTHER_KEY, said) is not None and v.names() == "*one", f"the newest developer build, signed with G alone, is refused for its signature, and nothing changes ({v.names()}): {said[-700:]}")
    v.r.say("--- the guide's way (docs/update-keys.md): the developer build that G and A have signed, by its number")
    v.goes_to(own_tag(v.images["dev-both"]), "dev-both", DEV)
    v.r.say("--- and the tested version, signed with E alone")
    v.ujust("", "eight")
    v.verdict()


@case("9.7")
def an_old_key_signs_along(v: Pc):
    """D-177's rule 2: a version signed with the new main key and an old one reaches a PC that was off during two changes by itself."""
    v.takes("five", ": the PC knows A and B only, and B signed along")
    v.takes("six", ": signed with C alone")
    v.verdict()


@case("9.8 9.1")
def the_registry_answers_with_old_or_wrong_data(v: Pc):
    v.takes("five")
    # TGOS's question leaves an older version out before bootc looks at its signature (D-305). Here it is not asked, so the signature alone has to stop this one.
    v.out(f"sudo mkdir -p /run/systemd/system/uupd.service.d; printf '[Service]\\n{edge.DO_NOT_ASK}\\n' | sudo tee /run/systemd/system/uupd.service.d/90-lab.conf; sudo systemctl daemon-reload")
    v.refuses("two", "an older version, signed with a key that the PC trusts no more", OTHER_KEY)
    v.out("sudo rm /run/systemd/system/uupd.service.d/90-lab.conf; sudo systemctl daemon-reload")
    v.refuses("unsigned", "a version without a signature", NO_SIGNATURE)
    v.refuses("mixed-up", "a version that has another version's signature", ANOTHER_ONES)
    v.takes("six", ": the right answer again")
    v.refuses("four", "an older version, signed with a key that the PC trusts, does not come by itself (KI-350, D-304)", OLDER)
    v.verdict()


def main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="do", required=True)
    m = sub.add_parser("make")
    m.add_argument("store", type=Path)
    m.add_argument("root", type=Path)
    p = sub.add_parser("run")
    p.add_argument("store", type=Path)
    p.add_argument("--from", dest="snapshot", default="installed")
    p.add_argument("cases", nargs="+", metavar="CASE")
    a = ap.parse_args(argv)
    shop = Shop(a.store)
    if a.do == "make":
        make(shop, a.root)
        return 0
    if unknown := set(a.cases) - set(CASES) - {"all"}:
        raise SystemExit(f"no such case: {', '.join(sorted(unknown))}; there are {', '.join(CASES)}")
    head, failed = edge.run("git", "-C", REPO, "rev-parse", "HEAD").stdout.strip(), []
    registry = subprocess.Popen([sys.executable, REPO / "lab/cloud/registry.py", a.store, "443", str(CONTROL), a.store / "ca/srv.crt", a.store / "ca/srv.key"])
    try:
        time.sleep(2)
        first = Pc(edge.Report(edge.OUT / "prepare-keys.txt"), shop)
        first.r.say(f"checkout {head}, snapshot {a.snapshot}, {json.dumps(first.images, indent=1)}")
        first.revert(a.snapshot)
        first.start()
        first.out("sudo systemctl disable --now uupd.timer")
        first.runs("one", "the PC as installed")
        first.keys("one")
        first.off()
        first.lab("vm-snapshot.sh", first.name, "create", "key-base")
        for name, (f, numbers) in CASES.items():
            if name not in a.cases and "all" not in a.cases:
                continue
            r = edge.Report(edge.OUT / f"{name}.txt")
            r.say(f"{name}: cases {', '.join(numbers)}. VIRTUAL. {time.strftime('%F %TZ', time.gmtime())}, {head}")
            v = Pc(r, shop)
            try:
                v.serve("one")
                v.revert("key-base")
                v.start()
                r.say(v.image())
                f(v)
            except Exception as exc:                       # as in lab/edge-cases.py
                r.check(False, f"the case ended early: {exc}\n{traceback.format_exc(limit=-3)}")
            r.say(f"RESULT: {'FAIL' if r.bad or not r.good else 'PASS'} ({r.good} checks passed, {r.bad} failed)")
            if r.bad or not r.good:
                failed.append(name)
        first.cut()
    finally:
        registry.terminate()
    print("failed: " + ", ".join(failed) if failed else "all cases passed")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
