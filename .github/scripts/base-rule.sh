#!/usr/bin/env bash
# First step of every job: the scripts of this workflow run in the Bazzite image that TGOS is built on (common.sh), as root, two of them with the signing key. This machine's own podman
# loads that image, and as it comes it takes any image. So it gets the rule of lab/bases.sh: nothing without Universal Blue's signature. (The base of the build is checked once more by
# lab/image-build.sh.) The rule is tried with a key made on the spot, which must be refused: a rule that this podman does not read would let everything in without a word.
source "$(dirname "${BASH_SOURCE[0]}")/common.sh"
T=$(mktemp -d)
rule() {
  base_rule "$T"
  sudo install -D -m 0644 "$T/policy.json" /etc/containers/policy.json
  sudo install -D -m 0644 "$T/registries.d/ublue-os.yaml" /etc/containers/registries.d/ublue-os.yaml
}
podman --version
openssl ecparam -name prime256v1 -genkey -noout 2>/dev/null | openssl ec -pubout >"$T/other.pub" 2>/dev/null
(UBLUE_KEY="$T/other.pub"; UBLUE_KEY_SHA256=$(sha256sum <"$T/other.pub" | cut -d' ' -f1); rule)
if said=$(sudo podman --root "$WORK/host" pull --quiet "$TOOLS" 2>&1); then
  echo "podman loaded $TOOLS although the rule names a key that did not sign it: the rule does not work on this machine" >&2; exit 1
fi
grep -qi "signature" <<<"$said" || { echo "podman refused $TOOLS for another reason than the signature, so the rule was not tried: $said" >&2; exit 1; }
echo "a foreign key is refused: $(tail -1 <<<"$said")"
rule
echo "this machine loads only images that Universal Blue has signed"
